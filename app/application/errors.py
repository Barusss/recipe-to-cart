class ResourceNotFound(LookupError):
    pass


class RecipeNotFound(ResourceNotFound):
    pass


class ShoppingListNotFound(ResourceNotFound):
    pass


class RecipePermissionDenied(PermissionError):
    pass


class InvalidShoppingRequest(ValueError):
    pass


class InvalidRecipeSelection(InvalidShoppingRequest):
    def __init__(self, selection_index: int, recipe_id: int):
        self.selection_index = selection_index
        self.recipe_id = recipe_id
        super().__init__("Selected recipe is not available.")


class RecipeSourceNotFound(ResourceNotFound):
    pass


class RecipeSourceUnavailable(Exception):
    pass
