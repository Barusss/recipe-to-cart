from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Ingredient, Recipe, RecipeIngredient
from app.selection import SESSION_KEY


class SelectionViewTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(
            username="owner",
            password="Strong-Pass-938!",
        )
        self.other = user_model.objects.create_user(
            username="other",
            password="Strong-Pass-938!",
        )
        flour = Ingredient.objects.create(name="мука")
        self.first = Recipe.objects.create(
            owner=self.owner,
            title="Блины",
            instructions="Смешать и обжарить.",
            servings=4,
            is_published=True,
        )
        RecipeIngredient.objects.create(
            recipe=self.first,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("200.000"),
            unit="г",
        )
        self.second = Recipe.objects.create(
            owner=self.owner,
            title="Суп",
            instructions="Сварить.",
            servings=2,
            is_published=True,
        )
        self.other_draft = Recipe.objects.create(
            owner=self.other,
            title="Чужой черновик",
            instructions="",
            servings=2,
            is_published=False,
        )

    def add_recipe(self, recipe, next_url=""):
        data = {}
        if next_url:
            data["next"] = next_url
        return self.client.post(
            reverse("selection-add", args=[recipe.pk]),
            data,
        )

    def test_routes(self):
        self.assertEqual(reverse("selection"), "/selection/")
        self.assertEqual(
            reverse("selection-add", args=[5]),
            "/selection/add/5/",
        )
        self.assertEqual(
            reverse("selection-remove", args=[5]),
            "/selection/remove/5/",
        )
        self.assertEqual(
            reverse("selection-update", args=[5]),
            "/selection/update/5/",
        )

    def test_anonymous_can_add_recipe_and_catalog_shows_selected_state(self):
        response = self.add_recipe(
            self.first,
            next_url=reverse("recipe-catalog"),
        )

        self.assertRedirects(response, reverse("recipe-catalog"))
        self.assertEqual(
            self.client.session[SESSION_KEY],
            [{"recipe_id": self.first.pk, "servings": 4}],
        )

        response = self.client.get(reverse("recipe-catalog"))
        self.assertContains(response, "В выборе ✓")
        self.assertContains(response, "Выбор блюд")
        self.assertContains(response, ">1</span>", html=False)

    def test_add_shows_success_message(self):
        response = self.client.post(
            reverse("selection-add", args=[self.first.pk]),
            follow=True,
        )

        self.assertRedirects(response, reverse("recipe-catalog"))
        self.assertContains(response, "добавлено в выбор")

    def test_cannot_add_another_users_draft(self):
        response = self.add_recipe(self.other_draft)

        self.assertEqual(response.status_code, 404)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_duplicate_add_does_not_create_second_item(self):
        self.add_recipe(self.first)

        response = self.client.post(
            reverse("selection-add", args=[self.first.pk]),
            follow=True,
        )

        self.assertContains(response, "уже есть в выборе")
        self.assertEqual(len(self.client.session[SESSION_KEY]), 1)

    def test_selection_page_lists_chosen_dishes_and_removes_them(self):
        self.add_recipe(self.first)
        self.add_recipe(self.second)

        response = self.client.get(reverse("selection"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "selection/index.html")
        self.assertContains(response, "Блины")
        self.assertContains(response, "Суп")
        self.assertContains(response, "Выбрано блюд: <strong>2</strong>", html=False)

        response = self.client.post(
            reverse("selection-remove", args=[self.first.pk]),
            follow=True,
        )

        self.assertRedirects(response, reverse("selection"))
        self.assertContains(response, "Блюдо удалено из выбора.")
        self.assertNotContains(response, "Блины")
        self.assertContains(response, "Суп")
        self.assertEqual(
            self.client.session[SESSION_KEY],
            [{"recipe_id": self.second.pk, "servings": 2}],
        )

    def test_update_servings_and_validate_input(self):
        self.add_recipe(self.first)

        response = self.client.post(
            reverse("selection-update", args=[self.first.pk]),
            {"servings": "8"},
            follow=True,
        )

        self.assertContains(response, "Количество порций обновлено.")
        self.assertEqual(
            self.client.session[SESSION_KEY][0]["servings"],
            8,
        )

        response = self.client.post(
            reverse("selection-update", args=[self.first.pk]),
            {"servings": "0"},
            follow=True,
        )
        self.assertContains(response, "от 1 до 32767")
        self.assertEqual(
            self.client.session[SESSION_KEY][0]["servings"],
            8,
        )

        response = self.client.post(
            reverse("selection-update", args=[self.first.pk]),
            {"servings": "abc"},
            follow=True,
        )
        self.assertContains(response, "целым числом")
        self.assertEqual(
            self.client.session[SESSION_KEY][0]["servings"],
            8,
        )

        response = self.client.post(
            reverse("selection-update", args=[self.first.pk]),
            {"servings": ""},
            follow=True,
        )
        self.assertContains(response, "Количество порций обновлено.")
        self.assertIsNone(self.client.session[SESSION_KEY][0]["servings"])

    def test_recipe_without_original_servings_cannot_be_scaled_until_edited(self):
        unknown = Recipe.objects.create(
            owner=self.owner,
            title="Импортированный рецепт",
            instructions="",
            servings=None,
            is_published=True,
        )
        self.add_recipe(unknown)

        response = self.client.post(
            reverse("selection-update", args=[unknown.pk]),
            {"servings": "3"},
            follow=True,
        )

        self.assertContains(response, "не указано исходное количество порций")
        self.assertIsNone(self.client.session[SESSION_KEY][0]["servings"])

    def test_selection_page_drops_deleted_recipes(self):
        self.add_recipe(self.first)
        self.add_recipe(self.second)
        self.first.delete()

        response = self.client.get(reverse("selection"))

        self.assertEqual(
            [item["recipe"].title for item in response.context["selected_items"]],
            ["Суп"],
        )
        self.assertContains(response, "Суп")
        self.assertEqual(
            self.client.session[SESSION_KEY],
            [{"recipe_id": self.second.pk, "servings": 2}],
        )

    def test_anonymous_selection_page_shows_login_prompt(self):
        self.add_recipe(self.first)

        response = self.client.get(reverse("selection"))

        self.assertContains(response, "Войти и продолжить")
        self.assertNotContains(response, "Сформировать список покупок")

    def test_authenticated_selection_page_shows_create_button(self):
        self.client.force_login(self.owner)
        self.add_recipe(self.first)

        response = self.client.get(reverse("selection"))

        self.assertContains(response, "Сформировать список покупок")
        self.assertContains(response, 'action="/shopping-lists/create/"')
        self.assertContains(response, 'value="4"')

    def test_selection_page_empty_state(self):
        response = self.client.get(reverse("selection"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Выбор пока пуст")
        self.assertContains(response, reverse("recipe-catalog"))

    def test_detail_page_has_selection_controls(self):
        url = reverse("recipe-page", args=[self.first.pk])

        response = self.client.get(url)
        self.assertContains(response, "Добавить в выбор")
        self.assertContains(response, reverse("selection-add", args=[self.first.pk]))

        self.add_recipe(self.first)

        response = self.client.get(url)
        self.assertContains(response, "В выборе")
        self.assertNotContains(response, "Добавить в выбор")
