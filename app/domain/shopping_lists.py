"""Shopping-list aggregate and its purchase items."""
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction


@dataclass
class ShoppingListItem:
    name: str
    quantity: Fraction | None = None
    unit: str = ""
    note: str = ""
    is_checked: bool = False
    id: int | None = None
    ingredient_id: int | None = None
    ingredient_name: str | None = None

    def __post_init__(self):
        self.validate()

    def validate(self):
        if not self.name.strip():
            raise ValueError("Shopping item name is required")
        if self.quantity is not None and self.quantity <= 0:
            raise ValueError("Shopping item quantity must be positive")
        if self.id is not None and self.id <= 0:
            raise ValueError("Shopping item ID must be positive")
        if self.ingredient_id is not None and self.ingredient_id <= 0:
            raise ValueError("Ingredient ID must be positive")


@dataclass
class ShoppingList:
    owner_id: int
    name: str
    items: tuple[ShoppingListItem, ...] = ()
    id: int | None = None
    created_at: datetime | None = None

    def __post_init__(self):
        self.validate()

    def validate(self):
        if self.owner_id <= 0:
            raise ValueError("Shopping-list owner is required")
        if not self.name.strip():
            raise ValueError("Shopping-list name is required")
        if self.id is not None and self.id <= 0:
            raise ValueError("Shopping-list ID must be positive")
        item_ids = [item.id for item in self.items if item.id is not None]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("Shopping-list item IDs must be unique")
        for item in self.items:
            item.validate()

    def set_item_checked(self, item_id: int, is_checked: bool):
        for item in self.items:
            if item.id == item_id:
                item.is_checked = is_checked
                return
        raise LookupError("Shopping-list item not found")
