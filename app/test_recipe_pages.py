from decimal import Decimal
from fractions import Fraction

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from app.models import Ingredient, Recipe, RecipeIngredient
from app.presentation import format_quantity


class QuantityFormattingTests(SimpleTestCase):
    def test_formats_fraction_as_compact_decimal(self):
        self.assertEqual(format_quantity(Fraction(200)), "200")
        self.assertEqual(format_quantity(Fraction(1, 2)), "0.5")
        self.assertEqual(format_quantity(Fraction(1, 3)), "0.333")
        self.assertEqual(format_quantity(None), "")


class RecipeDetailViewTests(TestCase):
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
        self.recipe = Recipe.objects.create(
            owner=self.owner,
            title="Блины на молоке",
            description="Тонкие домашние блины.",
            instructions="Смешать ингредиенты.\nОбжарить с двух сторон.",
            servings=4,
            source_url="https://example.test/bliny",
            is_published=True,
        )
        flour = Ingredient.objects.create(name="мука")
        RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("200.000"),
            unit="г",
        )
        salt = Ingredient.objects.create(name="соль")
        RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=salt,
            source_name="соль",
            quantity=None,
            note="по вкусу",
        )
        self.draft = Recipe.objects.create(
            owner=self.owner,
            title="Секретный черновик",
            description="Ещё не опубликован.",
            instructions="",
            servings=2,
            is_published=False,
        )

    def test_route_path(self):
        self.assertEqual(
            reverse("recipe-page", args=[self.recipe.pk]),
            f"/recipes/{self.recipe.pk}/",
        )

    def test_anonymous_can_open_published_recipe(self):
        response = self.client.get(
            reverse("recipe-page", args=[self.recipe.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/detail.html")
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "Блины на молоке")
        self.assertContains(response, "Тонкие домашние блины.")
        self.assertContains(response, "owner")
        self.assertContains(response, "мука")
        self.assertContains(response, "200")
        self.assertContains(response, "г")
        self.assertContains(response, "соль")
        self.assertContains(response, "по вкусу")
        self.assertContains(response, "Смешать ингредиенты.")
        self.assertContains(response, "Обжарить с двух сторон.")
        self.assertContains(response, "https://example.test/bliny")
        self.assertNotContains(response, "Черновик")

    def test_draft_is_hidden_from_anonymous_and_other_users(self):
        url = reverse("recipe-page", args=[self.draft.pk])

        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_owner_can_view_own_draft_with_badge(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("recipe-page", args=[self.draft.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Секретный черновик")
        self.assertContains(response, "Черновик")
        self.assertContains(response, "Ингредиенты не указаны.")
        self.assertContains(response, "Инструкция пока не добавлена.")

    def test_missing_recipe_returns_404(self):
        response = self.client.get(reverse("recipe-page", args=[999999]))

        self.assertEqual(response.status_code, 404)

    def test_catalog_cards_link_to_recipe_page(self):
        response = self.client.get(reverse("recipe-catalog"))

        self.assertContains(
            response,
            reverse("recipe-page", args=[self.recipe.pk]),
        )
        self.assertContains(response, "Открыть рецепт")

    def test_detail_shows_edit_link_only_to_owner(self):
        url = reverse("recipe-page", args=[self.recipe.pk])
        edit_url = reverse("recipe-edit", args=[self.recipe.pk])

        self.assertNotContains(self.client.get(url), edit_url)

        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(url), edit_url)

        self.client.force_login(self.owner)
        self.assertContains(self.client.get(url), edit_url)


def recipe_formset_data(ingredients, *, initial_forms=0):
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


class RecipeCreateViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )

    def test_routes(self):
        self.assertEqual(reverse("recipe-create"), "/recipes/new/")
        self.assertEqual(reverse("recipe-edit", args=[5]), "/recipes/5/edit/")

    def test_anonymous_user_is_redirected_to_login(self):
        create_url = reverse("recipe-create")
        edit_url = reverse("recipe-edit", args=[5])

        self.assertRedirects(
            self.client.get(create_url),
            f"{reverse('login')}?next={create_url}",
        )
        self.assertRedirects(
            self.client.post(create_url, {}),
            f"{reverse('login')}?next={create_url}",
        )
        self.assertRedirects(
            self.client.get(edit_url),
            f"{reverse('login')}?next={edit_url}",
        )

    def test_authenticated_user_gets_create_form(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("recipe-create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/form.html")
        self.assertContains(response, 'name="title"')
        self.assertContains(response, 'name="ingredients-TOTAL_FORMS"')
        self.assertContains(response, "Добавить ингредиент")
        self.assertContains(response, "Создать рецепт")
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_create_recipe_with_ingredients(self):
        self.client.force_login(self.user)
        data = {
            "title": "Блины",
            "description": "Тонкие домашние блины.",
            "instructions": "Смешать и обжарить.",
            "servings": "4",
            "source_url": "",
            "is_published": "on",
        }
        data.update(
            recipe_formset_data(
                [
                    {
                        "name": "мука",
                        "quantity": "200",
                        "unit": "г",
                        "note": "",
                    },
                    {
                        "name": "соль",
                        "quantity": "",
                        "unit": "",
                        "note": "по вкусу",
                    },
                    {
                        "name": "",
                        "quantity": "",
                        "unit": "",
                        "note": "",
                    },
                ]
            )
        )

        response = self.client.post(
            reverse("recipe-create"),
            data,
            follow=True,
        )

        recipe = Recipe.objects.get(title="Блины")
        self.assertRedirects(
            response,
            reverse("recipe-page", args=[recipe.pk]),
        )
        self.assertContains(response, "Рецепт создан.")
        self.assertEqual(recipe.owner, self.user)
        self.assertEqual(recipe.description, "Тонкие домашние блины.")
        self.assertEqual(recipe.instructions, "Смешать и обжарить.")
        self.assertEqual(recipe.servings, 4)
        self.assertTrue(recipe.is_published)
        rows = list(recipe.recipe_ingredients.order_by("pk"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].source_name, "мука")
        self.assertEqual(rows[0].quantity, Decimal("200.000"))
        self.assertEqual(rows[0].unit, "г")
        self.assertIsNotNone(rows[0].ingredient)
        self.assertEqual(rows[1].source_name, "соль")
        self.assertIsNone(rows[1].quantity)
        self.assertEqual(rows[1].note, "по вкусу")
        self.assertEqual(
            Ingredient.objects.filter(name__in=["мука", "соль"]).count(),
            2,
        )

    def test_create_rejects_missing_title(self):
        self.client.force_login(self.user)
        data = {"title": "", "servings": "2"}
        data.update(recipe_formset_data([]))

        response = self.client.post(reverse("recipe-create"), data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("title", response.context["form"].errors)
        self.assertFalse(Recipe.objects.exists())

    def test_create_rejects_ingredient_row_without_name(self):
        self.client.force_login(self.user)
        data = {"title": "Блины", "servings": "2"}
        data.update(
            recipe_formset_data(
                [
                    {
                        "name": "",
                        "quantity": "1",
                        "unit": "шт",
                        "note": "",
                    }
                ]
            )
        )

        response = self.client.post(reverse("recipe-create"), data)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Укажите название продукта.")
        self.assertFalse(Recipe.objects.exists())

    def test_create_rejects_non_positive_quantity(self):
        self.client.force_login(self.user)
        data = {"title": "Блины", "servings": "2"}
        data.update(
            recipe_formset_data(
                [
                    {
                        "name": "мука",
                        "quantity": "0",
                        "unit": "г",
                        "note": "",
                    }
                ]
            )
        )

        response = self.client.post(reverse("recipe-create"), data)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Recipe.objects.exists())
        self.assertIn("quantity", response.context["formset"].errors[0])

    def test_navigation_and_catalog_show_create_link_to_authenticated_user(self):
        catalog_url = reverse("recipe-create")

        self.assertNotContains(
            self.client.get(reverse("recipe-catalog")),
            catalog_url,
        )

        self.client.force_login(self.user)
        response = self.client.get(reverse("recipe-catalog"))
        self.assertContains(response, catalog_url)
        self.assertContains(response, "Добавить рецепт")


class RecipeEditViewTests(TestCase):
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
        self.recipe = Recipe.objects.create(
            owner=self.owner,
            title="Блины",
            description="Старое описание",
            instructions="Старая инструкция",
            servings=4,
            is_published=False,
        )
        flour = Ingredient.objects.create(name="мука")
        RecipeIngredient.objects.create(
            recipe=self.recipe,
            ingredient=flour,
            source_name="мука",
            quantity=Decimal("200.000"),
            unit="г",
        )

    def test_owner_gets_prefilled_edit_form(self):
        self.client.force_login(self.owner)

        response = self.client.get(
            reverse("recipe-edit", args=[self.recipe.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "recipes/form.html")
        self.assertContains(response, 'value="Блины"')
        self.assertContains(response, 'value="мука"')
        self.assertContains(response, 'value="200"')
        self.assertContains(response, "Сохранить изменения")
        self.assertContains(response, 'name="ingredients-TOTAL_FORMS"')

    def test_non_owner_cannot_edit_published_recipe(self):
        self.recipe.is_published = True
        self.recipe.save(update_fields=["is_published"])
        self.client.force_login(self.other)
        url = reverse("recipe-edit", args=[self.recipe.pk])

        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, {"title": "Чужое"}).status_code, 403)
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Блины")

    def test_other_users_draft_returns_404(self):
        url = reverse("recipe-edit", args=[self.recipe.pk])

        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"title": "Чужое"}).status_code, 404)

    def test_owner_updates_recipe_and_replaces_ingredients(self):
        self.client.force_login(self.owner)
        data = {
            "title": "Блины с шоколадом",
            "description": "Новое описание",
            "instructions": "Новая инструкция",
            "servings": "6",
            "source_url": "https://example.test/bliny",
            "is_published": "on",
        }
        data.update(
            recipe_formset_data(
                [
                    {
                        "name": "мука",
                        "quantity": "200",
                        "unit": "г",
                        "note": "",
                        "DELETE": "on",
                    },
                    {
                        "name": "молоко",
                        "quantity": "500",
                        "unit": "мл",
                        "note": "",
                    },
                    {
                        "name": "сахар",
                        "quantity": "2",
                        "unit": "ст. л.",
                        "note": "",
                    },
                ],
                initial_forms=1,
            )
        )

        response = self.client.post(
            reverse("recipe-edit", args=[self.recipe.pk]),
            data,
            follow=True,
        )

        self.assertRedirects(
            response,
            reverse("recipe-page", args=[self.recipe.pk]),
        )
        self.assertContains(response, "Изменения сохранены.")
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Блины с шоколадом")
        self.assertEqual(self.recipe.description, "Новое описание")
        self.assertEqual(self.recipe.instructions, "Новая инструкция")
        self.assertEqual(self.recipe.servings, 6)
        self.assertEqual(self.recipe.source_url, "https://example.test/bliny")
        self.assertTrue(self.recipe.is_published)
        self.assertEqual(self.recipe.owner, self.owner)
        rows = list(self.recipe.recipe_ingredients.order_by("pk"))
        self.assertEqual(
            [row.source_name for row in rows],
            ["молоко", "сахар"],
        )
        self.assertEqual(rows[0].quantity, Decimal("500.000"))
        self.assertEqual(rows[1].unit, "ст. л.")

    def test_invalid_edit_does_not_change_recipe(self):
        self.client.force_login(self.owner)
        data = {"title": "", "servings": "4"}
        data.update(
            recipe_formset_data(
                [
                    {
                        "name": "мука",
                        "quantity": "200",
                        "unit": "г",
                        "note": "",
                    }
                ],
                initial_forms=1,
            )
        )

        response = self.client.post(
            reverse("recipe-edit", args=[self.recipe.pk]),
            data,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("title", response.context["form"].errors)
        self.recipe.refresh_from_db()
        self.assertEqual(self.recipe.title, "Блины")
        self.assertEqual(
            self.recipe.recipe_ingredients.get().source_name,
            "мука",
        )
