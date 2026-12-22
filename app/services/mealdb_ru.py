"""Reviewed Russian vocabulary for importing TheMealDB shopping data.

Untranslated values are rejected, not silently saved in a Russian catalog.
The raw English adapter remains available for diagnostics.
"""
from dataclasses import replace

from app.domain.ingredients import clean, normalize_name
from app.services.recipe_parser import RecipeParseError


TITLES = {
    "teriyaki chicken casserole": "Курица терияки с рисом и овощами",
    "spicy arrabiata penne": "Пенне с острым соусом аррабьята",
}

PRODUCTS = {
    "soy sauce": "соевый соус",
    "water": "вода",
    "brown sugar": "коричневый сахар",
    "ground ginger": "молотый имбирь",
    "minced garlic": "измельченный чеснок",
    "cornstarch": "кукурузный крахмал",
    "chicken breasts": "куриная грудка",
    "stir-fry vegetables": "овощная смесь для жарки",
    "brown rice": "бурый рис",
    "penne rigate": "пенне ригате",
    "olive oil": "оливковое масло",
    "garlic": "чеснок",
    "chopped tomatoes": "нарезанные помидоры",
    "red chilli flakes": "хлопья красного перца чили",
    "italian seasoning": "итальянские травы",
    "basil": "базилик",
    "parmigiano-reggiano": "пармезан",
    "flour": "мука",
    "salt": "соль",
    "eggs": "яйцо",
    "milk": "молоко",
    "butter": "сливочное масло",
}

NOTES = {
    "": "",
    "to taste": "по вкусу",
    "sprinkling": "немного, для посыпки",
    "1 tin": "1 банка, масса не указана",
    "1 (12 oz.)": "1 упаковка (12 унций)",
    "количество не указано": "Количество не указано",
}


def localize_meal(recipe):
    """Translate reviewed fields atomically; preserve exact numeric amounts."""
    try:
        title = TITLES[clean(recipe.title)]
        ingredients = tuple(
            replace(
                item,
                name=normalize_name(PRODUCTS[clean(item.name)]),
                unit="чашка" if item.unit == "cup" else item.unit,
                note=NOTES[clean(item.note)],
            )
            for item in recipe.ingredients
        )
    except KeyError as error:
        raise RecipeParseError(
            "Для этого рецепта TheMealDB пока нет полного русского перевода. "
            "Выберите русскоязычный источник."
        ) from error
    return replace(recipe, title=title, ingredients=ingredients)
