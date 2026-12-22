from collections.abc import Mapping

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import permissions, status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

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
from app.infrastructure.composition import (
    recipe_use_cases,
    shopping_list_use_cases,
)

from app.infrastructure.wikibooks_importer import WikibooksImporter
from app.infrastructure.russian_source_importer import RussianSourceImporter
from app.services.mealdb import API_URL as MEALDB_API_URL, search_meals
from app.services.racion import search_racion
from app.services.recipe_parser import RecipeParseError

from .serializers import (
    LoginSerializer,
    RecipeImportSerializer,
    RecipeInputSerializer,
    RecipeSerializer,
    RegistrationSerializer,
    ShoppingListCreateSerializer,
    ShoppingListItemCheckSerializer,
    ShoppingListItemSerializer,
    ShoppingListSerializer,
    UserSerializer,
)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CSRFCookieView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


@method_decorator(csrf_protect, name="dispatch")
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        login(request._request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request=request._request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        login(request._request, user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    def post(self, request):
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class CurrentUserView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class RecipeViewSet(viewsets.ViewSet):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]

    def list(self, request):
        owner_id = request.user.pk if request.user.is_authenticated else None
        recipes = recipe_use_cases().list_visible(
            owner_id,
            request.query_params.get("q", "").strip(),
        )
        return Response(RecipeSerializer(recipes, many=True).data)

    def retrieve(self, request, pk=None):
        owner_id = request.user.pk if request.user.is_authenticated else None
        recipe = recipe_use_cases().get_visible(int(pk), owner_id)
        if recipe is None:
            raise NotFound("Recipe not found")
        return Response(RecipeSerializer(recipe).data)

    def create(self, request):
        serializer = RecipeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            recipe = recipe_use_cases().create(
                request.user.pk,
                serializer.to_domain_attributes(),
            )
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(
            RecipeSerializer(recipe).data,
            status=status.HTTP_201_CREATED,
        )

    def partial_update(self, request, pk=None):
        serializer = RecipeInputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            recipe = recipe_use_cases().update(
                int(pk),
                request.user.pk,
                serializer.to_domain_attributes(),
            )
        except RecipeNotFound as exc:
            raise NotFound(str(exc)) from exc
        except RecipePermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(RecipeSerializer(recipe).data)

    def destroy(self, request, pk=None):
        try:
            recipe_use_cases().delete(int(pk), request.user.pk)
        except RecipeNotFound as exc:
            raise NotFound(str(exc)) from exc
        except RecipePermissionDenied as exc:
            raise PermissionDenied(str(exc)) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecipeImportView(APIView):
    def post(self, request):
        serializer = RecipeImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            data = serializer.validated_data
            if data["source"] == "wikibooks":
                recipe = recipe_use_cases(WikibooksImporter(data.get("variant", ""))).import_recipe(
                    request.user.pk, data["title"],
                    "Источник: Викиучебник. Авторы — участники страницы; "
                    "история авторства доступна по ссылке источника. "
                    "CC BY-SA 4.0; состав адаптирован для списка покупок.",
                )
            elif data["source"] in ("gustivela", "racion"):
                description = {
                    "gustivela": "Источник: Gustivela, CC0 1.0; состав нормализован.",
                    "racion": "Источник: Рацион; импортированы только состав и количества на порцию. "
                              "Оригинальные инструкции доступны по ссылке источника.",
                }[data["source"]]
                recipe = recipe_use_cases(RussianSourceImporter(data["source"])).import_recipe(
                    request.user.pk, data["source_id"], description,
                )
            else:
                recipe = recipe_use_cases().import_by_meal_id(
                    request.user.pk, data["meal_id"],
                )
        except RecipeSourceNotFound as exc:
            raise NotFound(str(exc)) from exc
        except RecipeSourceUnavailable as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            RecipeSerializer(recipe).data,
            status=status.HTTP_201_CREATED,
        )


class RecipeSourceSearchView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        source = request.query_params.get("source", "racion")
        query = request.query_params.get("q", "")
        if source == "racion":
            return self._racion_search(query)
        if source == "mealdb":
            return self._mealdb_search(query)
        raise ValidationError(
            {"source": "Внешний поиск доступен для Рациона и TheMealDB."}
        )

    def _racion_search(self, query):
        try:
            results = search_racion(query)
        except RecipeParseError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except ValueError as exc:
            raise ValidationError({"q": str(exc)}) from exc
        return Response(results)

    def _mealdb_search(self, query):
        try:
            meals = search_meals(query)
        except RecipeParseError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        except ValueError as exc:
            raise ValidationError({"q": str(exc)}) from exc
        return Response(
            [
                {
                    "source": "mealdb",
                    "source_id": meal.meal_id,
                    "title": meal.title,
                    "source_url": MEALDB_API_URL + meal.meal_id,
                }
                for meal in meals
            ]
        )


class ShoppingListView(APIView):
    def get(self, request):
        shopping_lists = shopping_list_use_cases().list_owned(request.user.pk)
        return Response(ShoppingListSerializer(shopping_lists, many=True).data)

    def post(self, request):
        serializer = ShoppingListCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        selections = [
            (selection["recipe_id"], selection.get("servings"))
            for selection in serializer.validated_data["recipes"]
        ]
        try:
            shopping_list = shopping_list_use_cases().create_from_recipes(
                owner_id=request.user.pk,
                name=serializer.validated_data["name"],
                selections=selections,
            )
        except InvalidRecipeSelection as exc:
            errors = [{} for _ in selections]
            errors[exc.selection_index] = {
                "recipe_id": [
                    f'Invalid pk "{exc.recipe_id}" - object does not exist.'
                ]
            }
            raise ValidationError({"recipes": errors}) from exc
        except InvalidShoppingRequest as exc:
            raise ValidationError({"recipes": [str(exc)]}) from exc
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(
            ShoppingListSerializer(shopping_list).data,
            status=status.HTTP_201_CREATED,
        )


class ShoppingListDetailView(APIView):
    def get(self, request, pk):
        shopping_list = shopping_list_use_cases().get_owned(pk, request.user.pk)
        if shopping_list is None:
            raise NotFound("Shopping list not found")
        return Response(ShoppingListSerializer(shopping_list).data)

    def delete(self, request, pk):
        try:
            shopping_list_use_cases().delete(pk, request.user.pk)
        except ShoppingListNotFound as exc:
            raise NotFound(str(exc)) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShoppingListItemView(APIView):
    def patch(self, request, list_pk, item_pk):
        if (
            not isinstance(request.data, Mapping)
            or set(request.data) != {"is_checked"}
        ):
            raise ValidationError({"is_checked": ["This field is required."]})
        serializer = ShoppingListItemCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            shopping_list = shopping_list_use_cases().set_item_checked(
                shopping_list_id=list_pk,
                item_id=item_pk,
                owner_id=request.user.pk,
                is_checked=serializer.validated_data["is_checked"],
            )
        except ResourceNotFound as exc:
            raise NotFound(str(exc)) from exc
        item = next(item for item in shopping_list.items if item.id == item_pk)
        return Response(ShoppingListItemSerializer(item).data)
