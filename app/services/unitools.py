"""Read the CC BY-SA Russian recipe dataset without copying foreign-language fields."""
import re
from app.domain.shopping import RecipeForShopping
from app.services.recipe_parser import RecipeParseError
from app.services.russian_structured import read_json, russian_text, structured_ingredient
from app.services.source_http import fetch

DATA_URL = "https://theunitools.com/data/unitools-recipes-v1.json"
LANDING_URL = "https://theunitools.com/ru/data"
ATTRIBUTION = ("Источник: UniTools — theunitools.com. CC BY-SA 4.0 "
               "(https://creativecommons.org/licenses/by-sa/4.0/). "
               "Состав нормализован, пересчёт порций линейный.")


def ru_field(value):
    if not isinstance(value, dict):
        raise RecipeParseError("Отсутствует русский текст UniTools")
    return russian_text(value.get("ru"))


def parse_unitools(payload):
    if (not isinstance(payload, dict) or payload.get("license") != "CC BY-SA 4.0"
            or not isinstance(payload.get("recipes"), list) or not payload["recipes"]):
        raise RecipeParseError("Некорректный набор данных или лицензия UniTools")
    result = {}
    for entry in payload["recipes"]:
        if not isinstance(entry, dict):
            raise RecipeParseError("Некорректная карточка UniTools")
        slug = entry.get("slug")
        servings = entry.get("baseServings")
        rows = entry.get("ingredients")
        steps = entry.get("steps")
        if (not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9_-]{1,100}", slug)
                or slug in result or type(servings) is not int or not 1 <= servings <= 32767
                or not isinstance(rows, list) or not rows or not all(isinstance(i, dict) for i in rows)
                or not isinstance(steps, list) or not steps or not all(isinstance(i, dict) for i in steps)):
            raise RecipeParseError("Некорректная карточка UniTools")
        ingredients = tuple(structured_ingredient(
            ru_field(item.get("name")), item.get("quantity"), item.get("unit"),
            ru_field(item["note"]) if item.get("note") else "",
        ) for item in rows)
        instructions = "\n".join(ru_field(step.get("text")) for step in steps)
        result[slug] = RecipeForShopping(ru_field(entry.get("name")), ingredients, servings,
                                         LANDING_URL + "#" + slug, instructions)
    return result


def load_unitools():
    return parse_unitools(read_json(fetch(DATA_URL, 5_000_000, "application/json")))
