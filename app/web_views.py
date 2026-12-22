import re
from fractions import Fraction

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView as AuthLoginView
from django.contrib.auth.views import LogoutView as AuthLogoutView
from django.core.exceptions import PermissionDenied
from django.forms import formset_factory
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, TemplateView

from app.application.errors import (
    RecipeNotFound,
    RecipePermissionDenied,
    RecipeSourceNotFound,
    RecipeSourceUnavailable,
)
from app.domain.recipes import RecipeIngredient as DomainRecipeIngredient
from app.infrastructure.composition import recipe_use_cases
from app.presentation import format_quantity
from app.services.mealdb import API_URL as MEALDB_API_URL, search_meals
from app.services.recipe_parser import RecipeParseError

from .forms import (
    LoginForm,
    RecipeForm,
    RecipeIngredientForm,
    RegistrationForm,
)


INGREDIENT_PREFIX = "ingredients"

RecipeIngredientFormSet = formset_factory(
    RecipeIngredientForm,
    extra=2,
    can_delete=True,
)


def _current_owner_id(request):
    if request.user.is_authenticated:
        return request.user.id
    return None


def _visible_recipe(request, pk):
    recipe = recipe_use_cases().get_visible(
        pk,
        _current_owner_id(request),
    )
    if recipe is None:
        raise Http404("Рецепт не найден")
    return recipe


def _editable_recipe(request, pk):
    recipe = _visible_recipe(request, pk)
    if recipe.owner_id != request.user.id:
        raise PermissionDenied("Редактировать рецепт может только его автор.")
    return recipe


def _ingredient_formset(data=None, initial=None):
    return RecipeIngredientFormSet(
        data,
        initial=initial,
        prefix=INGREDIENT_PREFIX,
    )


def _ingredients_from_formset(formset):
    deleted_ids = {id(form) for form in formset.deleted_forms}
    ingredients = []
    for form in formset.forms:
        if id(form) in deleted_ids:
            continue
        data = getattr(form, "cleaned_data", None)
        if not data or not data.get("name"):
            continue
        quantity = data.get("quantity")
        ingredients.append(
            DomainRecipeIngredient(
                source_name=data["name"],
                quantity=(
                    Fraction(quantity) if quantity is not None else None
                ),
                unit=data.get("unit", ""),
                note=data.get("note", ""),
                ingredient_name=data["name"],
            )
        )
    return tuple(ingredients)


def _recipe_attributes(form, formset):
    data = form.cleaned_data
    return {
        "title": data["title"].strip(),
        "description": data["description"].strip(),
        "instructions": data["instructions"].strip(),
        "servings": data["servings"],
        "source_url": data["source_url"].strip(),
        "is_published": data["is_published"],
        "ingredients": _ingredients_from_formset(formset),
    }


def _recipe_form_initial(recipe):
    return {
        "title": recipe.title,
        "description": recipe.description,
        "instructions": recipe.instructions,
        "servings": recipe.servings,
        "source_url": recipe.source_url,
        "is_published": recipe.is_published,
    }


def _recipe_ingredient_initial(recipe):
    return [
        {
            "name": item.source_name,
            "quantity": format_quantity(item.quantity),
            "unit": item.unit,
            "note": item.note,
        }
        for item in recipe.ingredients
    ]


class HomeView(TemplateView):
    template_name = "home.html"


class RecipeCatalogView(TemplateView):
    template_name = "recipes/catalog.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        recipes = recipe_use_cases().list_visible(
            _current_owner_id(self.request),
            query,
        )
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
        recipe = _visible_recipe(self.request, self.kwargs["pk"])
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


