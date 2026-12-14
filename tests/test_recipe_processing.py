import json
import unittest
from fractions import Fraction

from app.domain.ingredients import Ingredient, parse_ingredient
from app.services.recipe_parser import RecipeParseError, parse_recipe_html
from app.domain.shopping import (
    RecipeForShopping,
    build_shopping_list,
    scale_ingredients,
)


class IngredientTests(unittest.TestCase):
    def test_mass_and_aliases(self):
        self.assertEqual(parse_ingredient("0,5 кг муки"),
                         Ingredient("мука", Fraction(500), "г"))
        self.assertEqual(parse_ingredient("Мука — 200 г"),
                         Ingredient("мука", Fraction(200), "г"))

    def test_fraction_and_spoons(self):
        self.assertEqual(parse_ingredient("1 1/2 ч. л. соли"),
                         Ingredient("соль", Fraction(3, 2), "ч. л."))
        self.assertEqual(parse_ingredient("½ л молока"),
                         Ingredient("молоко", Fraction(500), "мл"))

    def test_count(self):
        self.assertEqual(parse_ingredient("2 яйца"),
                         Ingredient("яйцо", Fraction(2), "шт"))

    def test_name_aliases_and_explicit_separators(self):
        cases = (
            ("Помидоры:3", Ingredient("помидор", Fraction(3), "шт")),
            ("2 томата", Ingredient("помидор", Fraction(2), "шт")),
            ("Огурцы—2", Ingredient("огурец", Fraction(2), "шт")),
            ("Морковь – 200 г", Ingredient("морковь", Fraction(200), "г")),
            ("Чеснок:2 зубчика", Ingredient("чеснок", Fraction(2), "зубчик")),
            ("Соль:250 миллиграммов", Ingredient("соль", Fraction(1, 4), "г")),
            ("1 миллилитр воды", Ingredient("вода", Fraction(1), "мл")),
        )
        for line, expected in cases:
            with self.subTest(line=line):
                self.assertEqual(parse_ingredient(line), expected)

    def test_do_not_guess_ambiguous_suffix_amount(self):
        for line in ("мука: 2", "мука: -200 г", "томатная паста: 2",
                     "помидоры: 2–3", "чеснок: 2"):
            with self.subTest(line=line):
                self.assertIsNone(parse_ingredient(line).amount)
                self.assertEqual(parse_ingredient(line).note, line)

    def test_unknown_not_lost(self):
        for line in ("соль по вкусу", "2–3 помидора", "1/0 г соли",
                     "2 стакана муки", "0 г сахара", "мука 2 - 3 г"):
            with self.subTest(line=line):
                item = parse_ingredient(line)
                self.assertIsNone(item.amount)
                self.assertEqual(item.note, line)

    def test_empty(self):
        with self.assertRaises(ValueError):
            parse_ingredient("  ")


class RecipeParserTests(unittest.TestCase):
    def test_graph_and_invalid_script(self):
        data = {"@graph": [
            {"@type": "WebPage"},
            {"@type": ["Thing", "Recipe"], "name": "Блины",
             "recipeYield": ["4 порции"], "recipeIngredient": ["200 г муки",
                                                               "2 яйца"]},
        ]}
        html = ('<script type="application/ld+json">broken</script>'
                '<script type="application/ld+json">'
                + json.dumps(data) + '</script>')
        recipe = parse_recipe_html(html, "https://example.org/pancakes")
        self.assertEqual(recipe.title, "Блины")
        self.assertEqual(recipe.servings, 4)
        self.assertEqual(len(recipe.ingredients), 2)
        self.assertEqual(recipe.source_url, "https://example.org/pancakes")

    def test_duplicate_recipe_nodes_are_allowed(self):
        recipe = {"@type": "Recipe", "name": "Суп",
                  "recipeIngredient": ["1 л воды"], "recipeYield": [4, "4 порции"]}
        html = ('<script type="application/ld+json">'
                + json.dumps([recipe, recipe]) + '</script>')
        self.assertEqual(parse_recipe_html(html).servings, 4)

    def test_different_recipe_nodes_are_rejected(self):
        recipe = {"@type": "Recipe", "name": "Суп",
                  "recipeIngredient": ["1 л воды"]}
        alternative = dict(recipe, recipeIngredient=["2 л воды"])
        html = ('<script type="application/ld+json">'
                + json.dumps([recipe, alternative]) + '</script>')
        with self.assertRaisesRegex(RecipeParseError, "Multiple different"):
            parse_recipe_html(html)

    def test_conflicting_portion_values_are_unknown(self):
        for values in ([4, 6], ["4 порции", "1 loaf"], [4, "4-6 portions"]):
            with self.subTest(values=values):
                recipe = {"@type": "Recipe", "name": "Суп",
                          "recipeIngredient": ["1 л воды"], "recipeYield": values}
                html = ('<script type="application/ld+json">'
                        + json.dumps(recipe) + '</script>')
                self.assertIsNone(parse_recipe_html(html).servings)

    def test_missing_recipe(self):
        with self.assertRaises(RecipeParseError):
            parse_recipe_html("<html>Нет рецепта</html>")

    def test_unknown_servings(self):
        html = ('<script type="application/ld+json">'
                '{"@type":"Recipe","name":"Суп","recipeIngredient":["1 л воды"],'
                '"recipeYield":"4-6 portions"}</script>')
        self.assertIsNone(parse_recipe_html(html).servings)


class ShoppingTests(unittest.TestCase):
    def test_aggregate_scaled(self):
        first = RecipeForShopping("Первый", (parse_ingredient("200 г муки"),), 2)
        second = RecipeForShopping("Второй", (parse_ingredient("0,3 кг муки"),), 4)
        self.assertEqual(build_shopping_list([(first, 4), (second, 2)]),
                         [Ingredient("мука", Fraction(550), "г")])

    def test_aggregate_explicit_aliases_without_merging_different_products(self):
        recipe = RecipeForShopping("Салат", tuple(map(parse_ingredient, [
            "Помидоры:2", "3 томата", "Помидоры черри: 2 шт",
            "100 г томатной пасты",
        ])), 2)
        result = build_shopping_list([(recipe, 2)])
        self.assertEqual(result, [
            Ingredient("помидор", Fraction(5), "шт"),
            Ingredient("помидоры черри", Fraction(2), "шт"),
            Ingredient("томатной пасты", Fraction(100), "г"),
        ])

    def test_incompatible_and_unknown(self):
        recipe = RecipeForShopping("Тест", tuple(map(parse_ingredient, [
            "100 г молока", "200 мл молока", "соль по вкусу", "соль по вкусу",
        ])), 2)
        result = build_shopping_list([(recipe, 4)])
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0].amount, 200)
        self.assertEqual(result[1].amount, 400)
        self.assertIsNone(result[2].amount)
        self.assertIsNone(result[3].amount)

    def test_missing_or_invalid_servings(self):
        recipe = RecipeForShopping("Тест", (parse_ingredient("2 яйца"),), None)
        self.assertEqual(scale_ingredients(recipe)[0].amount, 2)
        for servings in (0, 3):
            with self.assertRaises(ValueError):
                scale_ingredients(recipe, servings)

    def test_empty_selection(self):
        self.assertEqual(build_shopping_list([]), [])


if __name__ == "__main__":
    unittest.main()
