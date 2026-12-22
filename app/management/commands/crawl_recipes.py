"""Import open catalog recipes incrementally into the public database."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import DataError, transaction

from app.domain.recipes import RecipeIngredient
from app.infrastructure.composition import recipe_use_cases
from app.models import Recipe
from app.services.catalog_crawl import (
    GUSTIVELA_ATTRIBUTION, WIKI_ATTRIBUTION, RateLimit,
    discover_gustivela, discover_wikibooks, scrape_gustivela, scrape_wikibooks,
)
from app.services.recipe_parser import RecipeParseError
from app.services.source_http import SourceAccessError, SourceMissing

SOURCES = {
    "gustivela": (discover_gustivela, scrape_gustivela, GUSTIVELA_ATTRIBUTION),
    "wikibooks": (discover_wikibooks, scrape_wikibooks, WIKI_ATTRIBUTION),
}


class Command(BaseCommand):
    help = "Обход открытых русскоязычных каталогов; сохранение после каждого рецепта."

    def add_arguments(self, parser):
        parser.add_argument("source", choices=tuple(SOURCES))
        parser.add_argument("--limit", type=int, default=50, help="Максимум новых попыток за запуск")
        parser.add_argument("--offset", type=int, default=0, help="Начальный индекс каталога (с нуля)")
        parser.add_argument("--discover-only", action="store_true")

    def handle(self, *args, **opts):
        source = opts["source"]
        limit, offset = opts["limit"], opts["offset"]
        if not 1 <= limit <= 5000 or offset < 0:
            raise CommandError("limit: 1–5000; offset: неотрицательное число")
        discover, scrape, attribution = SOURCES[source]
        rate = RateLimit()
        try:
            keys = discover(rate)
        except RecipeParseError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"{source}: обнаружено {len(keys)} карточек")
        if opts["discover_only"]:
            return
        owner, created = get_user_model().objects.get_or_create(username=f"{source}-catalog")
        if created:
            owner.set_unusable_password()
            owner.save(update_fields=["password"])
        elif owner.has_usable_password():
            raise CommandError("Имя служебного пользователя занято")
        use_cases = recipe_use_cases()
        # Stable catalog identity in description; source_url preserves attribution.
        prefix = attribution + "\nКлюч каталога: "
        existing = set(Recipe.objects.filter(owner=owner, description__startswith=prefix)
                       .values_list("description", flat=True))
        attempted = added = skipped = rejected = 0
        next_offset = offset
        for index, key in enumerate(keys[offset:], offset):
            if attempted >= limit:
                break
            description = prefix + key
            if description in existing:
                skipped += 1
                next_offset = index + 1
                continue
            attempted += 1
            try:
                recipe = scrape(key, rate)
                if (len(recipe.title) > 200 or len(recipe.source_url) > 200
                    or (recipe.servings is not None and recipe.servings > 32767)
                    or any(len(i.name) > 200 or len(i.note) > 200 or len(i.unit) > 32
                           for i in recipe.ingredients)):
                    raise RecipeParseError("Поля рецепта превышают ограничения БД")
                with transaction.atomic():
                    get_user_model().objects.select_for_update().get(pk=owner.pk)
                    if Recipe.objects.filter(owner=owner, description=description).exists() or (
                        Recipe.objects.filter(owner=owner, source_url=recipe.source_url).exists()
                    ):
                        skipped += 1
                    else:
                        use_cases.create(owner.id, {
                            "title": recipe.title, "description": description,
                            "instructions": recipe.instructions, "servings": recipe.servings,
                            "source_url": recipe.source_url, "is_published": True,
                            "ingredients": tuple(RecipeIngredient(
                                source_name=i.name, ingredient_name=i.name,
                                quantity=i.amount, unit=i.unit, note=i.note,
                            ) for i in recipe.ingredients),
                        })
                        added += 1
                existing.add(description)
            except SourceAccessError as exc:
                # Do not keep hitting a source that is blocking or throttling us.
                raise CommandError(f"Остановлено на offset={index}; добавлено={added}: {exc}") from exc
            except (SourceMissing, RecipeParseError, ValueError, DataError) as exc:
                rejected += 1
                self.stderr.write(f"Пропущено {index} {key}: {exc}")
            next_offset = index + 1
            if attempted % 10 == 0:
                self.stdout.write(f"offset={next_offset}; добавлено={added}; отклонено={rejected}")
        self.stdout.write(self.style.SUCCESS(
            f"{source}: добавлено={added}; уже есть={skipped}; отклонено={rejected}; "
            f"следующий offset={next_offset}/{len(keys)}"
        ))
        if attempted and not added and not skipped:
            raise CommandError("Ни один рецепт не импортирован")
