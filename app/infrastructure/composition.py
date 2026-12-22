"""Composition root for wiring application use cases to Django adapters."""
from app.application.use_cases import RecipeUseCases, ShoppingListUseCases

from .django_repositories import (
    DjangoIngredientCatalog,
    DjangoRecipeRepository,
    DjangoShoppingListRepository,
)
from .mealdb_importer import TheMealDBImporter


def recipe_use_cases(importer=None) -> RecipeUseCases:
    return RecipeUseCases(
        recipes=DjangoRecipeRepository(),
        importer=importer if importer is not None else TheMealDBImporter(),
    )


def shopping_list_use_cases() -> ShoppingListUseCases:
    return ShoppingListUseCases(
        recipes=DjangoRecipeRepository(),
        shopping_lists=DjangoShoppingListRepository(),
        ingredients=DjangoIngredientCatalog(),
    )
