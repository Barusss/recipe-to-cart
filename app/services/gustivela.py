"""Russian CC0 recipe pages; no arbitrary URL fetching."""
import re
from app.services.recipe_parser import parse_recipe_html, RecipeParseError
from app.services.source_http import honor_robots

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
    from app.services.browser_recipes import load_browser_recipe
    return load_browser_recipe(url, "gustivela")
