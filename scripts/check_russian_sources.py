"""Live checks: two CC0 HTML pages, Racion search/detail, and open dataset."""
from app.domain.shopping import build_shopping_list
from app.services.gustivela import import_gustivela, SAMPLE_SLUGS
from app.services.racion import import_racion, search_racion
from app.services.unitools import load_unitools


def check(recipe):
    if not recipe.servings or not recipe.ingredients:
        raise ValueError("Incomplete recipe")
    items = build_shopping_list([(recipe, recipe.servings * 2)])
    if not items:
        raise ValueError("Shopping list is empty")
    print(f"PASS {recipe.title}: servings={recipe.servings}; ingredients={len(recipe.ingredients)}; shopping={len(items)}", flush=True)


def main():
    for slug in SAMPLE_SLUGS:
        check(import_gustivela(slug))
    results = search_racion("борщ")
    if not any(row["source_id"] == "borscht" for row in results):
        raise ValueError("Borscht not found in Racion")
    print(f"PASS Racion search: {len(results)} results", flush=True)
    check(import_racion("borscht"))
    recipes = load_unitools()
    if not recipes:
        raise ValueError("Empty UniTools dataset")
    for recipe in recipes.values():
        if not build_shopping_list([(recipe, recipe.servings * 2)]):
            raise ValueError(f"Empty shopping list: {recipe.title}")
    print(f"PASS UniTools: {len(recipes)} recipes; {sum(len(r.ingredients) for r in recipes.values())} ingredient rows", flush=True)


if __name__ == "__main__":
    main()
