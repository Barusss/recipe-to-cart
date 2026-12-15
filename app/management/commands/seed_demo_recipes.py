from fractions import Fraction

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from app.domain.recipes import RecipeIngredient
from app.infrastructure.composition import recipe_use_cases


DEMO_USERNAME = "recipe-demo"

SAMPLE_RECIPES = (
    {
        "title": "Блины на молоке",
        "description": (
            "Тонкие домашние блины на молоке — подходят для завтрака "
            "или для начинки."
        ),
        "instructions": (
            "Просейте муку, добавьте сахар и соль. Взбейте яйца с молоком, "
            "соедините с мукой и маслом. Жарьте тонкие блины на разогретой "
            "сковороде с двух сторон."
        ),
        "servings": 4,
        "ingredients": (
            ("мука", 200, "г", ""),
            ("молоко", 500, "мл", ""),
            ("яйца", 2, "шт", ""),
            ("сахар", 1, "ст. л.", ""),
            ("соль", None, "", "по вкусу"),
            ("растительное масло", 1, "ст. л.", ""),
        ),
    },
    {
        "title": "Борщ с говядиной",
        "description": (
            "Насыщенный борщ на говяжьем бульоне с овощами и томатной пастой."
        ),
        "instructions": (
            "Сварите бульон из говядины. Свёклу, морковь и лук обжарьте "
            "с томатной пастой. Добавьте в бульон картофель и капусту, "
            "затем зажарку и варите до готовности."
        ),
        "servings": 6,
        "ingredients": (
            ("говядина", 500, "г", ""),
            ("свёкла", 2, "шт", ""),
            ("картофель", 4, "шт", ""),
            ("капуста", 300, "г", ""),
            ("морковь", 1, "шт", ""),
            ("лук", 1, "шт", ""),
            ("томатная паста", 2, "ст. л.", ""),
            ("соль", None, "", "по вкусу"),
        ),
    },
    {
        "title": "Куриный суп с лапшой",
        "description": (
            "Лёгкий домашний суп с курицей, овощами и тонкой лапшой."
        ),
        "instructions": (
            "Отварите курицу до готовности и выньте из бульона. Добавьте "
            "нарезанный картофель, морковь и лук, варите 15 минут. "
            "Всыпьте лапшу, верните мясо в кастрюлю и доведите суп до готовности."
        ),
        "servings": 4,
        "ingredients": (
            ("курица", 400, "г", ""),
            ("картофель", 3, "шт", ""),
            ("морковь", 1, "шт", ""),
            ("лук", 1, "шт", ""),
            ("лапша", 100, "г", ""),
            ("зелень", None, "", "по вкусу"),
        ),
    },
    {
        "title": "Салат оливье с колбасой",
        "description": (
            "Классический праздничный салат с картофелем, колбасой, "
            "горошком и майонезом."
        ),
        "instructions": (
            "Отварите картофель, морковь и яйца, остудите и нарежьте "
            "небольшими кубиками. Добавьте нарезанную колбасу, огурцы и "
            "горошек, заправьте майонезом и перемешайте."
        ),
        "servings": 6,
        "ingredients": (
            ("картофель", 4, "шт", ""),
            ("морковь", 2, "шт", ""),
            ("яйца", 4, "шт", ""),
            ("колбаса варёная", 300, "г", ""),
            ("горошек зелёный", 200, "г", ""),
            ("огурцы солёные", 3, "шт", ""),
            ("майонез", 150, "г", ""),
        ),
    },
    {
        "title": "Сырники из творога",
        "description": (
            "Мягкие сырники с румяной корочкой — быстрый завтрак к чаю "
            "или сметане."
        ),
        "instructions": (
            "Разомните творог с яйцом, сахаром и солью. Добавьте муку и "
            "замесите мягкое тесто. Сформируйте сырники и обжарьте их на "
            "разогретой сковороде с маслом до золотистой корочки."
        ),
        "servings": 3,
        "ingredients": (
            ("творог", 400, "г", ""),
            ("яйцо", 1, "шт", ""),
            ("мука", 100, "г", ""),
            ("сахар", 2, "ст. л.", ""),
            ("соль", None, "", "щепотка"),
            ("растительное масло", 2, "ст. л.", ""),
        ),
    },
    {
        "title": "Овощное рагу",
        "description": (
            "Летнее рагу из сезонных овощей, приготовленное в одной кастрюле."
        ),
        "instructions": (
            "Нарежьте все овощи крупными кубиками. Обжарьте лук с морковью, "
            "добавьте картофель, кабачок, баклажан и перец. Через 10 минут "
            "положите помидоры, посолите и тушите до мягкости овощей."
        ),
        "servings": 4,
        "ingredients": (
            ("картофель", 500, "г", ""),
            ("кабачок", 2, "шт", ""),
            ("баклажан", 1, "шт", ""),
            ("помидоры", 3, "шт", ""),
            ("морковь", 1, "шт", ""),
            ("лук", 1, "шт", ""),
            ("болгарский перец", 2, "шт", ""),
            ("растительное масло", 3, "ст. л.", ""),
            ("соль", None, "", "по вкусу"),
        ),
    },
    {
        "title": "Шарлотка с яблоками",
        "description": (
            "Простой яблочный пирог на бисквитном тесте для домашнего чаепития."
        ),
        "instructions": (
            "Взбейте яйца с сахаром и солью до пышной пены. Аккуратно "
            "вмешайте муку с разрыхлителем. Выложите нарезанные яблоки в "
            "форму, залейте тестом и выпекайте около 40 минут при 180 °C."
        ),
        "servings": 6,
        "ingredients": (
            ("яблоки", 4, "шт", ""),
            ("яйца", 4, "шт", ""),
            ("сахар", 180, "г", ""),
            ("мука", 180, "г", ""),
            ("разрыхлитель", 1, "ч. л.", ""),
            ("соль", None, "", "щепотка"),
        ),
    },
)


class Command(BaseCommand):
    help = "Создаёт 7 демонстрационных опубликованных рецептов."

    def handle(self, *args, **options):
        user_model = get_user_model()
        use_cases = recipe_use_cases()
        created_count = 0

        with transaction.atomic():
            owner, owner_created = user_model.objects.get_or_create(
                username=DEMO_USERNAME
            )
            if owner_created:
                owner.set_unusable_password()
                owner.save(update_fields=["password"])

            existing_titles = {
                recipe.title
                for recipe in use_cases.list_visible(owner.id)
            }
            for sample in SAMPLE_RECIPES:
                if sample["title"] in existing_titles:
                    continue
                use_cases.create(
                    owner_id=owner.id,
                    attributes={
                        "title": sample["title"],
                        "description": sample["description"],
                        "instructions": sample["instructions"],
                        "servings": sample["servings"],
                        "source_url": "",
                        "is_published": True,
                        "ingredients": tuple(
                            RecipeIngredient(
                                source_name=name,
                                quantity=(
                                    Fraction(quantity)
                                    if quantity is not None
                                    else None
                                ),
                                unit=unit,
                                note=note,
                                ingredient_name=name,
                            )
                            for name, quantity, unit, note in sample["ingredients"]
                        ),
                    },
                )
                created_count += 1

        skipped_count = len(SAMPLE_RECIPES) - created_count
        self.stdout.write(
            self.style.SUCCESS(
                "Демо-рецепты: добавлено "
                f"{created_count}, уже существовало {skipped_count}."
            )
        )
