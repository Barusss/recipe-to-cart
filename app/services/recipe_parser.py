"""Extract schema.org Recipe JSON-LD from downloaded HTML."""
import json
import re
from html.parser import HTMLParser

from app.domain.ingredients import parse_ingredient
from app.domain.shopping import RecipeForShopping


class RecipeParseError(ValueError):
    pass


class JsonLdParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            if (dict(attrs).get("type") or "").lower() == "application/ld+json":
                self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.current is not None:
            self.scripts.append("".join(self.current))
            self.current = None


def recipe_nodes(value):
    if isinstance(value, list):
        for entry in value:
            yield from recipe_nodes(entry)
    elif isinstance(value, dict):
        types = value.get("@type", [])
        if isinstance(types, str):
            types = [types]
        if isinstance(types, list) and any(
            kind in ("Recipe", "https://schema.org/Recipe", "http://schema.org/Recipe")
            for kind in types
        ):
            yield value
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from recipe_nodes(child)


def parse_servings(value) -> int | None:
    if isinstance(value, list):
        values = [parse_servings(entry) for entry in value]
        if values and values[0] is not None and all(
            entry == values[0] for entry in values
        ):
            return values[0]
        return None
    if isinstance(value, bool):
        return None
    match = re.fullmatch(r"\s*(\d+)(?:\s+(?:порци[яий]|порций|servings?|persons?))?\s*",
                         str(value), re.IGNORECASE)
    if match:
        number = int(match[1])
        if number > 0:
            return number
    return None


def instruction_lines(value):
    """Extract plain text only from schema.org instruction nodes."""
    if isinstance(value, str):
        if value.strip():
            yield value.strip()
    elif isinstance(value, list):
        for item in value:
            yield from instruction_lines(item)
    elif isinstance(value, dict):
        yield from instruction_lines(value.get("text") or value.get("itemListElement"))


def parse_recipe_html(html: str, source_url: str = "", *, include_instructions=False) -> RecipeForShopping:
    parser = JsonLdParser()
    parser.feed(html)
    parser.close()
    recipes = []
    for script in parser.scripts:
        try:
            data = json.loads(script)
        except (ValueError, RecursionError):
            continue
        for node in recipe_nodes(data):
            title = node.get("name")
            lines = node.get("recipeIngredient")
            if not isinstance(title, str) or not title.strip():
                continue
            if not isinstance(lines, list) or not lines:
                continue
            if not all(isinstance(line, str) and line.strip() for line in lines):
                continue
            recipe = RecipeForShopping(
                title.strip(),
                tuple(parse_ingredient(line) for line in lines),
                parse_servings(node.get("recipeYield")),
                source_url,
                "\n".join(instruction_lines(node.get("recipeInstructions"))) if include_instructions else "",
            )
            if recipe not in recipes:
                recipes.append(recipe)
            if len(recipes) > 1:
                raise RecipeParseError("Multiple different recipes in JSON-LD")
    if recipes:
        return recipes[0]
    raise RecipeParseError("No complete Recipe JSON-LD found")
