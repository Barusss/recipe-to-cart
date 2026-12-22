import unittest
from fractions import Fraction

from app.domain.ingredients import Ingredient
from app.domain.shopping import RecipeForShopping, build_shopping_list
from app.services.mealdb_ru import localize_meal
from app.services.recipe_parser import RecipeParseError


class LocalizationTests(unittest.TestCase):
    def test_localization_preserves_amounts_and_normalizes_products(self):
        recipe = RecipeForShopping("Spicy Arrabiata Penne", (
            Ingredient("garlic", Fraction(3), "зубчик"),
            Ingredient("water", Fraction(1, 2), "cup"),
            Ingredient("salt", note="to taste"),
        ), None)
        translated = localize_meal(recipe)
        self.assertEqual(translated.ingredients, (
            Ingredient("чеснок", Fraction(3), "зубчик"),
            Ingredient("вода", Fraction(1, 2), "чашка"),
            Ingredient("соль", note="по вкусу"),
        ))
        manual = RecipeForShopping("Рецепт", (
            Ingredient("чеснока", Fraction(2), "зубчик"),
        ), None)
        self.assertIn(Ingredient("чеснок", Fraction(5), "зубчик"),
                      build_shopping_list([(translated, None), (manual, None)]))

    def test_untranslated_data_is_not_accepted(self):
        for title, ingredient in (
            ("Unknown recipe", Ingredient("water")),
            ("Spicy Arrabiata Penne", Ingredient("unknown")),
            ("Spicy Arrabiata Penne", Ingredient("salt", note="unknown measure")),
        ):
            with self.subTest(title=title, ingredient=ingredient):
                with self.assertRaises(RecipeParseError):
                    localize_meal(RecipeForShopping(title, (ingredient,), None))

    def test_quantity_with_qualifier_is_retained_and_not_merged(self):
        from app.domain.ingredients import parse_ingredient
        self.assertEqual(parse_ingredient("картофель: 500 г. (хороший для варки)"),
                         Ingredient("картофель", Fraction(500), "г", "хороший для варки"))
        self.assertEqual(parse_ingredient("соль (по желанию)").name, "соль")
