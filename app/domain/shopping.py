"""Domain rules for scaling recipes and combining shopping items."""
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from .ingredients import Ingredient, normalize_ingredient


@dataclass(frozen=True)
class RecipeForShopping:
    title: str
    ingredients: tuple[Ingredient, ...]
    servings: int | None
    source_url: str = ""
    instructions: str = ""


def scale_ingredients(
    recipe: RecipeForShopping,
    servings: int | None = None,
) -> list[Ingredient]:
    if servings is None:
        factor = Fraction(1)
    else:
        if servings <= 0 or recipe.servings is None or recipe.servings <= 0:
            raise ValueError("Both original and requested servings must be positive")
        factor = Fraction(servings, recipe.servings)

    result = []
    for item in recipe.ingredients:
        item = normalize_ingredient(item)
        if item.amount is not None:
            item = Ingredient(item.name, item.amount * factor, item.unit, item.note)
        result.append(item)
    return result


def build_shopping_list(
    selections: Iterable[tuple[RecipeForShopping, int | None]],
) -> list[Ingredient]:
    """Group only known amounts with identical normalized names and units."""
    totals = {}
    unknown = []
    for recipe, servings in selections:
        for item in scale_ingredients(recipe, servings):
            if item.amount is None or item.note:
                unknown.append(item)
                continue
            key = (item.name, item.unit)
            totals[key] = totals.get(key, Fraction(0)) + item.amount
    result = [Ingredient(name, amount, unit)
              for (name, unit), amount in totals.items()]
    return sorted(result + unknown, key=lambda item: (item.name, item.unit))
