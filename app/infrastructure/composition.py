"""Composition root for wiring application use cases to Django adapters."""
from app.application.use_cases import RecipeUseCases, ShoppingListUseCases

from .django_repositories import (
    DjangoIngredientCatalog,
    DjangoRecipeRepository,
    DjangoShoppingListRepository,
)
from .mealdb_importer import TheMealDBImporter


def recipe_use_cases() -> RecipeUseCases:
    return RecipeUseCases(
        recipes=DjangoRecipeRepository(),
        importer=TheMealDBImporter(),
    )


def shopping_list_use_cases() -> ShoppingListUseCases:
    return ShoppingListUseCases(
        recipes=DjangoRecipeRepository(),
        shopping_lists=DjangoShoppingListRepository(),
        ingredients=DjangoIngredientCatalog(),
    )
