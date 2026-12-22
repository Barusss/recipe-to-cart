"""Structured Russian ingredient data, shared by Racion and UniTools."""
import json
import re
from fractions import Fraction
from app.domain.ingredients import Ingredient, UNITS, clean, normalize_ingredient
from app.services.recipe_parser import RecipeParseError


def read_json(raw):
    try:
        return json.loads(raw, parse_float=Fraction)
    except (ValueError, UnicodeError) as exc:
        raise RecipeParseError("Некорректный JSON источника") from exc


def russian_text(value):
    if not isinstance(value, str) or not re.search("[А-Яа-яЁё]", value):
        raise RecipeParseError("Отсутствует русский текст")
    return value.strip()


def structured_ingredient(name, quantity, unit, note=""):
    name = russian_text(name)
    if unit == "toTaste" and quantity is None:
        return normalize_ingredient(Ingredient(name, note="; ".join(filter(None, ("по вкусу", note)))))
    if not isinstance(unit, str) or clean(unit).rstrip(".") not in UNITS:
        raise RecipeParseError("Неизвестная единица измерения")
    if isinstance(quantity, bool) or not isinstance(quantity, (int, float, Fraction)):
        raise RecipeParseError("Некорректное количество")
    try:
        return normalize_ingredient(Ingredient(name, Fraction(str(quantity)), unit, note))
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        raise RecipeParseError("Некорректное количество") from exc
