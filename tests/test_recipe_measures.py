import unittest
from fractions import Fraction

from app.domain.ingredients import Ingredient
from app.services.ingredient_measures import parse_measure
from app.domain.shopping import build_shopping_list


class IngredientMeasureTests(unittest.TestCase):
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
