"""Bounded HTTP requests to fixed recipe providers."""
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from urllib.parse import urlsplit
from time import sleep

from app.services.recipe_parser import RecipeParseError

USER_AGENT = "RecipeToCart/1.0 (+https://github.com/Barusss/recipe-to-cart)"


class SourceMissing(RecipeParseError):
    pass


class SourceAccessError(RecipeParseError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, limit, content_type):
    """Reject redirects and unexpected content; callers construct fixed HTTPS URLs."""
    try:
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with build_opener(NoRedirect()).open(request, timeout=15) as response:
            allowed = (content_type,) if isinstance(content_type, str) else content_type
            if response.headers.get_content_type() not in allowed:
                raise SourceAccessError("Неожиданный формат ответа источника")
            raw = response.read(limit + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise SourceMissing("Рецепт или ресурс не найден") from exc
        raise SourceAccessError(f"Источник вернул HTTP {exc.code}") from exc
    except (URLError, OSError) as exc:
        raise SourceAccessError("Источник недоступен") from exc
    if len(raw) > limit:
        raise SourceAccessError("Ответ источника слишком большой")
    return raw


def load_robots(url):
    origin = urlsplit(url)
    try:
        raw = fetch(f"{origin.scheme}://{origin.netloc}/robots.txt", 256_000, "text/plain")
    except SourceMissing:
        raw = b""
    parser = RobotFileParser()
    parser.parse(raw.decode("utf-8", errors="replace").splitlines())
    return parser


def check_robots(url, parser=None):
    if parser is None:
        parser = load_robots(url)
    if not parser.can_fetch("RecipeToCart", url):
        raise SourceAccessError("robots.txt запрещает загрузку рецепта")
    return max(parser.crawl_delay("RecipeToCart") or 0, parser.crawl_delay("*") or 0)


def honor_robots(url):
    delay = check_robots(url)
    if delay > 30:
        raise SourceAccessError("Слишком большая задержка robots.txt")
    if delay:
        sleep(delay)
