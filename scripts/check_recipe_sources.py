"""Live smoke checks of Russian user-facing imports and shopping aggregation."""
from functools import partial

from app.services.recipe_parser import RecipeParseError
from app.domain.shopping import build_shopping_list
from app.services.wikibooks import import_wikibooks


def main():
    checks = [
        (import_wikibooks, "Салат из помидоров и огурцов", 6),
        (partial(import_wikibooks, variant="Сырники 1"), "Сырники", 8),
        (partial(import_wikibooks, variant="Винегрет 1"), "Винегрет", 10),
        (partial(import_wikibooks, variant="Лангет 1"), "Лангет", 5),
        (partial(import_wikibooks, variant="Брецель 1"), "Брецель", 8),
        (partial(import_wikibooks, variant="Лабскаус 1"), "Лабскаус", 7),
        (partial(import_wikibooks, variant="Шарлотка (еврейский рецепт)"), "Шарлотка", 7),
    ]
    failed = False
    for importer, key, expected in checks:
        try:
            recipe = importer(key)
            products = build_shopping_list([(recipe, None)])
            if len(recipe.ingredients) != expected or not products:
                raise RecipeParseError("Unexpected ingredient count or empty shopping list")
            known = sum(item.amount is not None for item in recipe.ingredients)
            print(f"PASS {key}: {recipe.title}; ingredients={len(recipe.ingredients)}; "
                  f"numeric={known}; shopping={len(products)}; "
                  f"servings={recipe.servings}; source={recipe.source_url}", flush=True)
        except (RecipeParseError, ValueError) as error:
            print(f"FAIL {key}: {error}", flush=True)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