class RecipeCreateView(LoginRequiredMixin, View):
    template_name = "recipes/form.html"

    def get(self, request):
        return self._render(request, RecipeForm(), _ingredient_formset())

    def post(self, request):
        form = RecipeForm(request.POST)
        formset = _ingredient_formset(data=request.POST)
        form_is_valid = form.is_valid()
        formset_is_valid = formset.is_valid()
        if form_is_valid and formset_is_valid:
            try:
                recipe = recipe_use_cases().create(
                    owner_id=request.user.id,
                    attributes=_recipe_attributes(form, formset),
                )
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Рецепт создан.")
                return redirect("recipe-page", pk=recipe.id)
        return self._render(request, form, formset)

    def _render(self, request, form, formset):
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "formset": formset,
                "recipe": None,
                "is_edit": False,
            },
        )


class RecipeEditView(LoginRequiredMixin, View):
    template_name = "recipes/form.html"

    def get(self, request, pk):
        recipe = _editable_recipe(request, pk)
        form = RecipeForm(initial=_recipe_form_initial(recipe))
        formset = _ingredient_formset(
            initial=_recipe_ingredient_initial(recipe)
        )
        return self._render(request, recipe, form, formset)

    def post(self, request, pk):
        recipe = _editable_recipe(request, pk)
        form = RecipeForm(request.POST)
        formset = _ingredient_formset(data=request.POST)
        form_is_valid = form.is_valid()
        formset_is_valid = formset.is_valid()
        if form_is_valid and formset_is_valid:
            try:
                updated = recipe_use_cases().update(
                    recipe.id,
                    request.user.id,
                    _recipe_attributes(form, formset),
                )
            except RecipeNotFound as exc:
                raise Http404("Рецепт не найден") from exc
            except RecipePermissionDenied as exc:
                raise PermissionDenied(str(exc)) from exc
            except ValueError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Изменения сохранены.")
                return redirect("recipe-page", pk=updated.id)
        return self._render(request, recipe, form, formset)

    def _render(self, request, recipe, form, formset):
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "formset": formset,
                "recipe": recipe,
                "is_edit": True,
                "imported": request.GET.get("imported") == "1",
            },
        )


class RecipeImportPageView(LoginRequiredMixin, View):
    template_name = "recipes/import.html"

    def get(self, request):
        query = request.GET.get("q", "").strip()
        results = None
        search_error = ""
        if query:
            try:
                meals = search_meals(query)
            except RecipeParseError:
                search_error = (
                    "Не удалось выполнить поиск в TheMealDB. "
                    "Попробуйте ещё раз позже."
                )
            except ValueError:
                search_error = "Введите запрос длиной от 1 до 100 символов."
            else:
                results = [
                    {
                        "meal_id": meal.meal_id,
                        "title": meal.title,
                        "source_url": MEALDB_API_URL + meal.meal_id,
                    }
                    for meal in meals
                ]
        return render(
            request,
            self.template_name,
            {
                "query": query,
                "results": results,
                "search_error": search_error,
                "edit_url_template": reverse(
                    "recipe-edit",
                    args=[0],
                ).replace("/0/", "/__id__/"),
            },
        )

    def post(self, request):
        meal_id = request.POST.get("meal_id", "").strip()
        if not re.fullmatch(r"[0-9]{1,12}", meal_id):
            messages.error(request, "Некорректный идентификатор рецепта TheMealDB.")
            return redirect("recipe-import-page")
        try:
            recipe = recipe_use_cases().import_by_meal_id(
                request.user.id,
                meal_id,
            )
        except RecipeSourceNotFound:
            messages.error(request, "Рецепт не найден в TheMealDB.")
        except RecipeSourceUnavailable as exc:
            messages.error(
                request,
                f"Не удалось импортировать рецепт из TheMealDB: {exc}",
            )
        except ValueError as exc:
            messages.error(request, f"Не удалось импортировать рецепт: {exc}")
        else:
            messages.success(
                request,
                "Рецепт импортирован как черновик. Проверьте ингредиенты "
                "и количество порций перед публикацией.",
            )
            return redirect(
                f"{reverse('recipe-edit', args=[recipe.id])}?imported=1"
            )
        return redirect("recipe-import-page")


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
