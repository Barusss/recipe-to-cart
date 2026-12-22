from fractions import Fraction
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from app.domain.ingredients import Ingredient as ProcessingIngredient
from app.domain.shopping import RecipeForShopping
from app.models import Recipe
from app.services.mealdb import MealSummary
from app.services.recipe_parser import RecipeParseError


class MealDBSearchAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )
        self.client.force_authenticate(self.user)
        self.url = "/api/v1/recipes/sources/search/"

    @patch("app.views.search_meals")
    def test_mealdb_search_returns_selectable_results(self, search_meals_mock):
        search_meals_mock.return_value = [
            MealSummary("52772", "Teriyaki Chicken Casserole"),
            MealSummary("52771", "Spicy Arrabiata Penne"),
        ]

        response = self.client.get(
            self.url,
            {"source": "mealdb", "q": "  Arrabiata  "},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 2)
        self.assertEqual(
            response.data[0],
            {
                "source": "mealdb",
                "source_id": "52772",
                "title": "Teriyaki Chicken Casserole",
                "source_url": (
                    "https://www.themealdb.com/api/json/v1/1/lookup.php?i=52772"
                ),
            },
        )
        search_meals_mock.assert_called_once_with("  Arrabiata  ")

    @patch("app.views.search_meals", return_value=[])
    def test_mealdb_search_empty_results(self, search_meals_mock):
        response = self.client.get(
            self.url,
            {"source": "mealdb", "q": "unknown"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

    @patch("app.views.search_meals", side_effect=ValueError("invalid query"))
    def test_mealdb_search_invalid_query(self, search_meals_mock):
        response = self.client.get(
            self.url,
            {"source": "mealdb", "q": ""},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("q", response.data)

    @patch(
        "app.views.search_meals",
        side_effect=RecipeParseError("Could not contact TheMealDB"),
    )
    def test_mealdb_search_provider_error(self, search_meals_mock):
        response = self.client.get(
            self.url,
            {"source": "mealdb", "q": "Arrabiata"},
        )

        self.assertEqual(response.status_code, 502)
        self.assertIn("detail", response.data)

    def test_mealdb_search_requires_authentication(self):
        self.client.force_authenticate(None)

        response = self.client.get(
            self.url,
            {"source": "mealdb", "q": "Arrabiata"},
        )

        self.assertIn(response.status_code, (401, 403))


class RecipeImportPageTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )
        self.url = reverse("recipe-import-page")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(self.url)

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={self.url}",
        )

    def test_authenticated_user_gets_import_page(self):
        self.client.force_login(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/import.html")
        self.assertContains(response, reverse("recipe-source-search"))
        self.assertContains(response, reverse("recipe-import"))
        self.assertContains(response, "static/js/recipe_import.js")
        self.assertContains(response, "import-search-form")
        self.assertContains(response, "csrfmiddlewaretoken")

    @patch("app.web_views.search_meals")
    def test_server_side_search_renders_results(self, search_meals_mock):
        search_meals_mock.return_value = [
            MealSummary("52772", "Teriyaki Chicken Casserole"),
        ]
        self.client.force_login(self.user)

        response = self.client.get(self.url, {"q": "Teriyaki"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Teriyaki Chicken Casserole")
        self.assertContains(response, 'value="52772"')
        self.assertContains(response, "Импортировать")
        search_meals_mock.assert_called_once_with("Teriyaki")

    @patch("app.web_views.search_meals", return_value=[])
    def test_server_side_search_shows_empty_state(self, search_meals_mock):
        self.client.force_login(self.user)

        response = self.client.get(self.url, {"q": "unknown"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ничего не найдено")

    @patch(
        "app.web_views.search_meals",
        side_effect=RecipeParseError("Could not contact TheMealDB"),
    )
    def test_server_side_search_shows_provider_error(self, search_meals_mock):
        self.client.force_login(self.user)

        response = self.client.get(self.url, {"q": "Arrabiata"})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Не удалось выполнить поиск в TheMealDB")

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_post_imports_draft_and_opens_edit_form(self, import_meal_mock):
        import_meal_mock.return_value = RecipeForShopping(
            title="Teriyaki Chicken Casserole",
            ingredients=(
                ProcessingIngredient("water", Fraction(200), "г"),
                ProcessingIngredient("soy sauce", Fraction(2), "ст. л."),
            ),
            servings=None,
            source_url="https://www.themealdb.com/api/json/v1/1/lookup.php?i=52772",
        )
        self.client.force_login(self.user)

        response = self.client.post(self.url, {"meal_id": "52772"})

        recipe = Recipe.objects.get()
        edit_url = reverse("recipe-edit", args=[recipe.id])
        self.assertRedirects(response, f"{edit_url}?imported=1")
        self.assertEqual(recipe.owner, self.user)
        self.assertFalse(recipe.is_published)
        self.assertEqual(recipe.title, "Курица терияки с рисом и овощами")
        self.assertEqual(recipe.recipe_ingredients.count(), 2)
        import_meal_mock.assert_called_once_with("52772")

        response = self.client.get(f"{edit_url}?imported=1")
        self.assertContains(response, "Рецепт импортирован как черновик")
        self.assertContains(response, 'value="Курица терияки с рисом и овощами"')
        self.assertContains(response, 'value="вода"')
        self.assertContains(response, 'value="200"')

    @patch(
        "app.infrastructure.mealdb_importer.import_meal",
        side_effect=RecipeParseError("Recipe not found"),
    )
    def test_post_shows_missing_recipe_error(self, import_meal_mock):
        self.client.force_login(self.user)

        response = self.client.post(
            self.url,
            {"meal_id": "99999"},
            follow=True,
        )

        self.assertRedirects(response, self.url)
        self.assertContains(response, "Рецепт не найден в TheMealDB.")
        self.assertFalse(Recipe.objects.exists())

    @patch(
        "app.infrastructure.mealdb_importer.import_meal",
        side_effect=RecipeParseError("Could not contact TheMealDB"),
    )
    def test_post_shows_provider_error(self, import_meal_mock):
        self.client.force_login(self.user)

        response = self.client.post(
            self.url,
            {"meal_id": "52772"},
            follow=True,
        )

        self.assertRedirects(response, self.url)
        self.assertContains(response, "Не удалось импортировать рецепт из TheMealDB")
        self.assertFalse(Recipe.objects.exists())

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_post_shows_untranslated_recipe_error(self, import_meal_mock):
        import_meal_mock.return_value = RecipeForShopping(
            title="Unknown English Recipe",
            ingredients=(ProcessingIngredient("water", Fraction(200), "г"),),
            servings=None,
            source_url="https://www.themealdb.com/api/json/v1/1/lookup.php?i=123",
        )
        self.client.force_login(self.user)

        response = self.client.post(
            self.url,
            {"meal_id": "123"},
            follow=True,
        )

        self.assertRedirects(response, self.url)
        self.assertContains(response, "русского перевода")
        self.assertFalse(Recipe.objects.exists())

    def test_post_rejects_invalid_meal_id(self):
        self.client.force_login(self.user)

        response = self.client.post(
            self.url,
            {"meal_id": "https://example.org"},
            follow=True,
        )

        self.assertRedirects(response, self.url)
        self.assertContains(response, "Некорректный идентификатор рецепта")
