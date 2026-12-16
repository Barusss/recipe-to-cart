from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from app.management.commands.seed_demo_recipes import (
    DEMO_USERNAME,
    SAMPLE_RECIPES,
)
from app.models import Ingredient, Recipe, RecipeIngredient


class RecipeCatalogViewTests(TestCase):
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
        self.published = Recipe.objects.create(
            owner=self.owner,
            title="Куриный суп",
            description="Лёгкий суп с лапшой",
            instructions="Сварить.",
            servings=4,
            is_published=True,
        )
        self.other_published = Recipe.objects.create(
            owner=self.other,
            title="Овощное рагу",
            description="Сезонные овощи в одной кастрюле",
            instructions="Потушить.",
            servings=3,
            is_published=True,
        )
        self.owner_draft = Recipe.objects.create(
            owner=self.owner,
            title="Секретный черновик",
            description="Пока не опубликован",
            instructions="",
            servings=2,
            is_published=False,
        )
        self.other_draft = Recipe.objects.create(
            owner=self.other,
            title="Чужой черновик",
            description="Не должен быть виден",
            instructions="",
            servings=2,
            is_published=False,
        )
        ingredient = Ingredient.objects.create(name="курица")
        RecipeIngredient.objects.create(
            recipe=self.published,
            ingredient=ingredient,
            source_name="курица",
            quantity=400,
            unit="г",
        )

    def test_catalog_url(self):
        self.assertEqual(reverse("recipe-catalog"), "/recipes/")

    def test_anonymous_catalog_shows_only_published_recipes(self):
        response = self.client.get(reverse("recipe-catalog"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/catalog.html")
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "Куриный суп")
        self.assertContains(response, "Овощное рагу")
        self.assertContains(response, "курица")
        self.assertNotContains(response, "Секретный черновик")
        self.assertNotContains(response, "Чужой черновик")
        self.assertContains(response, "рецептов: <strong>2</strong>", html=False)

    def test_authenticated_user_sees_own_draft_but_not_another_draft(self):
        self.client.force_login(self.owner)

        response = self.client.get(reverse("recipe-catalog"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Секретный черновик")
        self.assertContains(response, "Черновик")
        self.assertNotContains(response, "Чужой черновик")
        self.assertContains(response, "рецептов: <strong>3</strong>", html=False)

    def test_search_filters_by_title(self):
        response = self.client.get(reverse("recipe-catalog"), {"q": "суп"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Куриный суп")
        self.assertNotContains(response, "Овощное рагу")
        self.assertContains(response, 'value="суп"')
        self.assertContains(
            response,
            "найдено рецептов: <strong>1</strong>",
            html=False,
        )

    def test_search_filters_by_description(self):
        response = self.client.get(
            reverse("recipe-catalog"),
            {"q": "овощи"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Овощное рагу")
        self.assertNotContains(response, "Куриный суп")

    def test_search_does_not_expose_other_users_drafts(self):
        response = self.client.get(
            reverse("recipe-catalog"),
            {"q": "черновик"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Секретный черновик")
        self.assertNotContains(response, "Чужой черновик")
        self.assertContains(response, "ничего не найдено")
        self.assertContains(response, "Сбросить поиск")

    def test_blank_search_shows_all_visible_recipes(self):
        response = self.client.get(reverse("recipe-catalog"), {"q": "   "})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Куриный суп")
        self.assertContains(response, "Овощное рагу")

    def test_navigation_contains_catalog_link(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, reverse("recipe-catalog"))
        self.assertContains(response, "Рецепты")


class SeedDemoRecipesCommandTests(TestCase):
    def test_command_creates_seven_published_recipes_and_is_idempotent(self):
        call_command("seed_demo_recipes", stdout=StringIO())

        self.assertEqual(Recipe.objects.count(), len(SAMPLE_RECIPES))
        self.assertEqual(len(SAMPLE_RECIPES), 7)
        self.assertEqual(
            Recipe.objects.filter(is_published=True).count(),
            len(SAMPLE_RECIPES),
        )
        owner = get_user_model().objects.get(username=DEMO_USERNAME)
        self.assertFalse(owner.has_usable_password())
        for recipe in Recipe.objects.all():
            self.assertEqual(recipe.owner_id, owner.id)
            self.assertTrue(recipe.recipe_ingredients.exists())
            self.assertTrue(recipe.instructions)

        call_command("seed_demo_recipes", stdout=StringIO())

        self.assertEqual(Recipe.objects.count(), len(SAMPLE_RECIPES))
        self.assertEqual(
            RecipeIngredient.objects.count(),
            sum(len(item["ingredients"]) for item in SAMPLE_RECIPES),
        )

    def test_seeded_recipes_are_visible_in_catalog(self):
        call_command("seed_demo_recipes", stdout=StringIO())

        response = self.client.get(reverse("recipe-catalog"))

        self.assertEqual(response.status_code, 200)
        for sample in SAMPLE_RECIPES:
            self.assertContains(response, sample["title"])
        self.assertContains(
            response,
            f"рецептов: <strong>{len(SAMPLE_RECIPES)}</strong>",
            html=False,
        )
