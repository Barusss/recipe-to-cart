from fractions import Fraction
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from app.domain.ingredients import Ingredient as ProcessingIngredient
from app.services.recipe_parser import RecipeParseError
from app.domain.shopping import RecipeForShopping as ProcessingRecipe

from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
)


class APIURLContractTests(SimpleTestCase):
    def test_public_route_names_and_paths(self):
        routes = {
            "api-csrf": ("/api/v1/auth/csrf/", None),
            "api-register": ("/api/v1/auth/register/", None),
            "api-login": ("/api/v1/auth/login/", None),
            "api-logout": ("/api/v1/auth/logout/", None),
            "api-me": ("/api/v1/auth/me/", None),
            "recipe-list": ("/api/v1/recipes/", None),
            "recipe-import": ("/api/v1/recipes/import/", None),
            "recipe-detail": ("/api/v1/recipes/42/", [42]),
            "shopping-list-list": ("/api/v1/shopping-lists/", None),
            "shopping-list-detail": ("/api/v1/shopping-lists/42/", [42]),
            "shopping-list-item": (
                "/api/v1/shopping-lists/42/items/7/",
                [42, 7],
            ),
        }

        for route_name, (expected_path, args) in routes.items():
            with self.subTest(route=route_name):
                self.assertEqual(reverse(route_name, args=args), expected_path)


class AuthAPITests(APITestCase):
    def test_register_sets_session_and_csrf_cookie(self):
        response = self.client.get("/api/v1/auth/csrf/")
        self.assertEqual(response.status_code, 200)
        csrf_token = response.data["csrfToken"]

        response = self.client.post(
            "/api/v1/auth/register/",
            {
                "username": "new-cook",
                "password": "Long-Random-Password-938!",
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.data), {"id", "username"})
        self.assertEqual(response.data["username"], "new-cook")
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"id", "username"})
        self.assertEqual(response.data["username"], "new-cook")

    def test_auth_writes_enforce_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        register_data = {
            "username": "csrf-cook",
            "password": "Long-Random-Password-938!",
        }

        response = client.post(
            "/api/v1/auth/register/",
            register_data,
            format="json",
        )
        self.assertEqual(response.status_code, 403)

        csrf = client.get("/api/v1/auth/csrf/").data["csrfToken"]
        response = client.post(
            "/api/v1/auth/register/",
            register_data,
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 201)

        csrf = client.get("/api/v1/auth/csrf/").data["csrfToken"]
        response = client.post(
            "/api/v1/auth/logout/",
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 204)

        csrf = client.get("/api/v1/auth/csrf/").data["csrfToken"]
        response = client.post(
            "/api/v1/auth/login/",
            register_data,
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["username"], "csrf-cook")


