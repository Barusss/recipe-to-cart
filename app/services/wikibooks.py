"""Conservative importer for single-recipe pages of Russian Wikibooks."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from app.domain.ingredients import clean, parse_ingredient
from .recipe_parser import RecipeParseError, parse_servings
from app.domain.shopping import RecipeForShopping


API_URL = "https://ru.wikibooks.org/w/api.php"
USER_AGENT = "RecipeToCart/0.1 (https://github.com/Barusss/recipe-to-cart)"
MAX_RESPONSE_SIZE = 1_000_000
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")


def parse_wikibooks_response(payload: dict, variant: str = "") -> RecipeForShopping:
    """Accept only a single, unambiguous ingredient list."""
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        if payload["error"].get("code") == "missingtitle":
            raise RecipeParseError("Рецепт не найден")
    if not isinstance(payload, dict) or not isinstance(payload.get("parse"), dict):
        raise RecipeParseError("Wikibooks page not found or API error")
    page = payload["parse"]
    title = page.get("title")
    html = page.get("text")
    revision = page.get("revid")
    if (not isinstance(title, str) or not title.startswith("Рецепт:")
            or not isinstance(html, str) or type(revision) is not int
            or revision <= 0 or not title.split(":", 1)[1].strip()):
        raise RecipeParseError("Incomplete Wikibooks recipe")

    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select(".mw-editsection, sup.reference"):
        element.decompose()

    # Explicit selection is required for pages containing multiple variants.
    scope = soup.find_all(HEADINGS)
    if variant:
        parents = [h for h in scope if h.name == "h2"
                   and clean(h.get_text(" ", strip=True)) == clean(variant)]
        if len(parents) != 1:
            raise RecipeParseError("Вариант рецепта не найден")
        start = scope.index(parents[0]) + 1
        end = next((i for i in range(start, len(scope))
                    if scope[i].name in ("h1", "h2")), len(scope))
        scope = scope[start:end]

    headings = [heading for heading in scope
                if clean(heading.get_text(" ", strip=True)) in
                ("ингредиенты", "состав")]
    if len(headings) != 1 or headings[0].name != ("h3" if variant else "h2"):
        raise RecipeParseError("Expected one top-level ingredient section")

    lists = []
    section = headings[0]
    for element in section.find_all_next(
        [*HEADINGS, "ul", "ol", "p", "table", "dl"]
    ):
        if element.name in HEADINGS:
            if int(element.name[1]) > int(section.name[1]):
                raise RecipeParseError("Ingredient subsections are unsupported")
            break
        if element.name == "p" and not element.get_text(strip=True):
            continue
        if element.name not in ("ul", "ol"):
            raise RecipeParseError("Unsupported ingredient section")
        lists.append(element)

    if len(lists) != 1 or lists[0].find(["ul", "ol", "table", "dl"]):
        raise RecipeParseError("Expected one flat ingredient list")
    lines = [item.get_text(" ", strip=True)
             for item in lists[0].find_all("li", recursive=False)]
    if not lines or not all(lines):
        raise RecipeParseError("Empty ingredient list")

    portion_values = []
    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) == 2 and clean(cells[0].get_text()).rstrip(":") == "порций":
            portion_values.append(parse_servings(cells[1].get_text(" ", strip=True)))
    servings = None
    if len(portion_values) == 1 and not variant:
        servings = portion_values[0]

    source_url = f"https://ru.wikibooks.org/w/index.php?oldid={revision}"
    recipe_title = title.split(":", 1)[1].strip()
    if variant:
        recipe_title = " ".join(variant.split()) if clean(variant).startswith(clean(recipe_title)) else f"{recipe_title} ({variant.strip()})"
    return RecipeForShopping(
        recipe_title,
        tuple(parse_ingredient(line) for line in lines),
        servings,
        source_url,
    )


def import_wikibooks(title: str, variant: str = "") -> RecipeForShopping:
    """Request a recipe title from a fixed Wikimedia API, not an arbitrary URL."""
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("Invalid recipe title")
    title = title.strip()
    if not title.startswith("Рецепт:"):
        title = "Рецепт:" + title
    params = {"action": "parse", "page": title, "prop": "text|revid",
              "format": "json", "formatversion": 2}
    request = Request(API_URL + "?" + urlencode(params),
                      headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=10) as response:
            raw = response.read(MAX_RESPONSE_SIZE + 1)
        if len(raw) > MAX_RESPONSE_SIZE:
            raise RecipeParseError("Wikibooks response is too large")
        payload = json.loads(raw)
    except OSError as error:
        raise RecipeParseError("Could not contact Wikibooks") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RecipeParseError("Invalid Wikibooks JSON") from error
    return parse_wikibooks_response(payload, variant)
