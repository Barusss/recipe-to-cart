from fractions import Fraction
from io import StringIO
from unittest.mock import patch, Mock

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase
from django.urls import reverse

from app.domain.ingredients import Ingredient
from app.domain.shopping import RecipeForShopping
from app.models import Recipe
from app.services.source_http import SourceAccessError

RECIPE = RecipeForShopping("Салат", (Ingredient("яблоко", Fraction(100), "г"),),
                          2, "https://gustivela.com/ru/recipes/salad/")


class CrawlTests(TestCase):
    @patch.dict("app.management.commands.crawl_recipes.SOURCES", {
        "gustivela": (Mock(return_value=["salad"]), Mock(return_value=RECIPE), "CC0"),
    })
    def test_public_import_is_idempotent(self):
        for _ in range(2):
            call_command("crawl_recipes", "gustivela", limit=1, stdout=StringIO())
        self.assertEqual(Recipe.objects.count(), 1)
        recipe = Recipe.objects.get()
        self.assertTrue(recipe.is_published)
        self.assertFalse(recipe.owner.has_usable_password())
        self.assertEqual(recipe.recipe_ingredients.get().quantity, 100)

    @patch.dict("app.management.commands.crawl_recipes.SOURCES", {
        "gustivela": (Mock(return_value=["a", "b"]), Mock(side_effect=[RECIPE, SourceAccessError("429")]), "CC0"),
    })
    def test_access_error_stops_but_preserves_progress(self):
        with self.assertRaisesMessage(CommandError, "offset=1"):
            call_command("crawl_recipes", "gustivela", limit=2, stdout=StringIO())
        self.assertEqual(Recipe.objects.count(), 1)


class RussianImportWebTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_user(username="cook"))

    @patch("app.infrastructure.russian_source_importer.import_gustivela", return_value=RECIPE)
    def test_gustivela_full_url(self, importer):
        response = self.client.post(reverse("recipe-import-page"), {
            "source": "gustivela", "source_id": RECIPE.source_url,
        })
        importer.assert_called_once_with("salad")
        recipe = Recipe.objects.get()
        self.assertFalse(recipe.is_published)
        self.assertRedirects(response, reverse("recipe-edit", args=[recipe.id]) + "?imported=1")

    @patch("app.infrastructure.russian_source_importer.import_gustivela")
    def test_external_url_rejected(self, importer):
        self.client.post(reverse("recipe-import-page"), {"source": "gustivela", "source_id": "https://evil.example/a"})
        importer.assert_not_called()
        self.assertFalse(Recipe.objects.exists())

    @patch("app.web_views.search_racion", return_value=[{"title":"Борщ","source_id":"borscht"}])
    def test_racion_search(self, search):
        response = self.client.get(reverse("recipe-import-page"), {"racion_q":"борщ"})
        self.assertContains(response, "Борщ")
        search.assert_called_once_with("борщ")

    @patch("app.infrastructure.russian_source_importer.import_racion", return_value=RECIPE)
    def test_racion_import(self, importer):
        self.client.post(reverse("recipe-import-page"), {"source":"racion","source_id":"borscht"})
        importer.assert_called_once_with("borscht")
        self.assertFalse(Recipe.objects.get().is_published)
