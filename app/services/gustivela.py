"""Russian CC0 recipe pages; no arbitrary URL fetching."""
import re
from app.services.recipe_parser import parse_recipe_html, RecipeParseError
from app.services.source_http import fetch, honor_robots

BASE_URL = "https://gustivela.com/ru/recipes/"
SAMPLE_SLUGS = (
    "salata-proaspata-de-spanac-cu-mere-crocante-si-nuci",
    "american-chicago-deep-dish-pizza-spiced_sausage_crushed_tomatoes",
)


def recipe_url(slug):
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,150}", slug):
        raise ValueError("Недопустимый идентификатор Gustivela")
    return BASE_URL + slug + "/"


def parse_gustivela(html, url):
    recipe = parse_recipe_html(html, url, include_instructions=True)
    if not recipe.servings or not re.search("[А-Яа-яЁё]", recipe.title):
        raise RecipeParseError("Рецепт Gustivela без русских данных или порций")
    if any(not re.search("[А-Яа-яЁё]", item.name) for item in recipe.ingredients):
        raise RecipeParseError("Нерусские ингредиенты Gustivela")
    return recipe


def import_gustivela(slug):
    url = recipe_url(slug)
    honor_robots(url)
    try:
        html = fetch(url, 2_000_000, "text/html").decode("utf-8")
    except UnicodeError as exc:
        raise RecipeParseError("Некорректная кодировка Gustivela") from exc
    return parse_gustivela(html, url)
