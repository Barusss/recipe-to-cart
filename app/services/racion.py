"""On-demand ingredient import via the public Racion API; no bulk download."""
import re
from urllib.parse import urlencode
from app.domain.shopping import RecipeForShopping
from app.services.recipe_parser import RecipeParseError
from app.services.russian_structured import read_json, russian_text, structured_ingredient
from app.services.source_http import fetch

BASE = "https://racion.app"


def validate_id(key):
    if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,100}", key):
        raise ValueError("Недопустимый идентификатор Рациона")


def parse_racion(payload, key):
    if not isinstance(payload, dict) or payload.get("id") != key:
        raise RecipeParseError("Некорректный рецепт Рациона")
    title = russian_text(payload.get("title"))
    rows = payload.get("ingredients")
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise RecipeParseError("Нет ингредиентов Рациона")
    ingredients = tuple(structured_ingredient(row.get("name"), row.get("amount"), row.get("unit"))
                        for row in rows)
    # The documented quantities are per serving. Do not copy proprietary prose/photos.
    return RecipeForShopping(title, ingredients, 1, f"{BASE}/recipe/{key}")


def import_racion(key):
    validate_id(key)
    url = f"{BASE}/api/recipes/{key}?country=RU&lang=ru"
    return parse_racion(read_json(fetch(url, 1_000_000, "application/json")), key)


def search_racion(query):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 100:
        raise ValueError("Длина запроса: от 1 до 100 символов")
    url = f"{BASE}/api/recipes?" + urlencode({"q": query.strip(), "country": "RU", "lang": "ru", "limit": 10})
    payload = read_json(fetch(url, 1_000_000, "application/json"))
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise RecipeParseError("Некорректный ответ поиска Рациона")
    result = []
    for row in payload["items"][:10]:
        if not isinstance(row, dict):
            raise RecipeParseError("Некорректный результат поиска Рациона")
        key = row.get("ID")
        validate_id(key)
        result.append({"source": "racion", "source_id": key, "title": russian_text(row.get("Title")),
                       "source_url": f"{BASE}/recipe/{key}"})
    return result
