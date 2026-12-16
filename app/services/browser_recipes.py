"""Experimental browser import for a small, reviewed set of recipe pages."""
import re
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from app.domain.ingredients import Ingredient, NUMBER, UNITS, normalize_name
from app.domain.shopping import RecipeForShopping
from app.services.mealdb import ENGLISH_UNITS, parse_measure
from app.services.recipe_parser import RecipeParseError, parse_servings


USER_AGENT = "RecipeToCart/0.1 (+https://github.com/Barusss/recipe-to-cart)"
SAMPLES = {
    "openstove-salad": (
        "https://openstove.org/recipes/fresh-vegetable-salad",
        "openstove",
    ),
    "openstove-caprese": (
        "https://openstove.org/recipes/caprese-salad",
        "openstove",
    ),
    "public-domain-pancakes": (
        "https://publicdomainrecipes.org/recipes/livance-z-podmasli-buttermilk-pancakes/",
        "public-domain",
    ),
    "public-domain-dumplings": (
        "https://publicdomainrecipes.org/recipes/praskovy-knedliky-baking-powder-dumplings/",
        "public-domain",
    ),
}


class SourceAccessError(RecipeParseError):
    """The source cannot be accessed under the pilot's access rules."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_robots(url):
    origin = urlsplit(url)
    robots_url = f"{origin.scheme}://{origin.netloc}/robots.txt"
    opener = build_opener(NoRedirect())
    try:
        with opener.open(Request(robots_url, headers={"User-Agent": USER_AGENT}),
                         timeout=10) as response:
            if response.headers.get_content_type() != "text/plain":
                raise SourceAccessError("Unexpected robots.txt content type")
            raw = response.read(256_001)
    except HTTPError as error:
        if error.code == 404:
            return 0
        raise SourceAccessError(f"robots.txt HTTP {error.code}") from error
    except (URLError, OSError) as error:
        raise SourceAccessError("Could not verify robots.txt") from error
    if len(raw) > 256_000:
        raise SourceAccessError("robots.txt too large")
    parser = RobotFileParser()
    parser.parse(raw.decode("utf-8", errors="replace").splitlines())
    if not parser.can_fetch("RecipeToCart", url):
        raise SourceAccessError("robots.txt disallows this recipe")
    if parser.crawl_delay("RecipeToCart") or parser.crawl_delay("*"):
        # The CLI processes one sample at a time; honor delays in the runner.
        return max(parser.crawl_delay("RecipeToCart") or 0,
                   parser.crawl_delay("*") or 0)
    return 0


def create_driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1280,900")
    options.add_argument(f"--user-agent={USER_AGENT}")
    options.add_experimental_option("prefs", {
        "profile.managed_default_content_settings.images": 2,
    })
    driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(25)
    return driver


def parse_openstove(html, url):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h1")
    rows = soup.select("[data-ingredient][data-name]")
    if not title or not title.get_text(strip=True) or not rows:
        raise RecipeParseError("OpenStove recipe structure not found")
    ingredients = []
    for row in rows:
        name = normalize_name(row["data-name"])
        quantity = row.get("data-quantity", "")
        unit = row.get("data-unit", "")
        if not name:
            raise RecipeParseError("Missing OpenStove ingredient name")
        measure = " ".join(part for part in (quantity, unit) if part)
        ingredients.append(parse_measure(name, measure))
    control = soup.select_one("[data-serving-control]")
    servings = parse_servings(control.get("data-base-servings")) if control else None
    return RecipeForShopping(title.get_text(" ", strip=True),
                             tuple(ingredients), servings, url)


def parse_english_line(line):
    # Only explicit known measures; preserve other formats instead of guessing.
    units = sorted(set(UNITS) | set(ENGLISH_UNITS), key=len, reverse=True)
    pattern = "|".join(re.escape(unit) + r"\.?" for unit in units)
    match = re.fullmatch(rf"({NUMBER})\s*({pattern})\s+(.+)", line.lower())
    if match:
        return parse_measure(match[3], f"{match[1]} {match[2]}")
    return Ingredient(normalize_name(line), note=line)


def parse_public_domain(html, url):
    soup = BeautifulSoup(html, "html.parser")
    title = soup.select_one("h1")
    headings = [tag for tag in soup.find_all(["h2", "h3", "h4"])
                if tag.get_text(strip=True).lower() == "ingredients"]
    if not title or not title.get_text(strip=True) or len(headings) != 1:
        raise RecipeParseError("Public Domain Recipes structure not found")
    rows = []
    for tag in headings[0].find_all_next(["h1", "h2", "h3", "h4", "ul", "ol"]):
        if tag.name.startswith("h"):
            break
        if tag.name != "ul" or tag.find(["ul", "ol"]):
            raise RecipeParseError("Unsupported ingredient list")
        rows.append(tag)
    if len(rows) != 1:
        raise RecipeParseError("Expected one ingredient list")
    lines = [item.get_text(" ", strip=True)
             for item in rows[0].find_all("li", recursive=False)]
    if not lines or not all(lines):
        raise RecipeParseError("Empty ingredient list")
    return RecipeForShopping(title.get_text(" ", strip=True),
                             tuple(map(parse_english_line, lines)), None, url)


def read_rendered_recipe(driver, url, source):
    driver.get(url)
    if source == "openstove":
        selector = "[data-ingredient][data-name]"
        parser = parse_openstove
    elif source == "public-domain":
        selector = "h1"
        parser = parse_public_domain
    else:
        raise ValueError("Unknown source")
    WebDriverWait(driver, 10).until(
        lambda browser: browser.find_elements(By.CSS_SELECTOR, selector)
    )
    if driver.current_url.rstrip("/") != url.rstrip("/"):
        raise SourceAccessError("Unexpected browser navigation")
    html = driver.page_source
    if len(html) > 2_000_000:
        raise RecipeParseError("Rendered HTML too large")
    return parser(html, url)


def import_sample(sample):
    """CLI-only pilot. No arbitrary URLs, database writes or bulk crawling."""
    if sample not in SAMPLES:
        raise ValueError("Unknown reviewed recipe sample")
    url, source = SAMPLES[sample]
    delay = check_robots(url)
    if delay:
        if delay > 30:
            raise SourceAccessError("Crawl delay exceeds pilot limit")
        sleep(delay)
    driver = None
    try:
        driver = create_driver()
        return read_rendered_recipe(driver, url, source)
    except WebDriverException as error:
        raise RecipeParseError("Browser failed to load recipe") from error
    finally:
        if driver is not None:
            driver.quit()
