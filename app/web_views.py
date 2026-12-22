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
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import CreateView, TemplateView

from app.application.errors import (
    InvalidRecipeSelection,
    InvalidShoppingRequest,
    RecipeNotFound,
    RecipePermissionDenied,
    RecipeSourceNotFound,
    RecipeSourceUnavailable,
    ResourceNotFound,
    ShoppingListNotFound,
)
from app.domain.recipes import RecipeIngredient as DomainRecipeIngredient
from app.infrastructure.composition import (
    recipe_use_cases,
    shopping_list_use_cases,
)
from app.infrastructure.russian_source_importer import RussianSourceImporter
from app.infrastructure.wikibooks_importer import WikibooksImporter
from app.services.catalog_crawl import GUSTIVELA_ATTRIBUTION, WIKI_ATTRIBUTION, gustivela_slug
from app.services.racion import search_racion
from app.serializers import RecipeImportSerializer
from app.presentation import format_quantity
from app.selection import (
    add_to_selection,
    get_selection,
    remove_from_selection,
    save_selection,
    selection_ids,
    set_selection_servings,
)
from app.services.mealdb import API_URL as MEALDB_API_URL, search_meals
from app.services.recipe_parser import RecipeParseError

from .forms import (
    LoginForm,
    RecipeForm,
    RecipeIngredientForm,
    RegistrationForm,
    ShoppingListForm,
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
                "selected_ids": selection_ids(self.request),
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
                "in_selection": recipe.id in selection_ids(self.request),
            }
        )
        return context


class SelectionView(TemplateView):
    template_name = "selection/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        owner_id = _current_owner_id(self.request)
        visible = {
            recipe.id: recipe
            for recipe in recipe_use_cases().list_visible(owner_id)
        }
        stored = get_selection(self.request)
        selected_items = []
        for item in stored:
            recipe = visible.get(item["recipe_id"])
            if recipe is not None:
                selected_items.append(
                    {
                        "recipe": recipe,
                        "servings": item["servings"],
                    }
                )
        if len(selected_items) != len(stored):
            save_selection(
                self.request,
                [
                    {
                        "recipe_id": entry["recipe"].id,
                        "servings": entry["servings"],
                    }
                    for entry in selected_items
                ],
            )
        context.update(
            {
                "selected_items": selected_items,
                "selected_count": len(selected_items),
                "default_list_name": (
                    f"Список покупок от {timezone.localtime():%d.%m.%Y}"
                ),
            }
        )
        return context


class SelectionAddView(View):
    def post(self, request, pk):
        recipe = _visible_recipe(request, pk)
        try:
            added = add_to_selection(request, recipe)
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            if added:
                messages.success(
                    request,
                    f"Блюдо «{recipe.title}» добавлено в выбор.",
                )
            else:
                messages.info(
                    request,
                    f"Блюдо «{recipe.title}» уже есть в выборе.",
                )
        next_url = request.POST.get("next", "").strip()
        if next_url and url_has_allowed_host_and_scheme(
            next_url,
            {request.get_host()},
        ):
            return redirect(next_url)
        return redirect("recipe-catalog")


class SelectionRemoveView(View):
    def post(self, request, pk):
        remove_from_selection(request, pk)
        messages.info(request, "Блюдо удалено из выбора.")
        return redirect("selection")


