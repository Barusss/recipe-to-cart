"""Opt-in live smoke test for the official recipe APIs."""
from app.services.mealdb import import_meal, search_meals
from app.services.recipe_parser import RecipeParseError
from app.domain.shopping import build_shopping_list
from app.services.wikibooks import import_wikibooks


def main():
    checks = [
        (import_meal, "52772"),
        (import_meal, "52771"),
        (import_wikibooks, "Салат из помидоров и огурцов"),
    ]
    failed = False
    try:
        results = search_meals("Arrabiata")
        if not any(meal.meal_id == "52771" for meal in results):
            raise RecipeParseError("Expected known recipe in search results")
        print(f"Search Arrabiata: results={len(results)}; found=52771")
    except (RecipeParseError, ValueError) as error:
        print(f"Search Arrabiata: ERROR: {error}")
        failed = True
    for importer, key in checks:
        try:
            recipe = importer(key)
            products = build_shopping_list([(recipe, None)])
            known = sum(item.amount is not None for item in recipe.ingredients)
            print(f"{key}: {recipe.title}; ingredients={len(recipe.ingredients)}; "
                  f"numeric={known}; shopping={len(products)}; "
                  f"servings={recipe.servings}; source={recipe.source_url}")
        except (RecipeParseError, ValueError) as error:
            print(f"{key}: ERROR: {error}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
