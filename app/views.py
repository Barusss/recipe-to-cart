from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import permissions, status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from app.services.ingredients import Ingredient as ProcessingIngredient
from app.services.mealdb import import_meal
from app.services.recipe_parser import RecipeParseError
from app.services.ingredients import parse_ingredient
from app.services.shopping import Recipe as ProcessingRecipe
from app.services.shopping import build_shopping_list

from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
)
from .serializers import (
    LoginSerializer,
    RecipeImportSerializer,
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


class IsRecipeOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        return (
            request.method in permissions.SAFE_METHODS
            or obj.owner_id == request.user.id
        )


class RecipeViewSet(viewsets.ModelViewSet):
    serializer_class = RecipeSerializer
    permission_classes = [IsRecipeOwnerOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = Recipe.objects.select_related("owner").prefetch_related(
            "recipe_ingredients__ingredient"
        )
        if self.request.user.is_authenticated:
            queryset = queryset.filter(
                Q(is_published=True) | Q(owner=self.request.user)
            )
        else:
            queryset = queryset.filter(is_published=True)
        search = (
            self.request.query_params.get("q", "").strip()
            if self.action == "list"
            else ""
        )
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(description__icontains=search)
            )
        return queryset

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated(), IsRecipeOwnerOrReadOnly()]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class RecipeImportView(APIView):
    def post(self, request):
        serializer = RecipeImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            imported = import_meal(serializer.validated_data["meal_id"])
        except RecipeParseError as exc:
            status_code = (
                status.HTTP_404_NOT_FOUND
                if str(exc) == "Recipe not found"
                else status.HTTP_502_BAD_GATEWAY
            )
            return Response({"detail": str(exc)}, status=status_code)

        try:
            with transaction.atomic():
                recipe = Recipe.objects.create(
                    owner=request.user,
                    title=imported.title,
                    instructions="",
                    servings=imported.servings,
                    source_url=imported.source_url,
                )
                for item in imported.ingredients:
                    ingredient, _ = Ingredient.objects.get_or_create(name=item.name)
                    quantity = (
                        _decimal_quantity(item.amount)
                        if item.amount is not None
                        else None
                    )
                    RecipeIngredient.objects.create(
                        recipe=recipe,
                        ingredient=ingredient,
                        source_name=item.name,
                        quantity=quantity,
                        unit=item.unit,
                        note=item.note,
                    )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc.detail)},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        recipe = Recipe.objects.prefetch_related(
            "recipe_ingredients__ingredient"
        ).get(pk=recipe.pk)
        return Response(RecipeSerializer(recipe).data, status=status.HTTP_201_CREATED)


def _processing_recipe(recipe):
    ingredients = []
    for row in recipe.recipe_ingredients.all():
        if row.ingredient_id:
            name = row.ingredient.name
            amount = Fraction(row.quantity) if row.quantity is not None else None
            unit = row.unit
            note = row.note
        else:
            parsed = parse_ingredient(row.source_name)
            name = parsed.name
            amount = (
                Fraction(row.quantity)
                if row.quantity is not None
                else parsed.amount
            )
            unit = row.unit or parsed.unit
            note = row.note or parsed.note
        ingredients.append(ProcessingIngredient(name, amount, unit, note))
    return ProcessingRecipe(
        title=recipe.title,
        ingredients=tuple(ingredients),
        servings=recipe.servings,
        source_url=recipe.source_url,
    )


def _decimal_quantity(amount):
    with localcontext() as context:
        context.prec = 28
        value = (
            Decimal(amount.numerator) / Decimal(amount.denominator)
        ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if value == 0 and amount:
        raise ValidationError(
            "Calculated quantity is below the supported precision of 0.001."
        )
    if value.copy_abs() >= Decimal("10000000"):
        raise ValidationError("Calculated quantity exceeds the supported range.")
    return value


class ShoppingListView(APIView):
    def get(self, request):
        lists = ShoppingList.objects.filter(owner=request.user).prefetch_related(
            "items__ingredient"
        )
        return Response(ShoppingListSerializer(lists, many=True).data)

    def post(self, request):
        serializer = ShoppingListCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        selections = serializer.validated_data["recipes"]

        try:
            calculated = build_shopping_list([
                (
                    _processing_recipe(selection["recipe"]),
                    selection.get("servings"),
                )
                for selection in selections
            ])
        except ValueError as exc:
            raise ValidationError({"recipes": [str(exc)]}) from exc

        with transaction.atomic():
            shopping_list = ShoppingList.objects.create(
                owner=request.user,
                name=serializer.validated_data["name"],
            )
            items = []
            for item in calculated:
                quantity = (
                    _decimal_quantity(item.amount)
                    if item.amount is not None
                    else None
                )
                ingredient = Ingredient.objects.filter(
                    name__iexact=item.name
                ).first()
                items.append(
                    ShoppingListItem(
                        shopping_list=shopping_list,
                        ingredient=ingredient,
                        name=item.name,
                        quantity=quantity,
                        unit=item.unit,
                        note=item.note,
                    )
                )
            ShoppingListItem.objects.bulk_create(items)

        shopping_list = ShoppingList.objects.prefetch_related(
            "items__ingredient"
        ).get(pk=shopping_list.pk)
        return Response(
            ShoppingListSerializer(shopping_list).data,
            status=status.HTTP_201_CREATED,
        )


class ShoppingListDetailView(APIView):
    def get_object(self, request, pk):
        try:
            return ShoppingList.objects.prefetch_related("items__ingredient").get(
                pk=pk,
                owner=request.user,
            )
        except ShoppingList.DoesNotExist as exc:
            raise Http404 from exc

    def get(self, request, pk):
        shopping_list = self.get_object(request, pk)
        return Response(ShoppingListSerializer(shopping_list).data)

    def delete(self, request, pk):
        self.get_object(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShoppingListItemView(APIView):
    def patch(self, request, list_pk, item_pk):
        try:
            item = ShoppingListItem.objects.get(
                pk=item_pk,
                shopping_list_id=list_pk,
                shopping_list__owner=request.user,
            )
        except ShoppingListItem.DoesNotExist as exc:
            raise Http404 from exc

        if (
            not isinstance(request.data, Mapping)
            or set(request.data) != {"is_checked"}
        ):
            raise ValidationError({"is_checked": ["This field is required."]})
        check = ShoppingListItemCheckSerializer(data=request.data)
        check.is_valid(raise_exception=True)
        item.is_checked = check.validated_data["is_checked"]
        item.save(update_fields=["is_checked"])
        return Response(ShoppingListItemSerializer(item).data)
