"""Recipe aggregate and its ingredient lines."""
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction

from .ingredients import Ingredient, parse_ingredient
from .shopping import RecipeForShopping


@dataclass(frozen=True)
class RecipeIngredient:
    source_name: str
    quantity: Fraction | None = None
    unit: str = ""
    note: str = ""
    id: int | None = None
    ingredient_id: int | None = None
    ingredient_name: str | None = None

    def __post_init__(self):
        self.validate()

    def validate(self):
        if not self.source_name.strip():
            raise ValueError("Ingredient source name is required")
        if self.quantity is not None and self.quantity <= 0:
            raise ValueError("Ingredient quantity must be positive")
        if self.id is not None and self.id <= 0:
            raise ValueError("Ingredient row ID must be positive")
        if self.ingredient_id is not None and self.ingredient_id <= 0:
            raise ValueError("Ingredient ID must be positive")

    def for_calculation(self) -> Ingredient:
        if self.ingredient_name:
            return Ingredient(
                self.ingredient_name,
                self.quantity,
                self.unit,
                self.note,
            )
        parsed = parse_ingredient(self.source_name)
        name = parsed.name
        quantity = self.quantity if self.quantity is not None else parsed.amount
        unit = self.unit or parsed.unit
        note = self.note or (
            parsed.note if self.quantity is None and not self.unit else ""
        )
        return Ingredient(name, quantity, unit, note)


@dataclass
class Recipe:
    owner_id: int
    title: str
    instructions: str
    servings: int | None
    description: str = ""
    source_url: str = ""
    is_published: bool = False
    ingredients: tuple[RecipeIngredient, ...] = ()
    owner_username: str = ""
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def __post_init__(self):
        self.validate()

    def validate(self):
        if self.owner_id <= 0:
            raise ValueError("Recipe owner is required")
        if not self.title.strip():
            raise ValueError("Recipe title is required")
        if self.servings is not None and self.servings <= 0:
            raise ValueError("Recipe servings must be positive or unknown")
        if self.id is not None and self.id <= 0:
            raise ValueError("Recipe ID must be positive")
        ingredient_ids = [
            ingredient.id
            for ingredient in self.ingredients
            if ingredient.id is not None
        ]
        if len(ingredient_ids) != len(set(ingredient_ids)):
            raise ValueError("Recipe ingredient row IDs must be unique")
        for ingredient in self.ingredients:
            ingredient.validate()

    def for_shopping(self) -> RecipeForShopping:
        return RecipeForShopping(
            title=self.title,
            ingredients=tuple(
                ingredient.for_calculation()
                for ingredient in self.ingredients
            ),
            servings=self.servings,
            source_url=self.source_url,
        )
