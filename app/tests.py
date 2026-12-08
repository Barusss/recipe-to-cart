from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
)


class RecipeModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="cook")
        self.recipe = Recipe.objects.create(
            owner=self.user,
            title="Блины",
            instructions="Смешать и пожарить.",
            servings=4,
        )

    def test_recipe_ingredient_keeps_unknown_quantity(self):
        ingredient = Ingredient.objects.create(name="соль")
        recipe_ingredient = RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=ingredient,
            source_name="соль по вкусу",
            note="по вкусу",
        )

        self.assertIsNone(recipe_ingredient.quantity)
        self.assertEqual(self.recipe.recipe_ingredients.get(), recipe_ingredient)


class ShoppingListModelTests(TestCase):
    def test_item_can_be_checked_and_keep_unknown_quantity(self):
        user = get_user_model().objects.create_user(username="shopper")
        shopping_list = ShoppingList.objects.create(owner=user, name="На неделю")
        item = ShoppingListItem.objects.create(
            shopping_list=shopping_list,
            name="соль по вкусу",
        )

        self.assertFalse(item.is_checked)
        self.assertIsNone(item.quantity)

        item.is_checked = True
        item.save()
        item.refresh_from_db()

        self.assertTrue(item.is_checked)
        self.assertEqual(shopping_list.items.get(), item)
