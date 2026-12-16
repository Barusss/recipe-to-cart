from dataclasses import replace
from fractions import Fraction

from django.contrib.auth import get_user_model
from django.test import TestCase

from app.domain.recipes import Recipe as RecipeAggregate
from app.domain.recipes import RecipeIngredient as RecipeLine
from app.domain.shopping_lists import ShoppingList as ShoppingListAggregate
from app.domain.shopping_lists import ShoppingListItem as ShoppingItem
from app.infrastructure.django_repositories import (
    DjangoRecipeRepository,
    DjangoShoppingListRepository,
)
from app.models import Ingredient, Recipe, RecipeIngredient, ShoppingListItem


class DjangoRecipeRepositoryTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="owner")
        self.other_user = get_user_model().objects.create_user(username="other")
        self.repository = DjangoRecipeRepository()

    def test_round_trip_and_replace_child_rows_without_changing_ids(self):
        flour = Ingredient.objects.create(name="мука")
        recipe = RecipeAggregate(
            owner_id=self.owner.pk,
            title="Блины",
            instructions="Смешать и пожарить.",
            servings=4,
            ingredients=(
                RecipeLine(
                    source_name="мука",
                    quantity=Fraction(200),
                    unit="г",
                    ingredient_id=flour.pk,
                    ingredient_name=flour.name,
                ),
                RecipeLine(
                    source_name="соль по вкусу",
                    note="по вкусу",
                ),
            ),
        )

        saved = self.repository.save(recipe)

        self.assertIsNotNone(saved.id)
        self.assertEqual(saved.owner_id, self.owner.pk)
        self.assertEqual(len(saved.ingredients), 2)
        flour_line = saved.ingredients[0]
        self.assertEqual(flour_line.quantity, Fraction(200))
        self.assertEqual(flour_line.ingredient_name, "мука")
        self.assertEqual(
            saved.for_shopping().ingredients[0].name,
            "мука",
        )

        updated = replace(saved, title="Блины тонкие")
        updated.ingredients = (flour_line,)
        saved_again = self.repository.save(updated)

        self.assertEqual(saved_again.title, "Блины тонкие")
        self.assertEqual(saved_again.ingredients[0].id, flour_line.id)
        self.assertEqual(
            RecipeIngredient.objects.filter(recipe_id=saved.id).count(),
            1,
        )

    def test_visibility_and_delete_are_scoped_to_owner(self):
        published = Recipe.objects.create(
            owner=self.owner,
            title="Открытый",
            instructions="",
            servings=2,
            is_published=True,
        )
        draft = Recipe.objects.create(
            owner=self.owner,
            title="Черновик",
            instructions="",
            servings=2,
        )

        self.assertEqual(
            [recipe.id for recipe in self.repository.list_visible(None)],
            [published.pk],
        )
        self.assertEqual(
            {recipe.id for recipe in self.repository.list_visible(self.owner.pk)},
            {published.pk, draft.pk},
        )
        self.assertIsNone(self.repository.get_visible(draft.pk, self.other_user.pk))
        self.assertFalse(self.repository.delete_owned(draft.pk, self.other_user.pk))
        self.assertTrue(self.repository.delete_owned(draft.pk, self.owner.pk))

    def test_repository_does_not_transfer_recipe_ownership(self):
        recipe = self.repository.save(
            RecipeAggregate(
                owner_id=self.owner.pk,
                title="Мой рецепт",
                instructions="",
                servings=1,
            )
        )

        with self.assertRaises(PermissionError):
            self.repository.save(replace(recipe, owner_id=self.other_user.pk))

    def test_quantity_outside_database_range_is_a_domain_error(self):
        recipe = RecipeAggregate(
            owner_id=self.owner.pk,
            title="Необычное количество",
            instructions="",
            servings=1,
            ingredients=(
                RecipeLine(
                    source_name="мука",
                    quantity=Fraction(10**30),
                ),
            ),
        )

        with self.assertRaisesRegex(ValueError, "supported model range"):
            self.repository.save(recipe)

        self.assertFalse(Recipe.objects.filter(title=recipe.title).exists())


class DjangoShoppingListRepositoryTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="shopper")
        self.other_user = get_user_model().objects.create_user(username="other")
        self.repository = DjangoShoppingListRepository()

    def test_round_trip_and_checked_state(self):
        flour = Ingredient.objects.create(name="мука")
        shopping_list = ShoppingListAggregate(
            owner_id=self.owner.pk,
            name="На выходные",
            items=(
                ShoppingItem(
                    name="мука",
                    quantity=Fraction(1, 3),
                    unit="кг",
                    ingredient_id=flour.pk,
                    ingredient_name=flour.name,
                ),
            ),
        )

        saved = self.repository.save(shopping_list)

        self.assertIsNotNone(saved.id)
        self.assertEqual(saved.items[0].quantity, Fraction(333, 1000))
        saved.set_item_checked(saved.items[0].id, True)
        checked = self.repository.save(saved)

        self.assertTrue(checked.items[0].is_checked)
        self.assertTrue(
            ShoppingListItem.objects.get(pk=checked.items[0].id).is_checked
        )
        self.assertIsNone(
            self.repository.get_owned(checked.id, self.other_user.pk)
        )
