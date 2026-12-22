from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers

from app.domain.recipes import RecipeIngredient as DomainRecipeIngredient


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


class QuantityStringField(serializers.Field):
    def to_representation(self, value):
        if value is None:
            return None
        amount = Fraction(value)
        with localcontext() as context:
            context.prec = 28
            decimal_value = (
                Decimal(amount.numerator) / Decimal(amount.denominator)
            ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
        return format(decimal_value, ".3f")


class RecipeIngredientInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    quantity = serializers.DecimalField(
        max_digits=10,
        decimal_places=3,
        min_value=0,
        allow_null=True,
        required=False,
    )
    unit = serializers.CharField(max_length=32, allow_blank=True, required=False)
    note = serializers.CharField(max_length=200, allow_blank=True, required=False)

    def validate_quantity(self, value):
        if value is not None and value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value

    @staticmethod
    def to_domain(data):
        quantity = data.get("quantity")
        return DomainRecipeIngredient(
            source_name=data["name"],
            quantity=Fraction(quantity) if quantity is not None else None,
            unit=data.get("unit", ""),
            note=data.get("note", ""),
            ingredient_name=data["name"],
        )


class RecipeInputSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    description = serializers.CharField(allow_blank=True, required=False)
    instructions = serializers.CharField(allow_blank=True, required=False)
    servings = serializers.IntegerField(
        min_value=1,
        max_value=32767,
        allow_null=True,
        required=True,
    )
    source_url = serializers.URLField(allow_blank=True, required=False)
    is_published = serializers.BooleanField(required=False)
    ingredients = RecipeIngredientInputSerializer(many=True, required=False)

    def to_domain_attributes(self):
        attributes = dict(self.validated_data)
        if "ingredients" in attributes:
            attributes["ingredients"] = tuple(
                RecipeIngredientInputSerializer.to_domain(item)
                for item in attributes["ingredients"]
            )
        return attributes


class RecipeIngredientOutputSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(source="source_name", read_only=True)
    ingredient_name = serializers.CharField(read_only=True, allow_null=True)
    quantity = QuantityStringField(read_only=True, allow_null=True)
    unit = serializers.CharField(read_only=True)
    note = serializers.CharField(read_only=True)


class RecipeSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    owner = serializers.CharField(source="owner_username", read_only=True)
    title = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    instructions = serializers.CharField(read_only=True)
    servings = serializers.IntegerField(read_only=True, allow_null=True)
    source_url = serializers.CharField(read_only=True)
    is_published = serializers.BooleanField(read_only=True)
    ingredients = RecipeIngredientOutputSerializer(many=True, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)


class ShoppingListItemSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    ingredient_name = serializers.CharField(read_only=True, allow_null=True)
    quantity = QuantityStringField(read_only=True, allow_null=True)
    unit = serializers.CharField(read_only=True)
    note = serializers.CharField(read_only=True)
    is_checked = serializers.BooleanField(read_only=True)


class ShoppingListSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    items = ShoppingListItemSerializer(many=True, read_only=True)


class RecipeIdField(serializers.IntegerField):
    def to_internal_value(self, data):
        try:
            return super().to_internal_value(data)
        except serializers.ValidationError as exc:
            if data is None:
                raise
            raise serializers.ValidationError(
                f'Invalid pk "{data}" - object does not exist.',
                code="does_not_exist",
            ) from exc


class RecipeSelectionSerializer(serializers.Serializer):
    recipe_id = RecipeIdField()
    servings = serializers.IntegerField(min_value=1, allow_null=True, required=False)


class ShoppingListCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    recipes = RecipeSelectionSerializer(many=True, allow_empty=False)


class RecipeImportSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=("mealdb", "wikibooks", "gustivela", "racion"), default="mealdb")
    meal_id = serializers.RegexField(regex=r"^[0-9]{1,12}$", required=False)
    source_id = serializers.RegexField(regex=r"^[a-z0-9][a-z0-9_-]{0,150}$", required=False)
    title = serializers.CharField(max_length=180, required=False)
    variant = serializers.CharField(max_length=180, required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs["source"] == "mealdb":
            if "meal_id" not in attrs or any(key in attrs for key in ("title", "variant", "source_id")):
                raise serializers.ValidationError("Укажите только meal_id для TheMealDB.")
        elif attrs["source"] == "wikibooks":
            if "title" not in attrs or "meal_id" in attrs or "source_id" in attrs:
                raise serializers.ValidationError("Укажите title для Викиучебника.")
            if "://" in attrs["title"]:
                raise serializers.ValidationError("Укажите название, а не URL.")
        else:
            if "source_id" not in attrs or any(key in attrs for key in ("meal_id", "title", "variant")):
                raise serializers.ValidationError("Укажите source_id для выбранного источника.")
            if attrs["source"] == "racion" and len(attrs["source_id"]) > 101:
                raise serializers.ValidationError("Недопустимый идентификатор Рациона.")
        return attrs


class ShoppingListItemCheckSerializer(serializers.Serializer):
    is_checked = serializers.BooleanField()
