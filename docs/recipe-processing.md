# Парсинг и обработка данных — этапы 1 и 2

Доменная обработка в `app/domain/` не зависит от веб-фреймворка и базы данных. Python 3.10+; основные алгоритмы используют стандартную библиотеку, HTML-адаптеры в `app/services/` используют BeautifulSoup4 при необходимости.

## Контракт для серверной части

- `app.services.recipe_parser.parse_recipe_html(html, source_url)` → `RecipeForShopping` (название, ингредиенты, исходное число порций, ссылка).
- `app.domain.ingredients.parse_ingredient(line)` → доменный `Ingredient` (название, количество, единица, примечание).
- `app.domain.shopping.scale_ingredients(recipe, servings)` → список ингредиентов для указанного числа порций.
- `app.domain.shopping.build_shopping_list([(recipe, servings), ...])` → объединённый список покупок.

Количество хранится как дробное число типа `Fraction`: при передаче через HTTP/API его нужно явно сериализовать, например в строку. Значение `None` означает неизвестное количество. Если число порций неизвестно, можно использовать исходные количества (`servings=None`), но пересчёт порций невозможен.

```python
from app.domain.ingredients import parse_ingredient
from app.domain.shopping import RecipeForShopping, build_shopping_list

first = RecipeForShopping("Блины", (parse_ingredient("200 г муки"),), 2)
second = RecipeForShopping("Пирог", (parse_ingredient("0,3 кг муки"),), 4)

for item in build_shopping_list([(first, 4), (second, 2)]):
    print(item.name, item.amount, item.unit)
# мука 550 г
```

## Парсинг

HTML-парсер извлекает рецепт из JSON-LD, включая `@graph` и массивы. Он извлекает название, исходное число порций и ингредиенты. Если разметки нет или она неполная, возникает `RecipeParseError`. Словарь названий и единиц пока небольшой, но расширяемый; диапазоны, стаканы и неизвестные форматы сохраняются как исходный текст. Масса и объём не объединяются; ложки не переводятся в граммы. Автоматическая морфология не используется, чтобы не смешивать разные продукты.

Загрузка HTML по URL — следующий этап: сначала нужно выбрать источник, проверить условия его использования, `robots.txt` и фактическую разметку. Публичный API не должен загружать произвольные URL: необходимы список разрешённых доменов, защита от SSRF, ограничение перенаправлений, таймаут и максимальный размер ответа. Загрузка HTML по произвольной ссылке пока не реализована. Для сетевого импорта добавлен отдельный адаптер официального API.

## Импорт из TheMealDB

Официальная документация API: https://www.themealdb.com/docs_api_guide.php. Условия использования: https://www.themealdb.com/terms_of_use.php. Для учебной разработки используется тестовый ключ `1`. Перед публичным развёртыванием нужно проверить условия использования и получить подходящий ключ.

```python
from app.services.mealdb import import_meal
from app.domain.shopping import build_shopping_list

recipe = import_meal("52772")
print(recipe.title)

for item in build_shopping_list([(recipe, None)]):
    print(item.name, item.amount, item.unit, item.note)
```

`import_meal` выполняет запрос к одному фиксированному адресу API с таймаутом и ограничением размера ответа. `parse_meal_response` преобразует JSON в `RecipeForShopping` — DTO для импорта и расчёта, а не Django ORM-модель или агрегат рецепта. Ингредиенты API на английском, перевод не выполняется. Чашки сохраняются как cup, без пересчёта в миллилитры. Сложные количества сохраняются в note. Число порций в API не указано, поэтому импорт использует servings=None и исходные количества до ручного указания порций.

В тестах импорта используются подмены (моки), поэтому реальные HTTP-запросы не выполняются.

## Экспериментальный импорт Викиучебника

См. [пилот внешних источников](source-pilot.md). Адаптер работает с одним списком ингредиентов; живая проверка одной страницы прошла в GitHub Actions. Публичный API пока не подключён: нужна более широкая проверка и согласование атрибуции.

## Проверка

```bash
python -m pip install -r requirements-processing.txt
python -m unittest discover -s tests -v
docker compose -f compose.processing.yaml up --build --abort-on-container-exit --exit-code-from processing-tests
```

Docker-конфигурация относится только к тестам модулей, а не к готовому веб-приложению. Основные `Dockerfile` и `compose.yaml` будут подготовлены после настройки серверной части и базы данных. Облачное развёртывание пока не выполняется.
