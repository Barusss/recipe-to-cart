import json
import unittest
from unittest.mock import patch
from fractions import Fraction

from app.domain.ingredients import Ingredient
from app.domain.shopping import build_shopping_list
from app.services.gustivela import import_gustivela, parse_gustivela, recipe_url
from app.services.racion import import_racion, parse_racion, search_racion
from app.services.recipe_parser import RecipeParseError
from app.services.unitools import parse_unitools


class RussianSourcesTests(unittest.TestCase):
    def test_gustivela_recipe_and_instructions(self):
        html = '<script type="application/ld+json">' + json.dumps({
            "@type": "Recipe", "name": "Салат", "recipeYield": "4 servings",
            "recipeIngredient": ["250 г Шпинат", "1 щепотка Соль"],
            "recipeInstructions": [{"@type": "HowToStep", "text": "Перемешать."}],
        }, ensure_ascii=False) + "</script>"
        recipe = parse_gustivela(html, recipe_url("salad"))
        self.assertEqual(recipe.servings, 4)
        self.assertEqual(recipe.instructions, "Перемешать.")
        self.assertIn(Ingredient("шпинат", Fraction(500), "г"),
                      build_shopping_list([(recipe, 8)]))

    @patch("app.services.gustivela.fetch")
    @patch("app.services.gustivela.honor_robots")
    def test_no_arbitrary_gustivela_urls(self, robots, fetch):
        for value in ("https://evil.example/", "../other", "x?y=1", "x%2fy"):
            with self.assertRaises(ValueError):
                import_gustivela(value)
        robots.assert_not_called()
        fetch.assert_not_called()

    def test_racion_per_serving_and_no_proprietary_text(self):
        recipe = parse_racion({"id": "borscht", "title": "Борщ",
                               "ingredients": [{"name": "Свёкла", "amount": 80, "unit": "g"}],
                               "steps": ["Not copied"]}, "borscht")
        self.assertEqual(recipe.servings, 1)
        self.assertEqual(recipe.instructions, "")
        self.assertEqual(build_shopping_list([(recipe, 3)])[0],
                         Ingredient("свекла", Fraction(240), "г"))

    @patch("app.services.racion.fetch")
    def test_racion_search_encodes_query(self, fetch):
        fetch.return_value = json.dumps({"items": [{"ID": "borscht", "Title": "Борщ"}]}).encode()
        self.assertEqual(search_racion("борщ")[0]["source_id"], "borscht")
        self.assertIn("lang=ru", fetch.call_args.args[0])
        with self.assertRaises(ValueError):
            import_racion("../bad")

    def test_structured_unknown_quantity_is_not_guessed(self):
        for amount, unit in [(None, "g"), (True, "g"), (-1, "g"), (2, "bucket")]:
            with self.subTest(amount=amount, unit=unit), self.assertRaises(RecipeParseError):
                parse_racion({"id": "x", "title": "Борщ",
                              "ingredients": [{"name": "Свекла", "amount": amount, "unit": unit}]}, "x")

    def test_unitools_license_and_units(self):
        payload = {"license": "CC BY-SA 4.0", "recipes": [{
            "slug": "test", "name": {"ru": "Салат", "en": "Salad"}, "baseServings": 2,
            "ingredients": [
                {"name": {"ru": "Яблоко"}, "quantity": 2, "unit": "piece"},
                {"name": {"ru": "Соль"}, "quantity": None, "unit": "toTaste"},
            ],
            "steps": [{"text": {"ru": "Нарезать."}}],
        }]}
        recipe = parse_unitools(payload)["test"]
        self.assertEqual(recipe.ingredients, (Ingredient("яблоко", Fraction(2), "шт"),
                                             Ingredient("соль", note="по вкусу")))
        self.assertEqual(recipe.instructions, "Нарезать.")
        payload["license"] = "unknown"
        with self.assertRaises(RecipeParseError):
            parse_unitools(payload)
