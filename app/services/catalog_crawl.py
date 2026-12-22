"""Bounded discovery and scraping of open Russian recipe catalogs."""
import json
import re
from time import monotonic, sleep
from urllib.parse import urlencode, urljoin, urlsplit
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from app.services.gustivela import BASE_URL, parse_gustivela, recipe_url
from app.services.recipe_parser import RecipeParseError
from app.services.source_http import SourceAccessError, SourceMissing, check_robots, fetch, load_robots
from app.services.wikibooks import API_URL, parse_wikibooks_response

GUSTIVELA_ROOT = "https://gustivela.com/"
WIKI_ATTRIBUTION = (
    "Источник: Викиучебник; авторы — участники страницы, история по ссылке. "
    "CC BY-SA 4.0; состав адаптирован для списка покупок."
)
GUSTIVELA_ATTRIBUTION = "Источник: Gustivela, CC0 1.0; состав нормализован."


class RateLimit:
    """Sequential requests, at least one second apart; never bypass robots."""
    def __init__(self):
        self.last = None
        self.robots = {}

    def wait(self, url):
        origin = urlsplit(url).netloc
        if origin not in self.robots:
            self.robots[origin] = load_robots(url)
        delay = check_robots(url, self.robots[origin])
        if delay > 30:
            raise SourceAccessError("Источник требует слишком большой интервал")
        if self.last is not None:
            sleep(max(0, max(1, delay) - (monotonic() - self.last)))
        elif delay:
            sleep(delay)
        self.last = monotonic()


def gustivela_slug(url):
    if not isinstance(url, str):
        return None
    match = re.fullmatch(re.escape(BASE_URL) + r"([a-z0-9][a-z0-9_-]{0,150})/?", url)
    return match[1] if match else None


def sitemap_locations(raw):
    # Reject DTD/entities and cap bytes at the fetch boundary.
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise RecipeParseError("Небезопасный XML sitemap")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise RecipeParseError("Некорректный sitemap") from exc
    kind = root.tag.rsplit("}", 1)[-1]
    if kind not in ("urlset", "sitemapindex"):
        raise RecipeParseError("Неизвестный тип sitemap")
    rows = []
    for element in root:
        loc = next((child.text for child in element
                    if child.tag.rsplit("}", 1)[-1] == "loc"), None)
        if loc:
            rows.append(loc.strip())
    return kind, rows


def safe_sitemap(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.netloc == "gustivela.com"
            and not parsed.query and not parsed.fragment
            and re.fullmatch(r"/[a-zA-Z0-9_/-]+\.xml", parsed.path))


def discover_gustivela(rate):
    pending = [GUSTIVELA_ROOT + "sitemap.xml"]
    seen = set()
    slugs = set()
    while pending:
        url = pending.pop(0)
        if url in seen or not safe_sitemap(url):
            continue
        if len(seen) >= 100:
            raise RecipeParseError("Слишком много sitemap")
        seen.add(url)
        try:
            rate.wait(url)
            raw = fetch(url, 12_000_000, ("application/xml", "text/xml"))
        except SourceMissing:
            if len(seen) == 1:
                break
            raise
        kind, urls = sitemap_locations(raw)
        if kind == "sitemapindex":
            pending.extend(item for item in urls if safe_sitemap(item) and item not in seen)
        else:
            slugs.update(slug for item in urls if (slug := gustivela_slug(item)))
    if not slugs:
        rate.wait(BASE_URL)
        html = fetch(BASE_URL, 4_000_000, "text/html")
        slugs.update(slug for a in BeautifulSoup(html, "html.parser").select("a[href]")
                     if (slug := gustivela_slug(urljoin(BASE_URL, a["href"]))))
    if not slugs:
        raise RecipeParseError("Каталог Gustivela не содержит обнаруживаемых ссылок")
    return sorted(slugs)


def scrape_gustivela(slug, rate):
    url = recipe_url(slug)
    rate.wait(url)
    try:
        html = fetch(url, 2_000_000, "text/html").decode("utf-8")
    except UnicodeError as exc:
        raise RecipeParseError("Некорректная кодировка Gustivela") from exc
    return parse_gustivela(html, url)


def wiki_request(params, rate):
    url = API_URL + "?" + urlencode({**params, "format": "json", "formatversion": 2})
    rate.wait(url)
    try:
        payload = json.loads(fetch(url, 2_000_000, "application/json"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise RecipeParseError("Некорректный JSON Викиучебника") from exc
    if not isinstance(payload, dict) or "error" in payload:
        raise RecipeParseError("Ошибка API Викиучебника")
    return payload


def discover_wikibooks(rate):
    titles = set()
    continuation = {}
    seen = set()
    for _ in range(100):
        payload = wiki_request({"action": "query", "list": "categorymembers",
                                "cmtitle": "Категория:Рецепты", "cmtype": "page",
                                "cmlimit": 500, **continuation}, rate)
        rows = payload.get("query", {}).get("categorymembers")
        if not isinstance(rows, list):
            raise RecipeParseError("Нет списка рецептов Викиучебника")
        titles.update(row["title"] for row in rows
                      if isinstance(row, dict) and isinstance(row.get("title"), str)
                      and row["title"].startswith("Рецепт:"))
        continuation = payload.get("continue")
        if not continuation:
            break
        if not isinstance(continuation, dict) or not isinstance(continuation.get("cmcontinue"), str):
            raise RecipeParseError("Некорректная пагинация Викиучебника")
        token = continuation["cmcontinue"]
        if token in seen:
            raise RecipeParseError("Цикл пагинации Викиучебника")
        seen.add(token)
        continuation = {"cmcontinue": token, "continue": continuation.get("continue", "-||")}
    else:
        raise RecipeParseError("Слишком много страниц каталога")
    if not titles:
        raise RecipeParseError("Пустой каталог Викиучебника")
    return sorted(titles)


def scrape_wikibooks(title, rate):
    payload = wiki_request({"action": "parse", "page": title, "prop": "text|revid"}, rate)
    return parse_wikibooks_response(payload)
