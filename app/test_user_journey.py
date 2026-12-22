from decimal import Decimal
from fractions import Fraction
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.domain.ingredients import Ingredient as ProcessingIngredient
from app.domain.shopping import RecipeForShopping
from app.models import (
    Recipe,
    ShoppingList,
    ShoppingListItem,
)
from app.selection import SESSION_KEY


def formset_data(ingredients, *, initial_forms=0):
    data = {
        "ingredients-TOTAL_FORMS": str(len(ingredients)),
        "ingredients-INITIAL_FORMS": str(initial_forms),
        "ingredients-MIN_NUM_FORMS": "0",
        "ingredients-MAX_NUM_FORMS": "1000",
    }
    for index, ingredient in enumerate(ingredients):
        for field, value in ingredient.items():
            data[f"ingredients-{index}-{field}"] = value
    return data


class FullUserJourneyTests(TestCase):
    username = "home-cook"
    password = "Strong-Pass-938!"

    @patch("app.infrastructure.mealdb_importer.import_meal")
    def test_full_cycle_through_web_interface(self, import_meal_mock):
        import_meal_mock.return_value = RecipeForShopping(
            title="Teriyaki Chicken Casserole",
            ingredients=(
                ProcessingIngredient("water", Fraction(200), "г"),
                ProcessingIngredient("soy sauce", Fraction(2), "ст. л."),
            ),
            servings=None,
            source_url="https://www.themealdb.com/api/json/v1/1/lookup.php?i=52772",
        )

        # 1. Регистрация и автоматический вход.
        response = self.client.post(
            reverse("register"),
            {
                "username": self.username,
                "password1": self.password,
                "password2": self.password,
            },
            follow=True,
        )
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, f"Вы вошли как <strong>{self.username}</strong>")

        # 2. Создание собственного рецепта.
        create_data = {
            "title": "Домашние блины",
            "description": "Тонкие блины для завтрака.",
            "instructions": "Смешать ингредиенты и обжарить.",
            "servings": "2",
            "source_url": "",
            "is_published": "on",
        }
        create_data.update(
            formset_data(
                [
                    {
                        "name": "мука",
                        "quantity": "200",
                        "unit": "г",
                        "note": "",
                    },
                    {
                        "name": "молоко",
                        "quantity": "300",
                        "unit": "мл",
                        "note": "",
                    },
                ]
            )
        )
        response = self.client.post(
            reverse("recipe-create"),
            create_data,
            follow=True,
        )
        own_recipe = Recipe.objects.get(title="Домашние блины")
        self.assertRedirects(
            response,
            reverse("recipe-page", args=[own_recipe.id]),
        )
        self.assertContains(response, "Рецепт создан.")

        # 3. Поиск и импорт рецепта из TheMealDB.
        search_response = self.client.get(
            reverse("recipe-import-page"),
        )
        self.assertEqual(search_response.status_code, 200)
        self.assertContains(search_response, reverse("recipe-source-search"))

        response = self.client.post(
            reverse("recipe-import-page"),
            {"meal_id": "52772"},
        )
        imported_recipe = Recipe.objects.get(
            title="Курица терияки с рисом и овощами"
        )
        edit_url = reverse("recipe-edit", args=[imported_recipe.id])
        self.assertRedirects(response, f"{edit_url}?imported=1")
        self.assertFalse(imported_recipe.is_published)
        import_meal_mock.assert_called_once_with("52772")

        # 4. Проверка и редактирование импортированного черновика перед публикацией.
        response = self.client.get(f"{edit_url}?imported=1")
        self.assertContains(response, "Рецепт импортирован как черновик")
        edit_data = {
            "title": "Курица терияки с рисом и овощами",
            "description": "Импортировано из TheMealDB и проверено.",
            "instructions": "Приготовить курицу с соусом терияки.",
            "servings": "2",
            "source_url": (
                "https://www.themealdb.com/api/json/v1/1/lookup.php?i=52772"
            ),
            "is_published": "on",
        }
        edit_data.update(
            formset_data(
                [
                    {
                        "name": "вода",
                        "quantity": "200",
                        "unit": "г",
                        "note": "",
                    },
                    {
                        "name": "соевый соус",
                        "quantity": "2",
                        "unit": "ст. л.",
                        "note": "",
                    },
                    {
                        "name": "мука",
                        "quantity": "100",
                        "unit": "г",
                        "note": "",
                    },
                ],
                initial_forms=2,
            )
        )
        response = self.client.post(edit_url, edit_data, follow=True)
        imported_recipe.refresh_from_db()
        self.assertRedirects(
            response,
            reverse("recipe-page", args=[imported_recipe.id]),
        )
        self.assertContains(response, "Изменения сохранены.")
        self.assertEqual(imported_recipe.servings, 2)
        self.assertTrue(imported_recipe.is_published)
        self.assertEqual(imported_recipe.recipe_ingredients.count(), 3)
        self.assertEqual(imported_recipe.owner, get_user_model().objects.get(
            username=self.username
        ))

        # 5. Каталог и поиск показывают оба рецепта.
        response = self.client.get(reverse("recipe-catalog"), {"q": "блины"})
        self.assertContains(response, "Домашние блины")
        response = self.client.get(reverse("recipe-catalog"), {"q": "терияки"})
        self.assertContains(response, "Курица терияки с рисом и овощами")

        # 6. Выбор двух блюд и изменение порций.
        self.client.post(reverse("selection-add", args=[own_recipe.id]))
        self.client.post(reverse("selection-add", args=[imported_recipe.id]))
        self.client.post(
            reverse("selection-update", args=[own_recipe.id]),
            {"servings": "4"},
        )
        self.client.post(
            reverse("selection-update", args=[imported_recipe.id]),
            {"servings": "4"},
        )
        response = self.client.get(reverse("selection"))
        self.assertContains(response, "Домашние блины")
        self.assertContains(response, "Курица терияки с рисом и овощами")
        self.assertContains(response, "Выбрано блюд: <strong>2</strong>", html=False)

        # 7. Формирование списка покупок.
        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": "Покупки на неделю"},
            follow=True,
        )
        shopping_list = ShoppingList.objects.get(name="Покупки на неделю")
        detail_url = reverse("shopping-list-page", args=[shopping_list.id])
        self.assertRedirects(response, detail_url)
        self.assertContains(response, "Список покупок «Покупки на неделю» сформирован.")
        self.assertEqual(self.client.session[SESSION_KEY], [])
        items = {
            item.name: item
            for item in shopping_list.items.all()
        }
        # 200 г * 4/2 + 100 г * 4/2 = 600 г муки.
        self.assertEqual(items["мука"].quantity, Decimal("600.000"))
        self.assertEqual(items["мука"].unit, "г")
        self.assertEqual(items["молоко"].quantity, Decimal("600.000"))
        self.assertEqual(items["вода"].quantity, Decimal("400.000"))
        self.assertEqual(items["соевый соус"].quantity, Decimal("4.000"))
        self.assertContains(response, "600")

        # 8. Отметка купленного продукта (серверный fallback, JS использует API).
        flour_item = items["мука"]
        response = self.client.post(
            reverse(
                "shopping-list-item-toggle-page",
                args=[shopping_list.id, flour_item.id],
            ),
            {"is_checked": "on"},
            follow=True,
        )
        self.assertContains(response, "Отметка о покупке обновлена.")
        self.assertTrue(
            ShoppingListItem.objects.get(pk=flour_item.id).is_checked
        )

        # 9. Просмотр сохранённых списков.
        response = self.client.get(reverse("shopping-lists-page"))
        self.assertContains(response, "Покупки на неделю")
        self.assertContains(response, "Куплено: <strong>1</strong>", html=False)

        # 10. Удаление списка покупок и собственного рецепта.
        response = self.client.post(
            reverse("shopping-list-delete-page", args=[shopping_list.id]),
            follow=True,
        )
        self.assertRedirects(response, reverse("shopping-lists-page"))
        self.assertContains(response, "Список покупок удалён.")
        self.assertFalse(
            ShoppingList.objects.filter(pk=shopping_list.id).exists()
        )

        response = self.client.post(
            reverse("recipe-delete", args=[own_recipe.id]),
            follow=True,
        )
        self.assertRedirects(response, reverse("recipe-catalog"))
        self.assertContains(response, "Рецепт «Домашние блины» удалён.")
        self.assertFalse(Recipe.objects.filter(pk=own_recipe.id).exists())

        # 11. Выход и повторный вход.
        response = self.client.post(reverse("logout"), follow=True)
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, "Вы вышли из аккаунта.")

        response = self.client.post(
            reverse("login"),
            {"username": self.username, "password": self.password},
            follow=True,
        )
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, "Вы вошли в аккаунт.")
