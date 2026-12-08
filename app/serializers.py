from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import serializers

from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
)


class RegistrationSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        user_model = get_user_model()
        username_field = user_model._meta.get_field("username")
        try:
            username_field.run_validators(attrs["username"])
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"username": exc.messages}) from exc
        try:
            validate_password(attrs["password"], user_model(username=attrs["username"]))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        if user_model.objects.filter(username=attrs["username"]).exists():
            raise serializers.ValidationError({"username": ["This username is already taken."]})
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return get_user_model().objects.create_user(**validated_data)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"username": ["This username is already taken."]}
            ) from exc


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class UserSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)


class RecipeIngredientSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="source_name", max_length=200)
    ingredient_name = serializers.CharField(
        source="ingredient.name",
        read_only=True,
        allow_null=True,
    )
    quantity = serializers.DecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=0,
        allow_null=True,
        required=False,
    )

    class Meta:
        model = RecipeIngredient
        fields = ("id", "name", "ingredient_name", "quantity", "unit", "note")
        read_only_fields = ("id", "ingredient_name")

    def validate_quantity(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value


class RecipeSerializer(serializers.ModelSerializer):
    owner = serializers.CharField(source="owner.username", read_only=True)
    servings = serializers.IntegerField(
        min_value=1,
        max_value=32767,
        allow_null=True,
        required=True,
    )
    ingredients = RecipeIngredientSerializer(
        source="recipe_ingredients",
        many=True,
        required=False,
    )

    class Meta:
        model = Recipe
        fields = (
            "id",
            "owner",
            "title",
            "description",
            "instructions",
            "servings",
            "source_url",
            "is_published",
            "ingredients",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "owner", "created_at", "updated_at")

    def _save_ingredients(self, recipe, ingredients):
        for data in ingredients:
            ingredient, _ = Ingredient.objects.get_or_create(name=data["source_name"])
            RecipeIngredient.objects.create(
                recipe=recipe,
                ingredient=ingredient,
                **data,
            )

    @transaction.atomic
    def create(self, validated_data):
        ingredients = validated_data.pop("recipe_ingredients", [])
        recipe = Recipe.objects.create(**validated_data)
        self._save_ingredients(recipe, ingredients)
        return recipe

    @transaction.atomic
    def update(self, instance, validated_data):
        ingredients = validated_data.pop("recipe_ingredients", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if ingredients is not None:
            instance.recipe_ingredients.all().delete()
            self._save_ingredients(instance, ingredients)
        return instance


class ShoppingListItemSerializer(serializers.ModelSerializer):
    ingredient_name = serializers.CharField(
        source="ingredient.name",
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = ShoppingListItem
        fields = (
            "id",
            "name",
            "ingredient_name",
            "quantity",
            "unit",
            "note",
            "is_checked",
        )
        read_only_fields = fields


class ShoppingListSerializer(serializers.ModelSerializer):
    items = ShoppingListItemSerializer(many=True, read_only=True)

    class Meta:
        model = ShoppingList
        fields = ("id", "name", "created_at", "items")
        read_only_fields = fields


class VisibleRecipeField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        queryset = super().get_queryset()
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return queryset.filter(Q(is_published=True) | Q(owner=request.user))
        return queryset.filter(is_published=True)


class RecipeSelectionSerializer(serializers.Serializer):
    recipe_id = VisibleRecipeField(
        source="recipe",
        queryset=Recipe.objects.all(),
    )
    servings = serializers.IntegerField(min_value=1, allow_null=True, required=False)


class ShoppingListCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    recipes = RecipeSelectionSerializer(many=True, allow_empty=False)


class RecipeImportSerializer(serializers.Serializer):
    meal_id = serializers.RegexField(regex=r"^[0-9]{1,12}$")


class ShoppingListItemCheckSerializer(serializers.Serializer):
    is_checked = serializers.BooleanField()
