"""Adapter from reviewed Russian source parsers to the recipe import port."""
from app.application.errors import RecipeSourceNotFound, RecipeSourceUnavailable
from app.services.recipe_parser import RecipeParseError
from app.services.source_http import SourceMissing
from app.services.gustivela import import_gustivela
from app.services.racion import import_racion


class RussianSourceImporter:
    def __init__(self, source):
        self.importer = {"gustivela": import_gustivela, "racion": import_racion}[source]

    def import_by_id(self, key):
        try:
            return self.importer(key)
        except SourceMissing as exc:
            raise RecipeSourceNotFound(str(exc)) from exc
        except RecipeParseError as exc:
            raise RecipeSourceUnavailable(str(exc)) from exc
