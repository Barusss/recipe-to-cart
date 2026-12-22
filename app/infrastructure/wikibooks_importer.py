"""Russian Wikimedia recipe source adapter."""
from app.application.errors import RecipeSourceNotFound, RecipeSourceUnavailable
from app.services.recipe_parser import RecipeParseError
from app.services.wikibooks import import_wikibooks


class WikibooksImporter:
    def __init__(self, variant=""):
        self.variant = variant

    def import_by_id(self, title):
        try:
            return import_wikibooks(title, self.variant)
        except RecipeParseError as exc:
            if str(exc) in ("Рецепт не найден", "Вариант рецепта не найден"):
                raise RecipeSourceNotFound(str(exc)) from exc
            raise RecipeSourceUnavailable(str(exc)) from exc
