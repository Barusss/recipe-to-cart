from decimal import Decimal
from fractions import Fraction

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from app.models import Ingredient, Recipe, RecipeIngredient
from app.presentation import format_quantity


class QuantityFormattingTests(SimpleTestCase):
    def test_formats_fraction_as_compact_decimal(self):
        self.assertEqual(format_quantity(Fraction(200)), "200")
        self.assertEqual(format_quantity(Fraction(1, 2)), "0.5")
        self.assertEqual(format_quantity(Fraction(1, 3)), "0.333")
        self.assertEqual(format_quantity(None), "")


class RecipeDetailViewTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username="owner",
            password="Strong-Pass-938!",
        )
        self.other = user_model.objects.create_user(
            username="other",
            password="Strong-Pass-938!",
        )
        self.recipe = Recipe.objects.create(
            owner=self.owner,
            title="Блины на молоке",
            description="Тонкие домашние блины.",
            instructions="Смешать ингредиенты.\nОбжарить с двух сторон.",
            servings=4,
            source_url="https://example.test/bliny",
            is_published=True,
        )
        flour = Ingredient.objects.create(name="мука")
        RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("200.000"),
            unit="г",
        )
        salt = Ingredient.objects.create(name="соль")
        RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=salt,
            source_name="соль",
            quantity=None,
            note="по вкусу",
        )
        self.draft = Recipe.objects.create(
            owner=self.owner,
            title="Секретный черновик",
            description="Ещё не опубликован.",
            instructions="",
            servings=2,
            is_published=False,
        )

    def test_route_path(self):
        self.assertEqual(
            reverse("recipe-page", args=[self.recipe.pk]),
            f"/recipes/{self.recipe.pk}/",
        )

    def test_anonymous_can_open_published_recipe(self):
        response = self.client.get(
            reverse("recipe-page", args=[self.recipe.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/detail.html")
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "Блины на молоке")
        self.assertContains(response, "Тонкие домашние блины.")
        self.assertContains(response, "owner")
        self.assertContains(response, "мука")
        self.assertContains(response, "200")
        self.assertContains(response, "г")
        self.assertContains(response, "соль")
        self.assertContains(response, "по вкусу")
        self.assertContains(response, "Смешать ингредиенты.")
        self.assertContains(response, "Обжарить с двух сторон.")
        self.assertContains(response, "https://example.test/bliny")
        self.assertNotContains(response, "Черновик")

    def test_draft_is_hidden_from_anonymous_and_other_users(self):
        url = reverse("recipe-page", args=[self.draft.pk])

        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_owner_can_view_own_draft_with_badge(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("recipe-page", args=[self.draft.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Секретный черновик")
        self.assertContains(response, "Черновик")
        self.assertContains(response, "Ингредиенты не указаны.")
        self.assertContains(response, "Инструкция пока не добавлена.")

    def test_missing_recipe_returns_404(self):
        response = self.client.get(reverse("recipe-page", args=[999999]))

        self.assertEqual(response.status_code, 404)

    def test_catalog_cards_link_to_recipe_page(self):
        response = self.client.get(reverse("recipe-catalog"))

        self.assertContains(
            response,
            reverse("recipe-page", args=[self.recipe.pk]),
        )
        self.assertContains(response, "Открыть рецепт")
