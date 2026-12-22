"""Application scenarios coordinating domain rules and repository ports."""
from dataclasses import replace

from app.domain.recipes import Recipe, RecipeIngredient
from app.domain.shopping import build_shopping_list
from app.domain.shopping_lists import ShoppingList, ShoppingListItem

from .errors import (
    InvalidRecipeSelection,
    InvalidShoppingRequest,
    RecipeNotFound,
    RecipePermissionDenied,
    ResourceNotFound,
    ShoppingListNotFound,
)
from .ports import (
    IngredientCatalog,
    RecipeImporter,
    RecipeRepository,
    ShoppingListRepository,
)


class RecipeUseCases:
    def __init__(
        self,
        recipes: RecipeRepository,
        importer: RecipeImporter,
    ):
        self.recipes = recipes
        self.importer = importer

    def list_visible(self, owner_id: int | None, search: str = "") -> list[Recipe]:
        return self.recipes.list_visible(owner_id, search)

    def get_visible(self, recipe_id: int, owner_id: int | None) -> Recipe | None:
        return self.recipes.get_visible(recipe_id, owner_id)

    def create(self, owner_id: int, attributes: dict) -> Recipe:
        values = dict(attributes)
        recipe = Recipe(
            owner_id=owner_id,
            title=values.pop("title"),
            instructions=values.pop("instructions", ""),
            servings=values.pop("servings"),
            description=values.pop("description", ""),
            source_url=values.pop("source_url", ""),
            is_published=values.pop("is_published", False),
            ingredients=tuple(values.pop("ingredients", ())),
        )
        if values:
            raise ValueError(f"Unsupported recipe fields: {', '.join(values)}")
        return self.recipes.save(recipe)

    def update(
        self,
        recipe_id: int,
        owner_id: int,
        changes: dict,
    ) -> Recipe:
        recipe = self.recipes.get_visible(recipe_id, owner_id)
        if recipe is None:
            raise RecipeNotFound("Recipe not found")
        if recipe.owner_id != owner_id:
            raise RecipePermissionDenied("Only the recipe owner can update it")
        return self.recipes.save(replace(recipe, **changes))

    def delete(self, recipe_id: int, owner_id: int):
        recipe = self.recipes.get_visible(recipe_id, owner_id)
        if recipe is None:
            raise RecipeNotFound("Recipe not found")
        if recipe.owner_id != owner_id:
            raise RecipePermissionDenied("Only the recipe owner can delete it")
        if not self.recipes.delete_owned(recipe_id, owner_id):
            raise RecipeNotFound("Recipe not found")

    def import_by_meal_id(self, owner_id: int, meal_id: str) -> Recipe:
        return self.import_recipe(owner_id, meal_id)

    def import_recipe(self, owner_id: int, key: str, description: str = "") -> Recipe:
        imported = self.importer.import_by_id(key)
        if (len(imported.title) > 200 or any(
            len(item.name) > 200 or len(item.note) > 200 or len(item.unit) > 32
            for item in imported.ingredients
        ) or (imported.servings is not None and imported.servings > 32767)):
            raise ValueError("Данные рецепта превышают допустимый размер")
        ingredients = tuple(
            RecipeIngredient(
                source_name=item.name,
                quantity=item.amount,
                unit=item.unit,
                note=item.note,
                ingredient_name=item.name,
            )
            for item in imported.ingredients
        )
        return self.recipes.save(
            Recipe(
                owner_id=owner_id,
                title=imported.title,
                description=description,
                instructions=imported.instructions,
                servings=imported.servings,
                source_url=imported.source_url,
                ingredients=ingredients,
            )
        )


class ShoppingListUseCases:
    def __init__(
        self,
        recipes: RecipeRepository,
        shopping_lists: ShoppingListRepository,
        ingredients: IngredientCatalog,
    ):
        self.recipes = recipes
        self.shopping_lists = shopping_lists
        self.ingredients = ingredients

    def list_owned(self, owner_id: int) -> list[ShoppingList]:
        return self.shopping_lists.list_owned(owner_id)

    def get_owned(
        self,
        shopping_list_id: int,
        owner_id: int,
    ) -> ShoppingList | None:
        return self.shopping_lists.get_owned(shopping_list_id, owner_id)

    def create_from_recipes(
        self,
        owner_id: int,
        name: str,
        selections: list[tuple[int, int | None]],
    ) -> ShoppingList:
        recipes = []
        for index, (recipe_id, servings) in enumerate(selections):
            recipe = self.recipes.get_visible(recipe_id, owner_id)
            if recipe is None:
                raise InvalidRecipeSelection(index, recipe_id)
            recipes.append((recipe.for_shopping(), servings))

        try:
            calculated = build_shopping_list(recipes)
        except ValueError as exc:
            raise InvalidShoppingRequest(str(exc)) from exc

        shopping_list = ShoppingList(
            owner_id=owner_id,
            name=name,
            items=tuple(
                self._shopping_item(item)
                for item in calculated
            ),
        )
        return self.shopping_lists.save(shopping_list)

    def _shopping_item(self, item):
        ingredient_id = self.ingredients.find_id_by_name(item.name)
        return ShoppingListItem(
            name=item.name,
            quantity=item.amount,
            unit=item.unit,
            note=item.note,
            ingredient_id=ingredient_id,
            ingredient_name=item.name if ingredient_id is not None else None,
        )

    def set_item_checked(
        self,
        shopping_list_id: int,
        item_id: int,
        owner_id: int,
        is_checked: bool,
    ) -> ShoppingList:
        shopping_list = self.shopping_lists.get_owned(shopping_list_id, owner_id)
        if shopping_list is None:
            raise ShoppingListNotFound("Shopping list not found")
        try:
            shopping_list.set_item_checked(item_id, is_checked)
        except LookupError as exc:
            raise ResourceNotFound("Shopping-list item not found") from exc
        return self.shopping_lists.save(shopping_list)

    def delete(self, shopping_list_id: int, owner_id: int):
        if not self.shopping_lists.delete_owned(shopping_list_id, owner_id):
            raise ShoppingListNotFound("Shopping list not found")
