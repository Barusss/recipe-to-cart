"""Populate the public catalog from the open UniTools dataset."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from app.domain.recipes import RecipeIngredient
from app.infrastructure.composition import recipe_use_cases
from app.models import Recipe
from app.services.recipe_parser import RecipeParseError
from app.services.russian_structured import read_json
from app.services.unitools import ATTRIBUTION, load_unitools, parse_unitools

USERNAME = "unitools-catalog"


class Command(BaseCommand):
    help = "Добавить русские рецепты UniTools (CC BY-SA 4.0), без фотографий."

    def add_arguments(self, parser):
        parser.add_argument("--file", help="Локальный официальный файл JSON вместо загрузки")
        parser.add_argument("--limit", type=int, help="Ограничить число рецептов для демо")

    def handle(self, *args, **options):
        limit = options["limit"]
        if limit is not None and limit <= 0:
            raise CommandError("--limit должен быть положительным")
        try:
            if options["file"]:
                with open(options["file"], "rb") as stream:
                    raw = stream.read(5_000_001)
                if len(raw) > 5_000_000:
                    raise CommandError("Файл слишком большой")
                recipes = parse_unitools(read_json(raw))
            else:
                recipes = load_unitools()
        except (OSError, RecipeParseError) as exc:
            raise CommandError(str(exc)) from exc
        selected = list(recipes.values())[:limit]
        with transaction.atomic():
            owner, created = get_user_model().objects.get_or_create(username=USERNAME)
            if created:
                owner.set_unusable_password()
                owner.save(update_fields=["password"])
            elif owner.has_usable_password():
                raise CommandError("Имя владельца каталога уже занято")
            existing = set(Recipe.objects.filter(owner=owner).values_list("source_url", flat=True))
            use_cases = recipe_use_cases()
            count = 0
            for recipe in selected:
                if recipe.source_url in existing:
                    continue
                use_cases.create(owner.id, {
                    "title": recipe.title, "description": ATTRIBUTION, "instructions": recipe.instructions,
                    "servings": recipe.servings, "source_url": recipe.source_url, "is_published": True,
                    "ingredients": tuple(RecipeIngredient(
                        source_name=i.name, ingredient_name=i.name, quantity=i.amount, unit=i.unit, note=i.note,
                    ) for i in recipe.ingredients),
                })
                count += 1
        self.stdout.write(self.style.SUCCESS(f"UniTools: добавлено {count}, пропущено {len(selected) - count}."))
