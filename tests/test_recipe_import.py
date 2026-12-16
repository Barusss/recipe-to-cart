import json
import unittest
from fractions import Fraction
from unittest.mock import patch

from app.domain.ingredients import Ingredient
from app.services.mealdb import API_URL, import_meal, parse_measure, parse_meal_response
from app.services.recipe_parser import RecipeParseError
from app.domain.shopping import build_shopping_list


class MealDBTests(unittest.TestCase):
    def setUp(self):
        self.payload = {"meals": [{
            "strMeal": "Example recipe",
            "strIngredient1": "Flour",
            "strMeasure1": "200 g",
            "strIngredient2": "Water",
            "strMeasure2": "1/2 cup",
            "strIngredient3": "Salt",
            "strMeasure3": "to taste",
            "strIngredient4": "Eggs",
            "strMeasure4": "2",
            "strIngredient20": "Oil",
            "strMeasure20": "1 tablespoon",
        }]}

    def test_measure(self):
        self.assertEqual(parse_measure("Flour", "0.5 kg"),
                         Ingredient("flour", Fraction(500), "г"))
        self.assertEqual(parse_measure("Water", "½ cup"),
                         Ingredient("water", Fraction(1, 2), "cup"))
        self.assertEqual(parse_measure("Eggs", "2"),
                         Ingredient("eggs", Fraction(2), "шт"))
        self.assertEqual(parse_measure("Oil", "2 tablespoons"),
                         Ingredient("oil", Fraction(2), "ст. л."))

    def test_mass_and_explicit_count_measures(self):
        cases = [
            ("Chicken", "1 lb", Ingredient("chicken", Fraction("453.59237"), "г")),
            ("Butter", "2 ounces", Ingredient("butter", Fraction("56.69904625"), "г")),
            ("Garlic", "3 cloves", Ingredient("garlic", Fraction(3), "зубчик")),
            ("Bay", "2 leaves", Ingredient("bay", Fraction(2), "лист")),
        ]
        for name, measure, expected in cases:
            with self.subTest(measure=measure):
                self.assertEqual(parse_measure(name, measure), expected)

    def test_mass_aggregation_and_distinct_count_units(self):
        from app.domain.shopping import RecipeForShopping

        recipe = RecipeForShopping("Test", (
            parse_measure("Butter", "1 lb"),
            parse_measure("Butter", "16 oz"),
            parse_measure("Garlic", "2 cloves"),
            parse_measure("Garlic", "1"),
        ), None)
        result = build_shopping_list([(recipe, None)])
        self.assertEqual(result, [
            Ingredient("butter", Fraction("907.18474"), "г"),
            Ingredient("garlic", Fraction(2), "зубчик"),
            Ingredient("garlic", Fraction(1), "шт"),
        ])

    def test_unknown_measure(self):
        for measure in ("1 (12 oz.)", "2-3", "to taste", "1/0 g", "1 tin", "2 fl oz"):
            with self.subTest(measure=measure):
                self.assertEqual(parse_measure("Salt", measure),
                                 Ingredient("salt", note=measure))

    def test_parse_recipe(self):
        recipe = parse_meal_response(self.payload, API_URL + "123")
        self.assertEqual(recipe.title, "Example recipe")
        self.assertEqual(recipe.source_url, API_URL + "123")
        self.assertIsNone(recipe.servings)
        self.assertEqual(len(recipe.ingredients), 5)
        self.assertEqual(recipe.ingredients[-1].name, "oil")

    def test_shopping_list(self):
        recipe = parse_meal_response(self.payload)
        result = build_shopping_list([(recipe, None), (recipe, None)])
        flour = next(item for item in result if item.name == "flour")
        self.assertEqual(flour.amount, 400)
        with self.assertRaises(ValueError):
            build_shopping_list([(recipe, 4)])

    @patch("app.services.mealdb.urlopen")
    def test_import(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        response.read.return_value = json.dumps(self.payload).encode()
        recipe = import_meal("123")
        mock_open.assert_called_once_with(API_URL + "123", timeout=10)
        self.assertEqual(recipe.title, "Example recipe")

    @patch("app.services.mealdb.urlopen")
    def test_invalid_id(self, mock_open):
        with self.assertRaises(ValueError):
            import_meal("https://example.org")
        mock_open.assert_not_called()

    @patch("app.services.mealdb.urlopen", side_effect=TimeoutError)
    def test_network_error(self, mock_open):
        with self.assertRaises(RecipeParseError):
            import_meal("123")

    @patch("app.services.mealdb.urlopen")
    def test_bad_json(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        response.read.return_value = b"not JSON"
        with self.assertRaises(RecipeParseError):
            import_meal("123")

    @patch("app.services.mealdb.urlopen")
    def test_large_response(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        response.read.return_value = b"x" * 1_000_001
        with self.assertRaises(RecipeParseError):
            import_meal("123")

    def test_recipe_not_found(self):
        for meals in (None, []):
            with self.subTest(meals=meals):
                with self.assertRaisesRegex(RecipeParseError, "^Recipe not found$"):
                    parse_meal_response({"meals": meals})

    def test_malformed_lookup_is_not_reported_as_not_found(self):
        for payload in ({}, {"meals": {}}, {"meals": False},
                        {"meals": self.payload["meals"] * 2}):
            with self.subTest(payload=payload):
                with self.assertRaises(RecipeParseError) as error:
                    parse_meal_response(payload)
                self.assertNotEqual(str(error.exception), "Recipe not found")

    def test_reject_invalid_ingredient_fields(self):
        for name, measure in ((0, ""), ("Flour", False), ("", "10 g"),
                              ("---", "2 g"), ([], "10 g")):
            with self.subTest(name=name, measure=measure):
                meal = {"strMeal": "Test", "strIngredient1": "Eggs",
                        "strMeasure1": "2", "strIngredient2": name,
                        "strMeasure2": measure}
                with self.assertRaises(RecipeParseError):
                    parse_meal_response({"meals": [meal]})

    def test_null_and_empty_optional_fields_are_allowed(self):
        meal = {"strMeal": "Test", "strIngredient1": "Salt",
                "strMeasure1": None, "strIngredient2": None,
                "strMeasure2": ""}
        recipe = parse_meal_response({"meals": [meal]})
        self.assertEqual(recipe.ingredients, (
            Ingredient("salt", note="Количество не указано"),
        ))


if __name__ == "__main__":
    unittest.main()
