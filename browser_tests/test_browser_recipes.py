import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from app.domain.ingredients import Ingredient
from app.domain.shopping import build_shopping_list
from app.services.browser_recipes import (
    SourceAccessError,
    create_driver,
    import_sample,
    parse_openstove,
    parse_public_domain,
    read_rendered_recipe,
)
from app.services.recipe_parser import RecipeParseError
from app.services.gustivela import import_gustivela, recipe_url
from app.services.source_http import SourceMissing
from selenium.common.exceptions import TimeoutException


OPENSTOVE = """
<h1>Example salad</h1>
<div data-serving-control data-base-servings="2"></div>
<ul>
<li data-ingredient data-name="Flour" data-quantity="0.2" data-unit="kg">Flour</li>
<li data-ingredient data-name="Oil" data-quantity="1/2" data-unit="cup">Oil</li>
<li data-ingredient data-name="Salt" data-unit="to taste">Salt</li>
</ul>
"""
PUBLIC_DOMAIN = """
<h1>Example pancakes</h1>
<h3>Ingredients</h3><ul><li>100 grams flour</li><li>1/2 cup milk</li>
<li>salt to taste</li></ul>
<h3>Directions</h3><ol><li>Mix.</li></ol>
"""


class ParserTests(unittest.TestCase):
    def test_openstove_attributes_and_portions(self):
        recipe = parse_openstove(OPENSTOVE, "https://example.test/recipe")
        self.assertEqual(recipe.servings, 2)
        self.assertEqual(recipe.ingredients, (
            Ingredient("flour", Fraction(200), "г"),
            Ingredient("oil", Fraction(1, 2), "cup"),
            Ingredient("salt", note="to taste"),
        ))
        self.assertEqual(build_shopping_list([(recipe, 4)])[0].amount, 400)

    def test_public_domain_heading_scope(self):
        recipe = parse_public_domain(PUBLIC_DOMAIN, "https://example.test/recipe")
        self.assertIsNone(recipe.servings)
        self.assertEqual(recipe.ingredients, (
            Ingredient("flour", Fraction(100), "г"),
            Ingredient("milk", Fraction(1, 2), "cup"),
            Ingredient("salt to taste", note="salt to taste"),
        ))

    def test_ambiguous_lists_rejected(self):
        with self.assertRaises(RecipeParseError):
            parse_public_domain(PUBLIC_DOMAIN.replace(
                "<h3>Directions", "<ul><li>extra</li></ul><h3>Directions"
            ), "")
        with self.assertRaises(RecipeParseError):
            parse_openstove("<h1>No ingredients</h1>", "")

    @patch("app.services.browser_recipes.create_driver")
    @patch("app.services.browser_recipes.honor_robots",
           side_effect=SourceAccessError("disallowed"))
    def test_disallowed_page_never_opens_browser(self, mock_robots, mock_driver):
        with self.assertRaises(SourceAccessError):
            import_sample("openstove-salad")
        mock_driver.assert_not_called()

    @patch("app.services.browser_recipes.honor_robots")
    def test_arbitrary_url_rejected(self, mock_robots):
        with self.assertRaises(ValueError):
            import_sample("https://example.test")
        mock_robots.assert_not_called()


class BrowserTests(unittest.TestCase):
    def test_javascript_generated_ingredients(self):
        html = """<!doctype html><meta charset="utf-8"><h1>Dynamic salad</h1>
        <div data-serving-control data-base-servings="2"></div><ul id="rows"></ul>
        <script>
        setTimeout(() => {
            document.querySelector('#rows').innerHTML =
                '<li data-ingredient data-name="Flour" data-quantity="200" ' +
                'data-unit="g">200 g flour</li>';
        }, 400);
        </script>"""
        with TemporaryDirectory() as directory:
            page = Path(directory) / "recipe.html"
            page.write_text(html, encoding="utf-8")
            driver = create_driver()
            try:
                recipe = read_rendered_recipe(driver, page.as_uri(), "openstove")
            finally:
                driver.quit()
        self.assertEqual(recipe.ingredients, (
            Ingredient("flour", Fraction(200), "г"),
        ))
        self.assertEqual(recipe.servings, 2)
        self.assertEqual(build_shopping_list([(recipe, 4)])[0].amount, 400)


class GustivelaBrowserTests(unittest.TestCase):
    def test_browser_reads_structured_recipe(self):
        html = """<!doctype html><meta charset="utf-8"><h1>Салат</h1>
        <script type="application/ld+json">
        {"@type":"Recipe","name":"Салат","recipeYield":"2 servings",
         "recipeIngredient":["100 г яблока"],"recipeInstructions":[{"text":"Нарезать."}]}
        </script>"""
        with TemporaryDirectory() as directory:
            page = Path(directory) / "recipe.html"
            page.write_text(html, encoding="utf-8")
            driver = create_driver()
            try:
                recipe = read_rendered_recipe(driver, page.as_uri(), "gustivela")
            finally:
                driver.quit()
        self.assertEqual(recipe.servings, 2)
        self.assertEqual(recipe.instructions, "Нарезать.")
        self.assertEqual(recipe.ingredients, (Ingredient("яблоко", Fraction(100), "г"),))


class ProductionImportTests(unittest.TestCase):
    @patch("app.services.gustivela.honor_robots")
    @patch("app.services.browser_recipes.create_driver")
    @patch("app.services.browser_recipes.read_rendered_recipe")
    def test_api_adapter_uses_browser_and_closes_it(self, read, create, robots):
        self.assertIs(import_gustivela("salad"), read.return_value)
        robots.assert_called_once_with(recipe_url("salad"))
        read.assert_called_once_with(create.return_value, recipe_url("salad"), "gustivela")
        create.return_value.quit.assert_called_once()

    @patch("app.services.gustivela.honor_robots", side_effect=SourceAccessError("denied"))
    @patch("app.services.browser_recipes.create_driver")
    def test_production_robots_denial(self, create, robots):
        with self.assertRaises(SourceAccessError):
            import_gustivela("salad")
        create.assert_not_called()

    @patch("app.services.gustivela.honor_robots")
    @patch("app.services.browser_recipes.create_driver")
    @patch("app.services.browser_recipes.read_rendered_recipe", side_effect=TimeoutException())
    def test_browser_timeout_closes_session(self, read, create, robots):
        with self.assertRaises(RecipeParseError):
            import_gustivela("salad")
        create.return_value.quit.assert_called_once()

    def test_http_errors_and_unexpected_navigation(self):
        driver = Mock()
        url = recipe_url("salad")
        driver.current_url = url
        driver.execute_script.return_value = 404
        with self.assertRaises(SourceMissing):
            read_rendered_recipe(driver, url, "gustivela")
        driver.execute_script.return_value = 429
        with self.assertRaises(SourceAccessError):
            read_rendered_recipe(driver, url, "gustivela")
        driver.current_url = "https://example.test/"
        with self.assertRaises(SourceAccessError):
            read_rendered_recipe(driver, url, "gustivela")


if __name__ == "__main__":
    unittest.main()
