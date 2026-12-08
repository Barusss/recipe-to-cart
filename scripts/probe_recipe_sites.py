"""One-page structure diagnostics; never save recipe content or bypass robots."""
from time import sleep
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from app.services.recipe_parser import RecipeParseError, parse_recipe_html
from app.services.wikibooks import USER_AGENT


SITES = (
    "https://www.russianfood.com/recipes/recipe.php?rid=121564",
    "https://1000.menu/cooking/32708-bliny-na-moloke-dlya-nachineniya",
)
MAX_BYTES = 2_000_000


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url: str) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    opener = build_opener(NoRedirects())
    with opener.open(request, timeout=10) as response:
        data = response.read(MAX_BYTES + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    if len(data) > MAX_BYTES:
        raise ValueError("Response too large")
    return data.decode(encoding, errors="replace")


def inspect_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", type="application/ld+json")
    microdata = soup.select('[itemprop~="recipeIngredient"]')
    try:
        recipe = parse_recipe_html(html)
    except RecipeParseError:
        parsed = "no complete Recipe JSON-LD"
    else:
        known = sum(item.amount is not None for item in recipe.ingredients)
        parsed = (f"ingredients={len(recipe.ingredients)}, numeric={known}, "
                  f"servings={recipe.servings}")
    return (f"JSON-LD scripts={len(scripts)}; "
            f"microdata ingredients={len(microdata)}; {parsed}")


def probe(url: str) -> str:
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        robots = download(robots_url)
        if not any(line.strip().lower().startswith("user-agent:")
                   for line in robots.splitlines()):
            return "SKIP: robots.txt format not recognized"
        # The standard parser does not fully implement wildcard path rules.
        for line in robots.splitlines():
            rule = line.split("#", 1)[0].strip().lower()
            if rule.startswith("disallow:") and ("*" in rule or "$" in rule):
                return "SKIP: complex robots.txt rules require manual review"
        rules = RobotFileParser(robots_url)
        rules.parse(robots.splitlines())
        if not rules.can_fetch(USER_AGENT, url):
            return "SKIP: robots.txt disallows access"
        delay = rules.crawl_delay(USER_AGENT) or 1
        rate = rules.request_rate(USER_AGENT)
        if rate and rate.requests > 0:
            delay = max(delay, rate.seconds / rate.requests)
        if delay > 10:
            return "SKIP: site requires longer request interval"
        sleep(delay)
        return "robots allows this URL; " + inspect_html(download(url))
    except (OSError, ValueError, LookupError) as error:
        return f"SKIP: {error}"


if __name__ == "__main__":
    for site in SITES:
        print(f"{site}: {probe(site)}")
