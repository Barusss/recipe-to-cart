from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.infrastructure.composition import shopping_list_use_cases
from app.models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
)
from app.selection import SESSION_KEY


class ShoppingListPagesTests(TestCase):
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
        salt = Ingredient.objects.create(name="соль")
        self.first = Recipe.objects.create(
            owner=self.owner,
            title="Блины",
            instructions="",
            servings=2,
            is_published=True,
        )
        RecipeIngredient.objects.create(
            recipe=self.first,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("200.000"),
            unit="г",
        )
        RecipeIngredient.objects.create(
            recipe=self.first,
            ingredient=salt,
            source_name="соль",
            quantity=None,
            note="по вкусу",
        )
        self.second = Recipe.objects.create(
            owner=self.owner,
            title="Оладьи",
            instructions="",
            servings=4,
            is_published=True,
        )
        RecipeIngredient.objects.create(
            recipe=self.second,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("300.000"),
            unit="г",
        )

    def make_list(self, name="На выходные"):
        return shopping_list_use_cases().create_from_recipes(
            owner_id=self.owner.id,
            name=name,
            selections=[
                (self.first.id, 4),
                (self.second.id, 2),
            ],
        )

    def fill_selection(self):
        self.client.post(reverse("selection-add", args=[self.first.pk]))
        self.client.post(reverse("selection-add", args=[self.second.pk]))
        self.client.post(
            reverse("selection-update", args=[self.first.pk]),
            {"servings": "4"},
        )
        self.client.post(
            reverse("selection-update", args=[self.second.pk]),
            {"servings": "2"},
        )

    def test_routes(self):
        self.assertEqual(reverse("shopping-lists-page"), "/shopping-lists/")
        self.assertEqual(
            reverse("shopping-list-page", args=[5]),
            "/shopping-lists/5/",
        )
        self.assertEqual(
            reverse("shopping-list-create-page"),
            "/shopping-lists/create/",
        )
        self.assertEqual(
            reverse("shopping-list-delete-page", args=[5]),
            "/shopping-lists/5/delete/",
        )
        self.assertEqual(
            reverse("shopping-list-item-toggle-page", args=[5, 7]),
            "/shopping-lists/5/items/7/toggle/",
        )

    def test_create_list_from_selection_clears_selection(self):
        self.client.force_login(self.owner)
        self.fill_selection()

        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": "На выходные"},
            follow=True,
        )

        shopping_list = ShoppingList.objects.get(name="На выходные")
        detail_url = reverse("shopping-list-page", args=[shopping_list.id])
        self.assertRedirects(response, detail_url)
        self.assertContains(response, "Список покупок «На выходные» сформирован.")
        self.assertEqual(shopping_list.owner, self.owner)
        self.assertEqual(self.client.session[SESSION_KEY], [])
        items = list(shopping_list.items.order_by("pk"))
        self.assertEqual(len(items), 2)
        flour = next(item for item in items if item.name == "мука")
        salt = next(item for item in items if item.name == "соль")
        self.assertEqual(flour.quantity, Decimal("550.000"))
        self.assertEqual(flour.unit, "г")
        self.assertIsNone(salt.quantity)
        self.assertEqual(salt.note, "по вкусу")
        self.assertContains(response, "550")
        self.assertContains(response, "по вкусу")

    def test_create_requires_authentication(self):
        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": "Список"},
        )

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('shopping-list-create-page')}",
        )
        self.assertFalse(ShoppingList.objects.exists())

    def test_create_requires_selection_and_name(self):
        self.client.force_login(self.owner)

        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": "Список"},
            follow=True,
        )
        self.assertRedirects(response, reverse("selection"))
        self.assertContains(response, "Сначала выберите хотя бы одно блюдо")
        self.assertFalse(ShoppingList.objects.exists())

        self.client.post(reverse("selection-add", args=[self.first.pk]))
        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": ""},
            follow=True,
        )
        self.assertRedirects(response, reverse("selection"))
        self.assertContains(response, "Укажите название списка покупок")
        self.assertFalse(ShoppingList.objects.exists())
        self.assertEqual(len(self.client.session[SESSION_KEY]), 1)

    def test_create_rejects_missing_recipe_from_stale_selection(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session[SESSION_KEY] = [
            {"recipe_id": 999999, "servings": 2}
        ]
        session.save()

        response = self.client.post(
            reverse("shopping-list-create-page"),
            {"name": "Список"},
            follow=True,
        )

        self.assertRedirects(response, reverse("selection"))
        self.assertContains(response, "больше недоступен")
        self.assertFalse(ShoppingList.objects.exists())

    def test_lists_page_shows_empty_state_and_saved_lists(self):
        self.client.force_login(self.owner)

        response = self.client.get(reverse("shopping-lists-page"))
        self.assertContains(response, "Сохранённых списков пока нет")

        shopping_list = self.make_list("Мои покупки")
        response = self.client.get(reverse("shopping-lists-page"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "shopping_lists/index.html")
        self.assertContains(response, "Мои покупки")
        self.assertContains(
            response,
            reverse("shopping-list-page", args=[shopping_list.id]),
        )
        self.assertContains(response, "Продуктов: <strong>2</strong>", html=False)
        self.assertContains(response, "Куплено: <strong>0</strong>", html=False)

    def test_lists_page_is_private_to_owner(self):
        self.make_list("Чужой список")
        self.client.force_login(self.other)

        response = self.client.get(reverse("shopping-lists-page"))

        self.assertNotContains(response, "Чужой список")
        self.assertContains(response, "Сохранённых списков пока нет")

    def test_anonymous_redirected_from_lists_and_detail(self):
        shopping_list = self.make_list()
        lists_url = reverse("shopping-lists-page")
        detail_url = reverse("shopping-list-page", args=[shopping_list.id])

        self.assertRedirects(
            self.client.get(lists_url),
            f"{reverse('login')}?next={lists_url}",
        )
        self.assertRedirects(
            self.client.get(detail_url),
            f"{reverse('login')}?next={detail_url}",
        )

    def test_detail_shows_items_quantities_notes_and_api_url(self):
        shopping_list = self.make_list()
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("shopping-list-page", args=[shopping_list.id])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "shopping_lists/detail.html")
        self.assertContains(response, "мука")
        self.assertContains(response, "550")
        self.assertContains(response, "г")
        self.assertContains(response, "соль")
        self.assertContains(response, "по вкусу")
        item = shopping_list.items[0]
        self.assertContains(
            response,
            reverse(
                "shopping-list-item",
                kwargs={"list_pk": shopping_list.id, "item_pk": item.id},
            ),
        )
        self.assertContains(response, "static/js/shopping_list.js")
        self.assertContains(
            response,
            reverse(
                "shopping-list-item-toggle-page",
                args=[shopping_list.id, item.id],
            ),
        )

    def test_detail_is_hidden_from_other_users(self):
        shopping_list = self.make_list()
        self.client.force_login(self.other)

        response = self.client.get(
            reverse("shopping-list-page", args=[shopping_list.id])
        )

        self.assertEqual(response.status_code, 404)

    def test_toggle_item_with_post_fallback(self):
        shopping_list = self.make_list()
        item = shopping_list.items[0]
        self.client.force_login(self.owner)
        url = reverse(
            "shopping-list-item-toggle-page",
            args=[shopping_list.id, item.id],
        )

        response = self.client.post(url, {"is_checked": "on"}, follow=True)
        self.assertRedirects(
            response,
            reverse("shopping-list-page", args=[shopping_list.id]),
        )
        self.assertContains(response, "Отметка о покупке обновлена.")
        self.assertTrue(
            ShoppingListItem.objects.get(pk=item.id).is_checked
        )
        self.assertContains(response, 'id="shopping-checked-count">1</strong>')
        self.assertContains(response, 'aria-valuenow="50"')

        response = self.client.post(url, {}, follow=True)
        self.assertFalse(
            ShoppingListItem.objects.get(pk=item.id).is_checked
        )

    def test_toggle_item_is_scoped_to_owner(self):
        shopping_list = self.make_list()
        item = shopping_list.items[0]
        self.client.force_login(self.other)

        response = self.client.post(
            reverse(
                "shopping-list-item-toggle-page",
                args=[shopping_list.id, item.id],
            ),
            {"is_checked": "on"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            ShoppingListItem.objects.get(pk=item.id).is_checked
        )

    def test_delete_list_requires_confirmation_form_and_owner(self):
        shopping_list = self.make_list("Удаляемый список")
        self.client.force_login(self.owner)

        response = self.client.get(reverse("shopping-lists-page"))
        self.assertContains(response, "data-confirm=")
        self.assertContains(
            response,
            reverse("shopping-list-delete-page", args=[shopping_list.id]),
        )

        self.client.force_login(self.other)
        response = self.client.post(
            reverse("shopping-list-delete-page", args=[shopping_list.id])
        )
        self.assertEqual(response.status_code, 404)
        self.assertTrue(ShoppingList.objects.filter(pk=shopping_list.id).exists())

        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("shopping-list-delete-page", args=[shopping_list.id]),
            follow=True,
        )
        self.assertRedirects(response, reverse("shopping-lists-page"))
        self.assertContains(response, "Список покупок удалён.")
        self.assertFalse(ShoppingList.objects.filter(pk=shopping_list.id).exists())