class SelectionUpdateView(View):
    def post(self, request, pk):
        recipe = _visible_recipe(request, pk)
        raw_value = request.POST.get("servings", "").strip()
        servings = None
        if raw_value:
            try:
                servings = int(raw_value)
            except ValueError:
                messages.error(
                    request,
                    "Количество порций должно быть целым числом.",
                )
                return redirect("selection")
            if servings <= 0 or servings > 32767:
                messages.error(
                    request,
                    "Количество порций должно быть числом от 1 до 32767.",
                )
                return redirect("selection")
        if recipe.servings is None and servings is not None:
            messages.error(
                request,
                "У этого рецепта не указано исходное количество порций. "
                "Отредактируйте рецепт или оставьте поле пустым.",
            )
            return redirect("selection")
        if not set_selection_servings(request, pk, servings):
            messages.error(request, "Блюдо не найдено в выборе.")
        else:
            messages.success(request, "Количество порций обновлено.")
        return redirect("selection")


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
        racion_query = request.GET.get("racion_q", "").strip()
        racion_results = None
        racion_error = ""
        if racion_query:
            try:
                racion_results = search_racion(racion_query)
            except (RecipeParseError, ValueError) as exc:
                racion_error = str(exc)
        return render(
            request,
            self.template_name,
            {
                "racion_query": racion_query,
                "racion_results": racion_results,
                "racion_error": racion_error,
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
        source = request.POST.get("source", "mealdb")
        if source != "mealdb":
            return self.import_russian(request, source)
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


    def import_russian(self, request, source):
        data = {"source": source}
        if source == "gustivela":
            value = request.POST.get("source_id", "").strip()
            data["source_id"] = gustivela_slug(value) or value
        elif source == "racion":
            data["source_id"] = request.POST.get("source_id", "").strip()
        elif source == "wikibooks":
            data["title"] = request.POST.get("title", "").strip()
            data["variant"] = request.POST.get("variant", "").strip()
        serializer = RecipeImportSerializer(data=data)
        if not serializer.is_valid():
            messages.error(request, "Некорректный источник или идентификатор рецепта.")
            return redirect("recipe-import-page")
        values = serializer.validated_data
        try:
            if source == "wikibooks":
                importer = WikibooksImporter(values.get("variant", ""))
                key, description = values["title"], WIKI_ATTRIBUTION
            else:
                importer = RussianSourceImporter(source)
                key = values["source_id"]
                description = (GUSTIVELA_ATTRIBUTION if source == "gustivela" else
                               "Источник: Рацион; состав и количества на порцию. "
                               "Оригинальные инструкции доступны по ссылке.")
            recipe = recipe_use_cases(importer).import_recipe(request.user.id, key, description)
        except (RecipeSourceNotFound, RecipeSourceUnavailable, ValueError) as exc:
            messages.error(request, f"Не удалось импортировать рецепт: {exc}")
            return redirect("recipe-import-page")
        messages.success(request, "Рецепт импортирован как черновик. Проверьте ингредиенты и порции.")
        return redirect(f"{reverse('recipe-edit', args=[recipe.id])}?imported=1")


def _shopping_list_summary(shopping_list):
    item_count = len(shopping_list.items)
    checked_count = sum(
        1 for item in shopping_list.items if item.is_checked
    )
    progress_percent = (
        round(checked_count * 100 / item_count) if item_count else 0
    )
    return {
        "shopping_list": shopping_list,
        "item_count": item_count,
        "checked_count": checked_count,
        "progress_percent": progress_percent,
    }


class ShoppingListsPageView(LoginRequiredMixin, TemplateView):
    template_name = "shopping_lists/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        lists = shopping_list_use_cases().list_owned(self.request.user.id)
        context["shopping_lists"] = [
            _shopping_list_summary(shopping_list) for shopping_list in lists
        ]
        return context


class ShoppingListDetailPageView(LoginRequiredMixin, TemplateView):
    template_name = "shopping_lists/detail.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        shopping_list = shopping_list_use_cases().get_owned(
            self.kwargs["pk"],
            self.request.user.id,
        )
        if shopping_list is None:
            raise Http404("Список покупок не найден")
        context.update(_shopping_list_summary(shopping_list))
        return context


class ShoppingListCreatePageView(LoginRequiredMixin, View):
    def post(self, request):
        selection = get_selection(request)
        if not selection:
            messages.error(
                request,
                "Сначала выберите хотя бы одно блюдо для списка покупок.",
            )
            return redirect("selection")
        form = ShoppingListForm(request.POST)
        if not form.is_valid():
            messages.error(
                request,
                "Укажите название списка покупок длиной не более 200 символов.",
            )
            return redirect("selection")
        selections = [
            (item["recipe_id"], item.get("servings"))
            for item in selection
        ]
        try:
            shopping_list = shopping_list_use_cases().create_from_recipes(
                owner_id=request.user.id,
                name=form.cleaned_data["name"],
                selections=selections,
            )
        except InvalidRecipeSelection:
            messages.error(
                request,
                "Один из выбранных рецептов больше недоступен. "
                "Проверьте выбор блюд.",
            )
            return redirect("selection")
        except InvalidShoppingRequest as exc:
            messages.error(
                request,
                f"Не удалось сформировать список покупок: {exc}",
            )
            return redirect("selection")
        except ValueError as exc:
            messages.error(
                request,
                f"Не удалось сформировать список покупок: {exc}",
            )
            return redirect("selection")
        save_selection(request, [])
        messages.success(
            request,
            f"Список покупок «{shopping_list.name}» сформирован.",
        )
        return redirect("shopping-list-page", pk=shopping_list.id)


class ShoppingListDeletePageView(LoginRequiredMixin, View):
    def post(self, request, pk):
        try:
            shopping_list_use_cases().delete(pk, request.user.id)
        except ShoppingListNotFound as exc:
            raise Http404("Список покупок не найден") from exc
        messages.success(request, "Список покупок удалён.")
        return redirect("shopping-lists-page")


class ShoppingListItemTogglePageView(LoginRequiredMixin, View):
    def post(self, request, list_pk, item_pk):
        is_checked = request.POST.get("is_checked") == "on"
        try:
            shopping_list_use_cases().set_item_checked(
                shopping_list_id=list_pk,
                item_id=item_pk,
                owner_id=request.user.id,
                is_checked=is_checked,
            )
        except (ResourceNotFound, ShoppingListNotFound) as exc:
            raise Http404("Позиция списка покупок не найдена") from exc
        messages.success(request, "Отметка о покупке обновлена.")
        return redirect("shopping-list-page", pk=list_pk)


class RecipeDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        recipe = _editable_recipe(request, pk)
        try:
            recipe_use_cases().delete(recipe.id, request.user.id)
        except RecipeNotFound as exc:
            raise Http404("Рецепт не найден") from exc
        except RecipePermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        remove_from_selection(request, recipe.id)
        messages.success(request, f"Рецепт «{recipe.title}» удалён.")
        return redirect("recipe-catalog")


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("home")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("home")
        return super().dispatch(request, *args, **kwargs)

    def _next_url(self):
        candidate = (
            self.request.POST.get("next")
            or self.request.GET.get("next", "")
        ).strip()
        if candidate and url_has_allowed_host_and_scheme(
            candidate,
            {self.request.get_host()},
        ):
            return candidate
        return ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        next_url = self._next_url()
        if next_url:
            context["next"] = next_url
        return context

    def get_success_url(self):
        return self._next_url() or str(self.success_url)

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
