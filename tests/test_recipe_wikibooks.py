import json
import unittest
from fractions import Fraction
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from app.domain.ingredients import Ingredient
from app.services.recipe_parser import RecipeParseError
from app.domain.shopping import build_shopping_list
from app.services.wikibooks import import_wikibooks, parse_wikibooks_response


def page(html, title="Рецепт:Тест", revision=123):
    return {"parse": {"title": title, "text": html, "revid": revision}}


HTML = """
<table><tr><th>Порций:</th><td>4</td></tr></table>
<div class="mw-heading"><h2>Ингредиенты</h2>
<span class="mw-editsection">править</span></div>
<ul><li>200 г <a href="/wiki/Мука">муки</a></li>
<li>соль по вкусу</li><li>2 яйца</li></ul>
<h2>Приготовление</h2><ol><li>Смешать.</li></ol>
"""


class WikibooksTests(unittest.TestCase):
    def test_single_recipe(self):
        recipe = parse_wikibooks_response(page(HTML))
        self.assertEqual(recipe.title, "Тест")
        self.assertEqual(recipe.servings, 4)
        self.assertEqual(recipe.source_url,
                         "https://ru.wikibooks.org/w/index.php?oldid=123")
        self.assertEqual(recipe.ingredients, (
            Ingredient("мука", Fraction(200), "г"),
            Ingredient("соль", note="соль по вкусу"),
            Ingredient("яйцо", Fraction(2), "шт"),
        ))
        products = build_shopping_list([(recipe, 8)])
        self.assertEqual(products[0].amount, 400)

    def test_unknown_servings(self):
        recipe = parse_wikibooks_response(page(HTML.replace(">4<", ">2-3<")))
        self.assertIsNone(recipe.servings)
        with self.assertRaises(ValueError):
            build_shopping_list([(recipe, 4)])

    def test_multiple_variants_rejected(self):
        for html in (
            "<h2>Ингредиенты</h2><ul><li>1 яйцо</li></ul>"
            "<ul><li>2 яйца</li></ul>",
            "<h2>Состав</h2><ul><li>1 яйцо</li></ul>"
            "<h2>Состав</h2><ul><li>2 яйца</li></ul>",
            "<h2>Состав</h2><ul><li>1 яйцо</li></ul>"
            "<h3>Вариант 2</h3><ul><li>2 яйца</li></ul>",
            "<h2>Вариант 1</h2><h3>Состав</h3>"
            "<ul><li>1 яйцо</li></ul><h2>Вариант 2</h2>",
            "<h2>Ингредиенты</h2><p>Первый вариант</p>"
            "<ul><li>1 яйцо</li></ul>",
            "<h2>Ингредиенты</h2><ul><li>1 яйцо<ul>"
            "<li>2 яйца</li></ul></li></ul>",
        ):
            with self.subTest(html=html), self.assertRaises(RecipeParseError):
                parse_wikibooks_response(page(html))

    def test_missing_data(self):
        for payload in ({"error": {}}, page("<p>Нет списка</p>"),
                        page(HTML, revision=None), page(HTML, title="Справка")):
            with self.subTest(payload=payload), self.assertRaises(RecipeParseError):
                parse_wikibooks_response(payload)

    @patch("app.services.wikibooks.urlopen")
    def test_import(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        response.read.return_value = json.dumps(page(HTML)).encode()
        recipe = import_wikibooks("Тест")
        request = mock_open.call_args.args[0]
        query = parse_qs(urlsplit(request.full_url).query)
        self.assertEqual(urlsplit(request.full_url).hostname, "ru.wikibooks.org")
        self.assertEqual(query["page"], ["Рецепт:Тест"])
        self.assertIn("RecipeToCart", request.get_header("User-agent"))
        self.assertEqual(mock_open.call_args.kwargs["timeout"], 10)
        self.assertEqual(recipe.servings, 4)

    @patch("app.services.wikibooks.urlopen", side_effect=TimeoutError)
    def test_network_error(self, mock_open):
        with self.assertRaises(RecipeParseError):
            import_wikibooks("Тест")

    @patch("app.services.wikibooks.urlopen")
    def test_invalid_response(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        for raw in (b"not JSON", b"x" * 1_000_001):
            response.read.return_value = raw
            with self.subTest(size=len(raw)), self.assertRaises(RecipeParseError):
                import_wikibooks("Тест")

    def test_explicit_variant_and_ordered_ingredients(self):
        html = """
        <table><tr><th>Порций:</th><td>4</td></tr></table>
        <h2>Сырники 1</h2><h3>Состав</h3>
        <ol><li>500 г творога</li><li>1 яйцо</li></ol>
        <h3>Приготовление</h3><p>Смешать.</p>
        <h2>Сырники 2</h2><h3>Состав</h3>
        <ul><li>200 г муки</li></ul>
        """
        with self.assertRaises(RecipeParseError):
            parse_wikibooks_response(page(html))
        recipe = parse_wikibooks_response(page(html), "Сырники 1")
        self.assertEqual(recipe.ingredients, (
            Ingredient("творог", Fraction(500), "г"),
            Ingredient("яйцо", Fraction(1), "шт"),
        ))
        self.assertIsNone(recipe.servings)
        with self.assertRaises(RecipeParseError):
            parse_wikibooks_response(page(html), "Несуществующий")
