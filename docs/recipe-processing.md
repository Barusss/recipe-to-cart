# Парсинг и обработка данных — этап 1

Модули не зависят от веб-фреймворка и базы данных. Python 3.10+; внешние пакеты не нужны.

## Контракт для Backend

- `parse_recipe_html(html, source_url)` → `Recipe` (название, ингредиенты, исходное число порций, ссылка).
- `parse_ingredient(line)` → `Ingredient` (название, количество, единица, примечание).
- `scale_ingredients(recipe, servings)` → список ингредиентов для указанного числа порций.
- `build_shopping_list([(recipe, servings), ...])` → объединенный список покупок.

Количество хранится как Fraction: при передаче через HTTP/API его нужно явно сериализовать (например, в строку). None означает неизвестное количество. Если число порций неизвестно, можно выбрать исходные количества (servings=None), но пересчет запрещен.

```python
from app.services.ingredients import parse_ingredient
from app.services.shopping import Recipe, build_shopping_list

first = Recipe("Блины", (parse_ingredient("200 г муки"),), 2)
second = Recipe("Пирог", (parse_ingredient("0,3 кг муки"),), 4)

for item in build_shopping_list([(first, 4), (second, 2)]):
    print(item.name, item.amount, item.unit)
# мука 550 г
```

## Парсинг

HTML-парсер извлекает Recipe из JSON-LD, включая @graph и массивы. Извлекаются название, исходные порции и ингредиенты. Если разметки нет или она неполна, выбрасывается RecipeParseError. Словарь названий и единиц небольшой и расширяемый; диапазоны, стаканы и неизвестные форматы сохраняются как исходный текст. Масса и объем не объединяются; ложки не переводятся в граммы. Автоматическая морфология не используется, чтобы не смешать разные продукты.

Загрузка HTML по URL — следующий этап: сначала выбрать и проверить конкретный источник, условия использования, robots.txt и фактическую разметку. В публичном API нельзя загружать произвольный URL: нужны разрешенные домены, защита от SSRF, ограничение перенаправлений, таймаут и размер ответа. До этого сетевой импорт не включен.

## Проверка

```bash
python -m unittest discover -s tests -v
docker compose -f compose.processing.yaml up --build --abort-on-container-exit --exit-code-from processing-tests
```

Docker-конфигурация относится только к тестам модулей, а не к готовому веб-приложению. Основные Dockerfile и compose.yaml будут согласованы после появления Backend и БД. Облачный деплой пока не выполняется.
