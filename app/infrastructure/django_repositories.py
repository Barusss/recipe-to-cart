"""Django ORM implementations of the application repository ports."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction

from django.db import transaction
from django.db.models import Prefetch, Q

from app.application.ports import RecipeRepository, ShoppingListRepository
from app.domain.recipes import Recipe, RecipeIngredient
from app.domain.shopping_lists import ShoppingList, ShoppingListItem
from app.models import (
    Ingredient as IngredientModel,
    Recipe as RecipeModel,
    RecipeIngredient as RecipeIngredientModel,
    ShoppingList as ShoppingListModel,
    ShoppingListItem as ShoppingListItemModel,
)


def _to_domain_quantity(value: Decimal | None) -> Fraction | None:
    return Fraction(value) if value is not None else None


def _to_model_quantity(value: Fraction | None) -> Decimal | None:
    if value is None:
        return None
    if abs(value) >= 10_000_000:
        raise ValueError("Quantity exceeds the supported model range")
    with localcontext() as context:
        context.prec = 28
        result = (
            Decimal(value.numerator) / Decimal(value.denominator)
        ).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if result == 0:
        raise ValueError("Quantity is below the supported precision of 0.001")
    if result.copy_abs() >= Decimal("10000000"):
        raise ValueError("Quantity exceeds the supported model range")
    return result


def _recipe_from_model(model: RecipeModel) -> Recipe:
    return Recipe(
        id=model.pk,
        owner_id=model.owner_id,
        title=model.title,
        owner_username=model.owner.username,
        description=model.description,
        instructions=model.instructions,
        servings=model.servings,
        source_url=model.source_url,
        is_published=model.is_published,
        ingredients=tuple(
            RecipeIngredient(
                id=row.pk,
                source_name=row.source_name,
                quantity=_to_domain_quantity(row.quantity),
                unit=row.unit,
                note=row.note,
                ingredient_id=row.ingredient_id,
                ingredient_name=(
                    row.ingredient.name if row.ingredient_id else None
                ),
            )
            for row in model.recipe_ingredients.all()
        ),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _shopping_list_from_model(model: ShoppingListModel) -> ShoppingList:
    return ShoppingList(
        id=model.pk,
        owner_id=model.owner_id,
        name=model.name,
        created_at=model.created_at,
        items=tuple(
            ShoppingListItem(
                id=item.pk,
                name=item.name,
                quantity=_to_domain_quantity(item.quantity),
                unit=item.unit,
                note=item.note,
                is_checked=item.is_checked,
                ingredient_id=item.ingredient_id,
                ingredient_name=(
                    item.ingredient.name if item.ingredient_id else None
                ),
            )
            for item in model.items.all()
        ),
    )


class DjangoRecipeRepository:
    def _visible(self, owner_id: int | None):
        queryset = RecipeModel.objects.prefetch_related(
            Prefetch(
                "recipe_ingredients",
                queryset=RecipeIngredientModel.objects.select_related(
                    "ingredient"
                ).order_by("pk"),
            )
        ).select_related("owner")
        if owner_id is None:
            return queryset.filter(is_published=True)
        return queryset.filter(Q(is_published=True) | Q(owner_id=owner_id))

    def list_visible(
        self,
        owner_id: int | None,
        search: str = "",
    ) -> list[Recipe]:
        queryset = self._visible(owner_id)
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(description__icontains=search)
            )
        return [_recipe_from_model(model) for model in queryset]

    def get_visible(self, recipe_id: int, owner_id: int | None) -> Recipe | None:
        model = self._visible(owner_id).filter(pk=recipe_id).first()
        return _recipe_from_model(model) if model else None

    @transaction.atomic
    def save(self, recipe: Recipe) -> Recipe:
        recipe.validate()
        if recipe.id is None:
            model = RecipeModel.objects.create(
                owner_id=recipe.owner_id,
                title=recipe.title,
                description=recipe.description,
                instructions=recipe.instructions,
                servings=recipe.servings,
                source_url=recipe.source_url,
                is_published=recipe.is_published,
            )
        else:
            try:
                model = RecipeModel.objects.get(pk=recipe.id)
            except RecipeModel.DoesNotExist as exc:
                raise LookupError("Recipe not found") from exc
            if model.owner_id != recipe.owner_id:
                raise PermissionError("Recipe owner cannot be changed")
            model.title = recipe.title
            model.description = recipe.description
            model.instructions = recipe.instructions
            model.servings = recipe.servings
            model.source_url = recipe.source_url
            model.is_published = recipe.is_published
            model.save()

        existing = {
            row.pk: row
            for row in model.recipe_ingredients.select_related("ingredient").all()
        }
        retained_ids = set()
        for line in recipe.ingredients:
            if line.id is not None and line.id not in existing:
                raise LookupError("Recipe ingredient does not belong to recipe")
            row = existing.get(line.id)
            if row is None:
                row = RecipeIngredientModel(recipe=model)
            else:
                retained_ids.add(row.pk)
            row.source_name = line.source_name
            row.quantity = _to_model_quantity(line.quantity)
            row.unit = line.unit
            row.note = line.note
            if line.ingredient_id is not None:
                row.ingredient_id = line.ingredient_id
            elif line.ingredient_name:
                ingredient, _ = IngredientModel.objects.get_or_create(
                    name=line.ingredient_name
                )
                row.ingredient = ingredient
            else:
                row.ingredient = None
            row.save()

        stale_ids = existing.keys() - retained_ids
        if stale_ids:
            RecipeIngredientModel.objects.filter(pk__in=stale_ids).delete()
        saved = self.get_visible(model.pk, recipe.owner_id)
        if saved is None:
            raise RuntimeError("Saved recipe is not visible to its owner")
        return saved

    def delete_owned(self, recipe_id: int, owner_id: int) -> bool:
        deleted, _ = RecipeModel.objects.filter(
            pk=recipe_id,
            owner_id=owner_id,
        ).delete()
        return deleted > 0


class DjangoShoppingListRepository:
    def _queryset(self):
        return ShoppingListModel.objects.prefetch_related(
            Prefetch(
                "items",
                queryset=ShoppingListItemModel.objects.select_related(
                    "ingredient"
                ).order_by("pk"),
            )
        )

    def list_owned(self, owner_id: int) -> list[ShoppingList]:
        queryset = self._queryset().filter(owner_id=owner_id)
        return [_shopping_list_from_model(model) for model in queryset]

    def get_owned(
        self,
        shopping_list_id: int,
        owner_id: int,
    ) -> ShoppingList | None:
        model = self._queryset().filter(
            pk=shopping_list_id,
            owner_id=owner_id,
        ).first()
        return _shopping_list_from_model(model) if model else None

    @transaction.atomic
    def save(self, shopping_list: ShoppingList) -> ShoppingList:
        shopping_list.validate()
        if shopping_list.id is None:
            model = ShoppingListModel.objects.create(
                owner_id=shopping_list.owner_id,
                name=shopping_list.name,
            )
        else:
            try:
                model = ShoppingListModel.objects.get(
                    pk=shopping_list.id,
                    owner_id=shopping_list.owner_id,
                )
            except ShoppingListModel.DoesNotExist as exc:
                raise LookupError("Shopping list not found") from exc
            model.name = shopping_list.name
            model.save(update_fields=["name"])

        existing = {
            item.pk: item
            for item in model.items.select_related("ingredient").all()
        }
        retained_ids = set()
        for item in shopping_list.items:
            if item.id is not None and item.id not in existing:
                raise LookupError("Shopping item does not belong to list")
            row = existing.get(item.id)
            if row is None:
                row = ShoppingListItemModel(shopping_list=model)
            else:
                retained_ids.add(row.pk)
            row.name = item.name
            row.quantity = _to_model_quantity(item.quantity)
            row.unit = item.unit
            row.note = item.note
            row.is_checked = item.is_checked
            if item.ingredient_id is not None:
                row.ingredient_id = item.ingredient_id
            else:
                row.ingredient = None
            row.save()

        stale_ids = existing.keys() - retained_ids
        if stale_ids:
            ShoppingListItemModel.objects.filter(pk__in=stale_ids).delete()
        saved = self.get_owned(model.pk, shopping_list.owner_id)
        if saved is None:
            raise RuntimeError("Saved shopping list is not visible to its owner")
        return saved

    def delete_owned(self, shopping_list_id: int, owner_id: int) -> bool:
        deleted, _ = ShoppingListModel.objects.filter(
            pk=shopping_list_id,
            owner_id=owner_id,
        ).delete()
        return deleted > 0


class DjangoIngredientCatalog:
    def find_id_by_name(self, name: str) -> int | None:
        return (
            IngredientModel.objects.filter(name__iexact=name)
            .order_by("name")
            .values_list("pk", flat=True)
            .first()
        )
