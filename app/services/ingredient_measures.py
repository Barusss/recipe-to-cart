"""Parse separate ingredient quantities for structured recipe sources."""
import re

from app.domain.ingredients import (
    Ingredient, NUMBER, UNITS, VULGAR, clean, normalize_ingredient,
    normalize_name, parse_number,
)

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
