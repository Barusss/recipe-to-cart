from fractions import Fraction
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APITestCase

from app.domain.ingredients import Ingredient
from app.domain.shopping import RecipeForShopping
from app.models import Recipe
from app.services.source_http import SourceMissing


class RussianSourceAPITests(APITestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="cook")
        self.client.force_authenticate(self.owner)

    @patch("app.infrastructure.russian_source_importer.import_gustivela")
    def test_gustivela_import_and_shopping(self, importer):
        importer.return_value = RecipeForShopping(
            "Салат", (Ingredient("яблоко", Fraction(2), "шт"),), 4,
            "https://gustivela.com/ru/recipes/salad/", "Нарезать.",
        )
        result = self.client.post("/api/v1/recipes/import/", {
            "source": "gustivela", "source_id": "salad",
        }, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["instructions"], "Нарезать.")
        self.assertFalse(result.data["is_published"])
        self.assertIn("CC0", result.data["description"])
        shopping = self.client.post("/api/v1/shopping-lists/", {
            "name": "Покупки", "recipes": [{"recipe_id": result.data["id"], "servings": 8}],
        }, format="json")
        self.assertEqual(shopping.status_code, 201)
        self.assertEqual(shopping.data["items"][0]["quantity"], "4.000")

    @patch("app.infrastructure.russian_source_importer.import_racion")
    def test_racion_import_and_missing(self, importer):
        importer.return_value = RecipeForShopping("Борщ", (Ingredient("свекла", Fraction(80), "г"),),
                                                    1, "https://racion.app/recipe/borscht")
        data = {"source": "racion", "source_id": "borscht"}
        self.assertEqual(self.client.post("/api/v1/recipes/import/", data, format="json").status_code, 201)
        importer.side_effect = SourceMissing("not found")
        self.assertEqual(self.client.post("/api/v1/recipes/import/", data, format="json").status_code, 404)

    @patch("app.infrastructure.russian_source_importer.import_gustivela")
    def test_reject_arbitrary_urls(self, importer):
        response = self.client.post("/api/v1/recipes/import/", {
            "source": "gustivela", "source_id": "https://example.com/",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        importer.assert_not_called()

    @patch("app.views.search_racion")
    def test_external_search_requires_auth_and_returns_ids(self, search):
        search.return_value = [{"source": "racion", "source_id": "borscht", "title": "Борщ"}]
        path = "/api/v1/recipes/sources/search/?q=борщ"
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data[0]["source_id"], "borscht")
        search.assert_called_once_with("борщ")
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(path).status_code, (401, 403))


class UniToolsCatalogTests(TestCase):
    @patch("app.management.commands.seed_unitools_recipes.load_unitools")
    def test_seed_published_deduplicated_catalog(self, load):
        load.return_value = {"test": RecipeForShopping(
            "Салат", (Ingredient("яблоко", Fraction(2), "шт"),), 2,
            "https://theunitools.com/ru/data#test", "Нарезать.",
        )}
        call_command("seed_unitools_recipes")
        call_command("seed_unitools_recipes")
        self.assertEqual(Recipe.objects.count(), 1)
        recipe = Recipe.objects.get()
        self.assertTrue(recipe.is_published)
        self.assertFalse(recipe.owner.has_usable_password())
        self.assertIn("CC BY-SA", recipe.description)
        self.assertEqual(recipe.instructions, "Нарезать.")
