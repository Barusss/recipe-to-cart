from fractions import Fraction
from unittest import TestCase

from app.application.use_cases import (
    InvalidShoppingRequest,
    RecipeNotFound,
    RecipeUseCases,
    ShoppingListUseCases,
)
from app.domain.ingredients import Ingredient as ShoppingIngredient
from app.domain.recipes import Recipe as RecipeAggregate
from app.domain.recipes import RecipeIngredient
from app.domain.shopping import RecipeForShopping
from app.domain.shopping_lists import ShoppingList, ShoppingListItem


class MemoryRecipeRepository:
    def __init__(self):
        self.recipes = {}
        self.next_id = 1

    def list_visible(self, owner_id, search=""):
        recipes = [
            recipe for recipe in self.recipes.values()
            if recipe.is_published or recipe.owner_id == owner_id
        ]
        if search:
            recipes = [
                recipe for recipe in recipes
                if search.lower() in recipe.title.lower()
                or search.lower() in recipe.description.lower()
            ]
        return recipes

    def get_visible(self, recipe_id, owner_id):
        recipe = self.recipes.get(recipe_id)
        if recipe and (recipe.is_published or recipe.owner_id == owner_id):
            return recipe
        return None

    def save(self, recipe):
        if recipe.id is None:
            recipe.id = self.next_id
            self.next_id += 1
        self.recipes[recipe.id] = recipe
        return recipe

    def delete_owned(self, recipe_id, owner_id):
        recipe = self.recipes.get(recipe_id)
        if recipe is None or recipe.owner_id != owner_id:
            return False
        del self.recipes[recipe_id]
        return True


class MemoryShoppingListRepository:
    def __init__(self):
        self.lists = {}
        self.next_id = 1
        self.next_item_id = 1

    def list_owned(self, owner_id):
        return [
            shopping_list for shopping_list in self.lists.values()
            if shopping_list.owner_id == owner_id
        ]

    def get_owned(self, shopping_list_id, owner_id):
        shopping_list = self.lists.get(shopping_list_id)
        if shopping_list and shopping_list.owner_id == owner_id:
            return shopping_list
        return None

    def save(self, shopping_list):
        if shopping_list.id is None:
            shopping_list.id = self.next_id
            self.next_id += 1
        for item in shopping_list.items:
            if item.id is None:
                item.id = self.next_item_id
                self.next_item_id += 1
        self.lists[shopping_list.id] = shopping_list
        return shopping_list

    def delete_owned(self, shopping_list_id, owner_id):
        if self.get_owned(shopping_list_id, owner_id) is None:
            return False
        del self.lists[shopping_list_id]
        return True


class MemoryIngredientCatalog:
    def __init__(self):
        self.ids_by_name = {}

    def find_id_by_name(self, name):
        return self.ids_by_name.get(name.casefold())


class FakeRecipeImporter:
    def __init__(self, recipe):
        self.recipe = recipe

    def import_by_id(self, meal_id):
        return self.recipe


