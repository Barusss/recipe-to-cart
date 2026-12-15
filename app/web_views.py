from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView as AuthLoginView
from django.contrib.auth.views import LogoutView as AuthLogoutView
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView

from app.infrastructure.composition import recipe_use_cases

from .forms import LoginForm, RegistrationForm


class HomeView(TemplateView):
    template_name = "home.html"


class RecipeCatalogView(TemplateView):
    template_name = "recipes/catalog.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        owner_id = (
            self.request.user.id
            if self.request.user.is_authenticated
            else None
        )
        recipes = recipe_use_cases().list_visible(owner_id, query)
        context.update(
            {
                "recipes": recipes,
                "query": query,
                "recipe_count": len(recipes),
            }
        )
        return context


class RecipeDetailView(TemplateView):
    template_name = "recipes/detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        recipe = self.get_recipe()
        context.update(
            {
                "recipe": recipe,
                "is_owner": (
                    self.request.user.is_authenticated
                    and recipe.owner_id == self.request.user.id
                ),
            }
        )
        return context

    def get_recipe(self):
        owner_id = (
            self.request.user.id
            if self.request.user.is_authenticated
            else None
        )
        recipe = recipe_use_cases().get_visible(
            self.kwargs["pk"],
            owner_id,
        )
        if recipe is None:
            raise Http404("Рецепт не найден")
        return recipe


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(
            self.request,
            "Аккаунт создан. Добро пожаловать в RecipeToCart!",
        )
        return response


class LoginView(AuthLoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Вы вошли в аккаунт.")
        return response


class LogoutView(AuthLogoutView):
    next_page = reverse_lazy("home")

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.info(request, "Вы вышли из аккаунта.")
        return response
