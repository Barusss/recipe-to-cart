from fractions import Fraction
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from app.domain.ingredients import Ingredient
from app.domain.shopping import RecipeForShopping
from app.models import Recipe
from app.services.recipe_parser import RecipeParseError
from app.services.source_http import SourceMissing


class SourceSearchAPITests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(get_user_model().objects.create_user(username="cook"))
        self.url = reverse("recipe-source-search")

    @patch("app.views.search_racion", return_value=[])
    def test_default_search_is_russian(self, search):
        response = self.client.get(self.url, {"q": "борщ"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])
        search.assert_called_once_with("борщ")

    @patch("app.views.search_racion", side_effect=ValueError("invalid query"))
    def test_invalid_query(self, search):
        self.assertEqual(self.client.get(self.url, {"q": ""}).status_code, 400)

    @patch("app.views.search_racion", side_effect=RecipeParseError("Источник недоступен"))
    def test_provider_error(self, search):
        self.assertEqual(self.client.get(self.url, {"q": "борщ"}).status_code, 502)

    @patch("app.views.search_racion")
    def test_removed_source_rejected(self, search):
        self.assertEqual(self.client.get(self.url, {"source": "mealdb", "q": "pasta"}).status_code, 400)
        search.assert_not_called()

    def test_requires_authentication(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.url, {"q": "борщ"}).status_code, (401, 403))


class RecipeImportPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="cook")
        self.url = reverse("recipe-import-page")

    def test_anonymous_user_is_redirected_to_login(self):
        self.assertRedirects(self.client.get(self.url), f"{reverse('login')}?next={self.url}")

    def test_only_russian_sources_are_displayed(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertTemplateUsed(response, "recipes/import.html")
        for label in ("Gustivela", "Викиучебник", "Рацион", "csrfmiddlewaretoken"):
            self.assertContains(response, label)
        self.assertNotContains(response, "TheMealDB")

    @patch("app.web_views.search_racion", return_value=[])
    def test_empty_search(self, search):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.url, {"racion_q": "борщ"}), "Ничего не найдено")

    @patch("app.web_views.search_racion", side_effect=RecipeParseError("Источник недоступен"))
    def test_search_error(self, search):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.url, {"racion_q": "борщ"}), "Источник недоступен")

    @patch("app.infrastructure.russian_source_importer.import_gustivela")
    def test_post_creates_draft(self, importer):
        importer.return_value = RecipeForShopping(
            "Салат", (Ingredient("огурец", Fraction(200), "г"),), None,
            "https://gustivela.com/ru/recipes/salad/",
        )
        self.client.force_login(self.user)
        response = self.client.post(self.url, {"source": "gustivela", "source_id": "salad"}, follow=True)
        recipe = Recipe.objects.get()
        self.assertFalse(recipe.is_published)
        self.assertEqual(recipe.owner, self.user)
        self.assertContains(response, "Рецепт импортирован как черновик")
        self.assertContains(response, 'value="200"')

    @patch("app.infrastructure.russian_source_importer.import_gustivela", side_effect=SourceMissing("Рецепт не найден"))
    def test_missing_recipe(self, importer):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {"source": "gustivela", "source_id": "missing"}, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, "Рецепт не найден")
        self.assertFalse(Recipe.objects.exists())

    @patch("app.infrastructure.russian_source_importer.import_gustivela", side_effect=RecipeParseError("Источник недоступен"))
    def test_provider_error(self, importer):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {"source": "gustivela", "source_id": "salad"}, follow=True)
        self.assertContains(response, "Источник недоступен")
        self.assertFalse(Recipe.objects.exists())

    def test_removed_source_rejected(self):
        self.client.force_login(self.user)
        for data in ({"source": "mealdb", "meal_id": "123"}, {"meal_id": "123"}):
            response = self.client.post(self.url, data, follow=True)
            self.assertRedirects(response, self.url)
            self.assertContains(response, "Некорректный источник")
        self.assertFalse(Recipe.objects.exists())