class RecipeUseCaseTests(TestCase):
    def setUp(self):
        self.repository = MemoryRecipeRepository()
        self.importer = FakeRecipeImporter(
            RecipeForShopping(
                title="Импорт",
                ingredients=(
                    ShoppingIngredient("рис", Fraction(200), "г"),
                ),
                servings=None,
                source_url="https://example.test/recipe",
            )
        )
        self.use_cases = RecipeUseCases(self.repository, self.importer)

    def test_create_recipe_assigns_owner_and_defaults_to_draft(self):
        recipe = self.use_cases.create(
            owner_id=7,
            attributes={
                "title": "Блины",
                "servings": 4,
                "ingredients": (
                    RecipeIngredient(
                        source_name="мука",
                        quantity=Fraction(200),
                        unit="г",
                        ingredient_name="мука",
                    ),
                ),
            },
        )

        self.assertEqual(recipe.owner_id, 7)
        self.assertFalse(recipe.is_published)
        self.assertEqual(recipe.instructions, "")
        self.assertEqual(recipe.ingredients[0].quantity, Fraction(200))

    def test_update_preserves_fields_omitted_from_patch(self):
        recipe = self.use_cases.create(
            owner_id=7,
            attributes={"title": "Блины", "servings": 4},
        )

        updated = self.use_cases.update(
            recipe.id,
            owner_id=7,
            changes={"title": "Тонкие блины"},
        )

        self.assertEqual(updated.title, "Тонкие блины")
        self.assertEqual(updated.servings, 4)

    def test_update_rejects_another_users_published_recipe(self):
        recipe = self.use_cases.create(
            owner_id=7,
            attributes={
                "title": "Общий",
                "servings": 2,
                "is_published": True,
            },
        )

        with self.assertRaises(PermissionError):
            self.use_cases.update(
                recipe.id,
                owner_id=8,
                changes={"title": "Чужой"},
            )

    def test_update_missing_recipe_raises_not_found(self):
        with self.assertRaises(RecipeNotFound):
            self.use_cases.update(
                recipe_id=999,
                owner_id=7,
                changes={"title": "Нет"},
            )

    def test_import_saves_a_private_recipe_with_unknown_servings(self):
        recipe = self.use_cases.import_by_meal_id(owner_id=7, meal_id="123")

        self.assertEqual(recipe.title, "Импорт")
        self.assertEqual(recipe.servings, None)
        self.assertFalse(recipe.is_published)
        self.assertEqual(recipe.ingredients[0].ingredient_name, "рис")


class ShoppingListUseCaseTests(TestCase):
    def setUp(self):
        self.recipes = MemoryRecipeRepository()
        self.lists = MemoryShoppingListRepository()
        self.ingredients = MemoryIngredientCatalog()
        self.ingredients.ids_by_name["мука"] = 42
        self.use_cases = ShoppingListUseCases(
            self.recipes,
            self.lists,
            self.ingredients,
        )
        self.first = self.recipes.save(
            RecipeAggregate(
                owner_id=7,
                title="Первый",
                instructions="",
                servings=2,
                is_published=True,
                ingredients=(
                    RecipeIngredient(
                        source_name="мука",
                        quantity=Fraction(200),
                        unit="г",
                        ingredient_name="мука",
                    ),
                ),
            )
        )
        self.second = self.recipes.save(
            RecipeAggregate(
                owner_id=7,
                title="Второй",
                instructions="",
                servings=4,
                is_published=True,
                ingredients=(
                    RecipeIngredient(
                        source_name="мука",
                        quantity=Fraction(300),
                        unit="г",
                        ingredient_name="мука",
                    ),
                ),
            )
        )

    def test_create_list_scales_and_combines_recipe_ingredients(self):
        shopping_list = self.use_cases.create_from_recipes(
            owner_id=7,
            name="На выходные",
            selections=[
                (self.first.id, 4),
                (self.second.id, 2),
            ],
        )

        self.assertEqual(len(shopping_list.items), 1)
        self.assertEqual(shopping_list.items[0].quantity, Fraction(550))
        self.assertEqual(shopping_list.items[0].name, "мука")
        self.assertEqual(shopping_list.items[0].ingredient_id, 42)

    def test_create_list_rejects_another_users_private_recipe(self):
        private_recipe = self.recipes.save(
            RecipeAggregate(
                owner_id=8,
                title="Личный",
                instructions="",
                servings=2,
            )
        )

        with self.assertRaises(InvalidShoppingRequest):
            self.use_cases.create_from_recipes(
                owner_id=7,
                name="Недоступный",
                selections=[(private_recipe.id, None)],
            )

    def test_check_item_and_read_list_are_owner_scoped(self):
        shopping_list = self.lists.save(
            ShoppingList(
                owner_id=7,
                name="Список",
                items=(ShoppingListItem(name="соль по вкусу"),),
            )
        )

        checked = self.use_cases.set_item_checked(
            shopping_list.id,
            item_id=shopping_list.items[0].id,
            owner_id=7,
            is_checked=True,
        )

        self.assertTrue(checked.items[0].is_checked)
        self.assertIsNone(self.use_cases.get_owned(shopping_list.id, owner_id=8))
