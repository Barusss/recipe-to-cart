"""Import recipes from the official TheMealDB API."""
import json
import re
from urllib.request import urlopen

from app.domain.ingredients import (
    Ingredient, NUMBER, UNITS, VULGAR, clean, normalize_ingredient,
    normalize_name, parse_number,
)
from app.domain.shopping import RecipeForShopping

from .recipe_parser import RecipeParseError


API_URL = "https://www.themealdb.com/api/json/v1/1/lookup.php?i="
MAX_RESPONSE_SIZE = 1_000_000

ENGLISH_UNITS = {
    "cup": "cup",
    "cups": "cup",
    "teaspoon": "ч. л.",
    "teaspoons": "ч. л.",
    "tablespoon": "ст. л.",
    "tablespoons": "ст. л.",
    "gram": "г",
    "grams": "г",
}


def parse_measure(name: str, measure: str) -> Ingredient:
    """Parse a separate quantity field without changing the product name."""
    name = normalize_name(name)
    text = clean(measure)
    for symbol, fraction in VULGAR.items():
        text = text.replace(symbol, " " + fraction)
    text = " ".join(text.split())

    match = re.fullmatch(rf"({NUMBER})\s*(.*)", text)
    if match:
        unit = match[2].rstrip(".")
        unit = ENGLISH_UNITS.get(unit, unit)
        if not unit:
            unit = "шт"
        if unit.rstrip(".") in UNITS or unit == "cup":
            try:
                amount = parse_number(match[1])
                return normalize_ingredient(Ingredient(name, amount, unit))
            except (ValueError, ZeroDivisionError):
                pass

    return Ingredient(name, note=measure or "Количество не указано")


def parse_meal_response(payload: dict, source_url: str = "") -> RecipeForShopping:
    """Convert one API response to the existing Recipe model."""
    if not isinstance(payload, dict):
        raise RecipeParseError("Invalid TheMealDB response")

    meals = payload.get("meals")
    if not isinstance(meals, list) or not meals:
        raise RecipeParseError("Recipe not found")

    meal = meals[0]
    if not isinstance(meal, dict):
        raise RecipeParseError("Invalid recipe")

    title = meal.get("strMeal")
    if not isinstance(title, str) or not title.strip():
        raise RecipeParseError("Recipe title is missing")

    ingredients = []
    for index in range(1, 21):
        name = meal.get(f"strIngredient{index}") or ""
        measure = meal.get(f"strMeasure{index}") or ""
        if not isinstance(name, str) or not isinstance(measure, str):
            raise RecipeParseError("Invalid ingredient")
        if name.strip():
            ingredients.append(parse_measure(name, measure.strip()))

    if not ingredients:
        raise RecipeParseError("Recipe has no ingredients")

    # The API does not provide a reliable original serving count.
    return RecipeForShopping(title.strip(), tuple(ingredients), None, source_url)


def import_meal(meal_id: str) -> RecipeForShopping:
    """Download a recipe by ID, not by an arbitrary user-supplied URL."""
    if not isinstance(meal_id, str) or not re.fullmatch(r"[0-9]{1,12}", meal_id):
        raise ValueError("Meal ID must contain only digits (1–12 characters)")

    url = API_URL + meal_id
    try:
        with urlopen(url, timeout=10) as response:
            raw = response.read(MAX_RESPONSE_SIZE + 1)
        if len(raw) > MAX_RESPONSE_SIZE:
            raise RecipeParseError("TheMealDB response is too large")
        payload = json.loads(raw)
    except OSError as error:
        raise RecipeParseError("Could not contact TheMealDB") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise RecipeParseError("Invalid TheMealDB JSON") from error

    return parse_meal_response(payload, url)