class RecipeAPITests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="owner")
        self.other_user = user_model.objects.create_user(username="other")
        self.recipe = Recipe.objects.create(
            owner=self.owner,
            title="Пирог",
            instructions="Испечь.",
            servings=4,
            is_published=True,
        )

    def test_anonymous_catalog_only_returns_published_recipes(self):
        Recipe.objects.create(
            owner=self.owner,
            title="Черновик",
            instructions="",
            servings=2,
        )

        response = self.client.get("/api/v1/recipes/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["title"] for item in response.data], ["Пирог"])

    def test_create_recipe_with_nested_ingredients(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            "/api/v1/recipes/",
            {
                "title": "Блины",
                "instructions": "Смешать и пожарить.",
                "servings": 4,
                "ingredients": [
                    {
                        "name": "мука",
                        "quantity": "200",
                        "unit": "г",
                    },
                    {
                        "name": "соль",
                        "quantity": None,
                        "note": "по вкусу",
                    },
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            set(response.data),
            {
                "id",
                "owner",
                "title",
                "description",
                "instructions",
                "servings",
                "source_url",
                "is_published",
                "ingredients",
                "created_at",
                "updated_at",
            },
        )
        self.assertEqual(response.data["owner"], "owner")
        self.assertEqual(len(response.data["ingredients"]), 2)
        self.assertEqual(
            set(response.data["ingredients"][0]),
            {"id", "name", "ingredient_name", "quantity", "unit", "note"},
        )
        self.assertEqual(response.data["ingredients"][0]["quantity"], "200.000")
        self.assertEqual(
            RecipeIngredient.objects.filter(recipe_id=response.data["id"]).count(),
            2,
        )
        self.assertEqual(Ingredient.objects.count(), 2)

    def test_only_owner_can_modify_recipe(self):
        self.client.force_authenticate(self.other_user)

        response = self.client.patch(
            f"/api/v1/recipes/{self.recipe.pk}/",
            {"title": "Изменено"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Пирог")

    def test_owner_can_patch_and_delete_recipe_through_use_cases(self):
        flour = Ingredient.objects.create(name="мука")
        line = RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=flour,
            source_name="мука",
            quantity=200,
            unit="г",
        )
        self.client.force_authenticate(self.owner)

        response = self.client.patch(
            f"/api/v1/recipes/{self.recipe.pk}/",
            {"title": "Пирог с мукой"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["title"], "Пирог с мукой")
        self.assertEqual(response.data["ingredients"][0]["id"], line.pk)

        response = self.client.delete(f"/api/v1/recipes/{self.recipe.pk}/")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_private_recipe_is_hidden_from_other_users(self):
        draft = Recipe.objects.create(
            owner=self.owner,
            title="Черновик",
            instructions="",
            servings=2,
        )
        self.client.force_authenticate(self.other_user)

        response = self.client.get(f"/api/v1/recipes/{draft.pk}/")

        self.assertEqual(response.status_code, 404)

    def test_search_contract_uses_title_and_description(self):
        matching = Recipe.objects.create(
            owner=self.owner,
            title="Тарт",
            description="С ежевикой",
            instructions="",
            servings=4,
            is_published=True,
        )

        response = self.client.get("/api/v1/recipes/?q=ежевикой")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [matching.pk])

    def test_put_is_not_supported_for_recipe_updates(self):
        self.client.force_authenticate(self.owner)

        response = self.client.put(
            f"/api/v1/recipes/{self.recipe.pk}/",
            {"title": "Изменено"},
            format="json",
        )

        self.assertEqual(response.status_code, 405)

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_import_recipe_creates_private_draft(self, import_meal_mock):
        self.client.force_authenticate(self.owner)
        import_meal_mock.return_value = ProcessingRecipe(
            title="Teriyaki Chicken Casserole",
            ingredients=(ProcessingIngredient("water", Fraction(200), "г"),),
            servings=None,
            source_url="https://www.themealdb.com/api/json/v1/1/lookup.php?i=123",
        )

        response = self.client.post(
            "/api/v1/recipes/import/",
            {"meal_id": "123"},
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data["servings"])
        self.assertEqual(response.data["title"], "Курица терияки с рисом и овощами")
        self.assertEqual(response.data["ingredients"][0]["name"], "вода")
        self.assertFalse(response.data["is_published"])
        self.assertEqual(response.data["ingredients"][0]["quantity"], "200.000")
        self.assertEqual(Recipe.objects.get(pk=response.data["id"]).owner, self.owner)
        import_meal_mock.assert_called_once_with("123")

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_import_rejects_arbitrary_url(self, import_meal_mock):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            "/api/v1/recipes/import/",
            {"meal_id": "https://example.org"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        import_meal_mock.assert_not_called()

    @patch(
        "app.infrastructure.mealdb_importer.import_meal",
        side_effect=RecipeParseError("Could not contact TheMealDB"),
    )
    def test_import_maps_provider_failure_to_502(self, import_meal_mock):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            "/api/v1/recipes/import/",
            {"meal_id": "123"},
            format="json",
        )

        self.assertEqual(response.status_code, 502)
        import_meal_mock.assert_called_once_with("123")


class ShoppingListAPITests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="shopper")
        self.client.force_authenticate(self.user)
        flour = Ingredient.objects.create(name="мука")
        first = Recipe.objects.create(
            owner=self.user,
            title="Рецепт 1",
            instructions="",
            servings=2,
            is_published=True,
        )
        second = Recipe.objects.create(
            owner=self.user,
            title="Рецепт 2",
            instructions="",
            servings=4,
            is_published=True,
        )
        RecipeIngredient.objects.create(
            recipe=first,
            ingredient=flour,
            source_name="мука",
            quantity=200,
            unit="г",
        )
        RecipeIngredient.objects.create(
            recipe=second,
            ingredient=flour,
            source_name="мука",
            quantity=300,
            unit="г",
        )
        self.recipes = (first, second)

    def test_generate_and_check_aggregated_list_items(self):
        response = self.client.post(
            "/api/v1/shopping-lists/",
            {
                "name": "На выходные",
                "recipes": [
                    {"recipe_id": self.recipes[0].pk, "servings": 4},
                    {"recipe_id": self.recipes[1].pk, "servings": 2},
                ],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(
            set(response.data),
            {"id", "name", "created_at", "items"},
        )
        self.assertEqual(len(response.data["items"]), 1)
        shopping_list_id = response.data["id"]
        item = response.data["items"][0]
        self.assertEqual(
            set(item),
            {
                "id",
                "name",
                "ingredient_name",
                "quantity",
                "unit",
                "note",
                "is_checked",
            },
        )
        self.assertEqual(item["name"], "мука")
        self.assertEqual(item["ingredient_name"], "мука")
        self.assertEqual(item["quantity"], "550.000")
        self.assertFalse(item["is_checked"])

        response = self.client.patch(
            f"/api/v1/shopping-lists/{response.data['id']}/items/{item['id']}/",
            {"is_checked": True},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["is_checked"])
        self.assertTrue(
            ShoppingListItem.objects.get(pk=item["id"]).is_checked
        )

        response = self.client.get(
            f"/api/v1/shopping-lists/{shopping_list_id}/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["items"][0]["is_checked"])

        response = self.client.delete(
            f"/api/v1/shopping-lists/{shopping_list_id}/"
        )
        self.assertEqual(response.status_code, 204)

    def test_user_cannot_generate_list_from_another_users_private_recipe(self):
        private_recipe = Recipe.objects.create(
            owner=get_user_model().objects.create_user(username="private"),
            title="Личный",
            instructions="",
            servings=2,
        )

        response = self.client.post(
            "/api/v1/shopping-lists/",
            {
                "name": "Список",
                "recipes": [{"recipe_id": private_recipe.pk}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            str(response.data["recipes"][0]["recipe_id"][0]),
            f'Invalid pk "{private_recipe.pk}" - object does not exist.',
        )

    def test_non_numeric_recipe_id_keeps_primary_key_validation_error(self):
        response = self.client.post(
            "/api/v1/shopping-lists/",
            {
                "name": "Список",
                "recipes": [{"recipe_id": "not-an-id"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            str(response.data["recipes"][0]["recipe_id"][0]),
            'Invalid pk "not-an-id" - object does not exist.',
        )

    def test_shopping_lists_are_private_to_their_owner(self):
        other_user = get_user_model().objects.create_user(username="other-shopper")
        private_list = ShoppingList.objects.create(
            owner=other_user,
            name="Чужой список",
        )

        response = self.client.get("/api/v1/shopping-lists/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [])

        response = self.client.get(
            f"/api/v1/shopping-lists/{private_list.pk}/"
        )
        self.assertEqual(response.status_code, 404)


class RussianSourceImportTests(APITestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="russian-import")
        self.client.force_authenticate(self.owner)

    @patch("app.infrastructure.wikibooks_importer.import_wikibooks")
    def test_import_and_shopping_list(self, importer):
        importer.return_value = ProcessingRecipe(
            "Сырники", (ProcessingIngredient("творог", Fraction(500), "г"),),
            4, "https://ru.wikibooks.org/w/index.php?oldid=123",
        )
        response = self.client.post("/api/v1/recipes/import/", {
            "source": "wikibooks", "title": "Сырники", "variant": "Сырники 1",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(response.data["is_published"])
        self.assertIn("CC BY-SA", response.data["description"])
        importer.assert_called_once_with("Сырники", "Сырники 1")
        shopping = self.client.post("/api/v1/shopping-lists/", {
            "name": "Покупки", "recipes": [{"recipe_id": response.data["id"], "servings": 8}],
        }, format="json")
        self.assertEqual(shopping.status_code, 201, shopping.data)
        self.assertEqual(shopping.data["items"][0]["quantity"], "1000.000")

    @patch("app.infrastructure.wikibooks_importer.import_wikibooks")
    def test_reject_url(self, importer):
        response = self.client.post("/api/v1/recipes/import/", {
            "source": "wikibooks", "title": "https://example.com/",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        importer.assert_not_called()

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_untranslated_recipe_is_not_saved(self, importer):
        importer.return_value = ProcessingRecipe(
            "Unknown recipe", (ProcessingIngredient("water", Fraction(1), "г"),), None,
        )
        response = self.client.post("/api/v1/recipes/import/", {"meal_id": "123"}, format="json")
        self.assertEqual(response.status_code, 502)
        self.assertFalse(Recipe.objects.filter(owner=self.owner).exists())
