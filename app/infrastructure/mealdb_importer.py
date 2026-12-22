"""TheMealDB adapter implementing the recipe-import port."""
from app.application.errors import RecipeSourceNotFound, RecipeSourceUnavailable
from app.services.mealdb import import_meal
from app.services.mealdb_ru import localize_meal
from app.services.recipe_parser import RecipeParseError


class TheMealDBImporter:
    def import_by_id(self, meal_id: str):
        try:
            return localize_meal(import_meal(meal_id))
        except RecipeParseError as exc:
            if str(exc) == "Recipe not found":
                raise RecipeSourceNotFound(str(exc)) from exc
            raise RecipeSourceUnavailable(str(exc)) from exc
