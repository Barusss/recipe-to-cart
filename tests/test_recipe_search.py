import json
import unittest
from unittest.mock import patch

from app.services.mealdb import SEARCH_URL, MealSummary, search_meals
from app.services.recipe_parser import RecipeParseError


class MealSearchTests(unittest.TestCase):
    @patch("app.services.mealdb.urlopen")
    def test_search_encodes_query_and_returns_unique_summaries(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        response.read.return_value = json.dumps({"meals": [
            {"idMeal": "123", "strMeal": " Fish & chips "},
            {"idMeal": "456", "strMeal": "Fish pie"},
            {"idMeal": "123", "strMeal": "Fish & chips"},
        ]}).encode()
        self.assertEqual(search_meals(" fish & chips "), [
            MealSummary("123", "Fish & chips"),
            MealSummary("456", "Fish pie"),
        ])
        mock_open.assert_called_once_with(
            SEARCH_URL + "?s=fish+%26+chips", timeout=10,
        )
        response.read.assert_called_once_with(1_000_001)

    @patch("app.services.mealdb.urlopen")
    def test_empty_results(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        for meals in (None, []):
            with self.subTest(meals=meals):
                response.read.return_value = json.dumps({"meals": meals}).encode()
                self.assertEqual(search_meals("unknown"), [])

    @patch("app.services.mealdb.urlopen")
    def test_invalid_query_does_not_contact_provider(self, mock_open):
        for query in ("", "  ", "x" * 101, None):
            with self.subTest(query=query):
                with self.assertRaises(ValueError):
                    search_meals(query)
        mock_open.assert_not_called()

    @patch("app.services.mealdb.urlopen")
    def test_invalid_provider_payload(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        for payload in ({}, {"meals": {}}, {"meals": [None]},
                        {"meals": [{"idMeal": "abc", "strMeal": "Test"}]},
                        {"meals": [{"idMeal": "123", "strMeal": " "}]}, []):
            with self.subTest(payload=payload):
                response.read.return_value = json.dumps(payload).encode()
                with self.assertRaises(RecipeParseError):
                    search_meals("fish")

    @patch("app.services.mealdb.urlopen", side_effect=TimeoutError)
    def test_network_failure(self, mock_open):
        with self.assertRaises(RecipeParseError):
            search_meals("fish")

    @patch("app.services.mealdb.urlopen")
    def test_invalid_json_and_oversized_response(self, mock_open):
        response = mock_open.return_value.__enter__.return_value
        for raw in (b"not json", b"x" * 1_000_001):
            with self.subTest(length=len(raw)):
                response.read.return_value = raw
                with self.assertRaises(RecipeParseError):
                    search_meals("fish")


if __name__ == "__main__":
    unittest.main()
