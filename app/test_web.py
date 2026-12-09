from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class PublicPageTests(TestCase):
    def test_home_page_uses_base_template_and_bootstrap_navigation(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home.html")
        self.assertTemplateUsed(response, "base.html")
        self.assertContains(response, "cdn.jsdelivr.net/npm/bootstrap@5.3.3")
        self.assertContains(response, reverse("login"))
        self.assertContains(response, reverse("register"))
        self.assertContains(response, "Войти")
        self.assertContains(response, "Регистрация")

    def test_login_page_renders_form(self):
        response = self.client.get(reverse("login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, "csrfmiddlewaretoken")

    def test_register_page_renders_form(self):
        response = self.client.get(reverse("register"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/register.html")
        self.assertContains(response, 'name="username"')
        self.assertContains(response, 'name="password1"')
        self.assertContains(response, 'name="password2"')
        self.assertContains(response, "csrfmiddlewaretoken")


class RegistrationViewTests(TestCase):
    def test_register_creates_account_logs_user_in_and_redirects_home(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "new-cook",
                "password1": "Strong-Pass-938!",
                "password2": "Strong-Pass-938!",
            },
            follow=True,
        )

        self.assertRedirects(response, reverse("home"))
        self.assertTrue(
            get_user_model().objects.filter(username="new-cook").exists()
        )
        self.assertEqual(response.context["user"].username, "new-cook")
        self.assertContains(response, "Вы вошли как")

    def test_register_rejects_mismatched_passwords(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "new-cook",
                "password1": "Strong-Pass-938!",
                "password2": "Another-Pass-938!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username="new-cook").exists())
        self.assertIn("password2", response.context["form"].errors)

    def test_register_rejects_duplicate_username(self):
        get_user_model().objects.create_user(
            username="existing-cook",
            password="Strong-Pass-938!",
        )

        response = self.client.post(
            reverse("register"),
            {
                "username": "existing-cook",
                "password1": "Strong-Pass-938!",
                "password2": "Strong-Pass-938!",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            get_user_model().objects.filter(username="existing-cook").count(),
            1,
        )

    def test_authenticated_user_is_redirected_away_from_register_page(self):
        user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("register"))

        self.assertRedirects(response, reverse("home"))


class LoginLogoutViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="cook",
            password="Strong-Pass-938!",
        )

    def test_login_authenticates_and_redirects_home(self):
        response = self.client.post(
            reverse("login"),
            {"username": "cook", "password": "Strong-Pass-938!"},
            follow=True,
        )

        self.assertRedirects(response, reverse("home"))
        self.assertEqual(response.context["user"], self.user)
        self.assertContains(response, "Вы вошли как")
        self.assertContains(response, "Вы вошли в аккаунт.")

    def test_login_honours_next_parameter(self):
        response = self.client.post(
            f"{reverse('login')}?next=/",
            {"username": "cook", "password": "Strong-Pass-938!"},
        )

        self.assertRedirects(response, reverse("home"))

    def test_login_rejects_invalid_credentials(self):
        response = self.client.post(
            reverse("login"),
            {"username": "cook", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Пожалуйста, введите правильные имя пользователя и пароль",
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_authenticated_user_is_redirected_away_from_login_page(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("login"))

        self.assertRedirects(response, reverse("home"))

    def test_logout_requires_post(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("logout"))

        self.assertEqual(response.status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_ends_session(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"), follow=True)

        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(response, "Вы вышли из аккаунта.")
        self.assertContains(response, "Войти")
