from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from app.models import Recipe
from app.selection import SESSION_KEY


class RecipeDeleteViewTests(TestCase):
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
            instructions="Смешать и обжарить.",
            servings=4,
            is_published=True,
        )
        self.other_draft = Recipe.objects.create(
            owner=self.other,
            title="Чужой черновик",
            instructions="",
            servings=2,
            is_published=False,
        )

    def delete_url(self, recipe=None):
        recipe = recipe or self.recipe
        return reverse("recipe-delete", args=[recipe.pk])

    def test_route(self):
        self.assertEqual(self.delete_url(), f"/recipes/{self.recipe.pk}/delete/")

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.post(self.delete_url())

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={self.delete_url()}",
        )
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_owner_deletes_recipe_and_removes_it_from_selection(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("selection-add", args=[self.recipe.pk]))
        self.assertEqual(len(self.client.session[SESSION_KEY]), 1)

        response = self.client.post(self.delete_url(), follow=True)

        self.assertRedirects(response, reverse("recipe-catalog"))
        self.assertContains(response, "Рецепт «Блины» удалён.")
        self.assertFalse(Recipe.objects.filter(pk=self.recipe.pk).exists())
        self.assertEqual(self.client.session[SESSION_KEY], [])
        self.assertEqual(
            [recipe.title for recipe in response.context["recipes"]],
            [],
        )

    def test_non_owner_cannot_delete_published_recipe(self):
        self.client.force_login(self.other)

        response = self.client.post(self.delete_url())

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_non_owner_cannot_delete_another_users_draft(self):
        self.client.force_login(self.owner)

        response = self.client.post(self.delete_url(self.other_draft))

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Recipe.objects.filter(pk=self.other_draft.pk).exists()
        )

    def test_get_is_not_allowed(self):
        self.client.force_login(self.owner)

        response = self.client.get(self.delete_url())

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Recipe.objects.filter(pk=self.recipe.pk).exists())

    def test_detail_shows_delete_form_with_confirmation_only_to_owner(self):
        detail_url = reverse("recipe-page", args=[self.recipe.pk])
        delete_url = self.delete_url()

        response = self.client.get(detail_url)
        self.assertNotContains(response, delete_url)

        self.client.force_login(self.other)
        response = self.client.get(detail_url)
        self.assertNotContains(response, delete_url)

        self.client.force_login(self.owner)
        response = self.client.get(detail_url)
        self.assertContains(response, delete_url)
        self.assertContains(response, 'data-confirm="Удалить рецепт «Блины»?')
        self.assertContains(response, "static/js/confirm.js")


class RegisterNextRedirectTests(TestCase):
    password = "Strong-Pass-938!"

    def register_data(self, username, next_url=None):
        data = {
            "username": username,
            "password1": self.password,
            "password2": self.password,
        }
        if next_url is not None:
            data["next"] = next_url
        return data

    def test_register_honours_safe_next_url(self):
        response = self.client.post(
            f"{reverse('register')}?next=/selection/",
            self.register_data("new-cook", "/selection/"),
        )

        self.assertRedirects(response, "/selection/")

    def test_register_ignores_external_next_url(self):
        response = self.client.post(
            reverse("register"),
            self.register_data("new-cook", "https://evil.example/"),
        )

        self.assertRedirects(response, reverse("home"))

    def test_register_form_keeps_next_in_hidden_field(self):
        response = self.client.get(f"{reverse('register')}?next=/selection/")

        self.assertContains(
            response,
            '<input type="hidden" name="next" value="/selection/">',
            html=True,
        )


class NavigationLinksTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )

    def test_navigation_has_new_sections(self):
        response = self.client.get(reverse("home"))

        self.assertContains(response, reverse("selection"))
        self.assertNotContains(response, reverse("recipe-import-page"))
        self.assertNotContains(response, reverse("shopping-lists-page"))

        self.client.force_login(self.user)
        response = self.client.get(reverse("home"))

        self.assertContains(response, reverse("selection"))
        self.assertContains(response, reverse("recipe-import-page"))
        self.assertContains(response, reverse("shopping-lists-page"))
        self.assertContains(response, reverse("recipe-create"))
        self.assertContains(response, reverse("recipe-catalog"))
