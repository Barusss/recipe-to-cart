"""Persistence ports used by application use cases."""
from typing import Protocol

from app.domain.recipes import Recipe
from app.domain.shopping import RecipeForShopping
from app.domain.shopping_lists import ShoppingList


class IngredientCatalog(Protocol):
    def find_id_by_name(self, name: str) -> int | None: ...


class RecipeImporter(Protocol):
    def import_by_id(self, meal_id: str) -> RecipeForShopping: ...


class RecipeRepository(Protocol):
    def list_visible(
        self,
        owner_id: int | None,
        search: str = "",
    ) -> list[Recipe]: ...

    def get_visible(self, recipe_id: int, owner_id: int | None) -> Recipe | None: ...

    def save(self, recipe: Recipe) -> Recipe: ...

    def delete_owned(self, recipe_id: int, owner_id: int) -> bool: ...


class ShoppingListRepository(Protocol):
    def list_owned(self, owner_id: int) -> list[ShoppingList]: ...

    def get_owned(
        self,
        shopping_list_id: int,
        owner_id: int,
    ) -> ShoppingList | None: ...

    def save(self, shopping_list: ShoppingList) -> ShoppingList: ...

    def delete_owned(self, shopping_list_id: int, owner_id: int) -> bool: ...
