"""Run one reviewed external browser recipe sample without storing data."""
import argparse

from app.domain.shopping import build_shopping_list
from app.services.browser_recipes import SAMPLES, SourceAccessError, import_sample
from app.services.recipe_parser import RecipeParseError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", choices=SAMPLES)
    args = parser.parse_args()
    try:
        recipe = import_sample(args.sample)
        items = build_shopping_list([(recipe, None)])
    except SourceAccessError as error:
        print(f"SKIP {args.sample}: {error}")
        return 2
    except RecipeParseError as error:
        print(f"FAIL {args.sample}: {error}")
        return 1
    print(f"PASS {args.sample}: {recipe.title}; ingredients={len(recipe.ingredients)}; "
          f"numeric={sum(item.amount is not None for item in recipe.ingredients)}; "
          f"shopping={len(items)}; servings={recipe.servings}; source={recipe.source_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
