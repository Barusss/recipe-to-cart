"""Live Selenium -> Django API -> PostgreSQL -> shopping list smoke test."""
import argparse
from decimal import Decimal
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, build_opener

from scripts.check_container import request, csrf_token

CREDENTIALS = {
    "username": "browser-smoke-cook",
    "password": "Browser-Smoke-Pass-2hT4",
}
SLUG = "salata-proaspata-de-spanac-cu-mere-crocante-si-nuci"
URL = f"https://gustivela.com/ru/recipes/{SLUG}/"
LIST_NAME = "Selenium smoke list"


def check_recipe(recipe):
    assert recipe["source_url"] == URL
    assert recipe["servings"] == 4
    assert recipe["instructions"] and not recipe["is_published"]
    assert "CC0" in recipe["description"]
    assert len(recipe["ingredients"]) == 6
    spinach = next(item for item in recipe["ingredients"] if "шпинат" in item["name"].lower())
    assert spinach["unit"] == "г" and Decimal(spinach["quantity"]) == 250


def check_list(shopping):
    spinach = next(item for item in shopping["items"] if "шпинат" in item["name"].lower())
    assert spinach["unit"] == "г" and Decimal(spinach["quantity"]) == 500


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    if args.verify:
        request(client, "/api/v1/auth/login/", 200, CREDENTIALS, csrf_token(client))
        recipes = request(client, "/api/v1/recipes/")
        recipe = next(recipe for recipe in recipes if recipe["source_url"] == URL)
        check_recipe(request(client, f"/api/v1/recipes/{recipe['id']}/"))
        lists = request(client, "/api/v1/shopping-lists/")
        shopping = next(item for item in lists if item["name"] == LIST_NAME)
        check_list(request(client, f"/api/v1/shopping-lists/{shopping['id']}/"))
        print("PASS: Selenium recipe and 500 g shopping quantity persisted after recreation")
        return

    request(client, "/api/v1/auth/register/", 201, CREDENTIALS, csrf_token(client))
    recipe = request(client, "/api/v1/recipes/import/", 201, {
        "source": "gustivela", "source_id": SLUG,
    }, csrf_token(client), timeout=125)
    check_recipe(recipe)
    check_recipe(request(client, f"/api/v1/recipes/{recipe['id']}/"))
    shopping = request(client, "/api/v1/shopping-lists/", 201, {
        "name": LIST_NAME, "recipes": [{"recipe_id": recipe["id"], "servings": 8}],
    }, csrf_token(client))
    check_list(shopping)
    print(f"PASS: Selenium import {recipe['title']}; 4 -> 8 servings; spinach 250 -> 500 g")


if __name__ == "__main__":
    main()
