"""HTTP smoke test for a fresh, disposable local Compose database."""
import argparse
import json
from decimal import Decimal
from http.cookiejar import CookieJar
from urllib.request import HTTPCookieProcessor, Request, build_opener


BASE_URL = "http://127.0.0.1:8000"
CREDENTIALS = {
    "username": "container-smoke-cook",
    "password": "Smoke-Only-Pass-8w4kT1",
}
LIST_NAME = "Container smoke list"


def request(client, path, status=200, data=None, csrf=None, method=None, timeout=15):
    headers = {"Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    if csrf is not None:
        headers["X-CSRFToken"] = csrf
    req = Request(BASE_URL + path, data=body, headers=headers, method=method)
    with client.open(req, timeout=timeout) as response:
        if response.status != status:
            raise RuntimeError(f"{path}: HTTP {response.status}, expected {status}")
        raw = response.read()
        if response.headers.get_content_type() == "application/json":
            return json.loads(raw)
        return raw.decode("utf-8")


def csrf_token(client):
    return request(client, "/api/v1/auth/csrf/")["csrfToken"]


def check_pages(client):
    assert request(client, "/healthz/") == {"status": "ok"}
    assert "RecipeToCart" in request(client, "/")
    assert "Блины на молоке" in request(client, "/recipes/")
    assert request(client, "/static/css/app.css").strip()
    assert request(client, "/static/js/recipe_form.js").strip()


def create_data(client):
    user = request(
        client, "/api/v1/auth/register/", 201, CREDENTIALS, csrf_token(client)
    )
    assert user["username"] == CREDENTIALS["username"]
    ids = []
    for index, quantity, servings in ((1, "200", 2), (2, "300", 4)):
        recipe = request(client, "/api/v1/recipes/", 201, {
            "title": f"Container smoke recipe {index}",
            "servings": servings,
            "ingredients": [{"name": "мука", "quantity": quantity, "unit": "г"}],
        }, csrf_token(client))
        ids.append(recipe["id"])
    shopping = request(client, "/api/v1/shopping-lists/", 201, {
        "name": LIST_NAME,
        "recipes": [
            {"recipe_id": ids[0], "servings": 4},
            {"recipe_id": ids[1], "servings": 2},
        ],
    }, csrf_token(client))
    check_list(shopping)


def check_list(shopping):
    assert len(shopping["items"]) == 1
    item = shopping["items"][0]
    assert item["name"] == "мука" and item["unit"] == "г"
    assert Decimal(item["quantity"]) == Decimal(550)


def verify_data(client):
    request(client, "/api/v1/auth/login/", 200, CREDENTIALS, csrf_token(client))
    user = request(client, "/api/v1/auth/me/")
    assert user["username"] == CREDENTIALS["username"]
    lists = request(client, "/api/v1/shopping-lists/")
    shopping = next(item for item in lists if item["name"] == LIST_NAME)
    check_list(request(client, f"/api/v1/shopping-lists/{shopping['id']}/"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    client = build_opener(HTTPCookieProcessor(CookieJar()))
    check_pages(client)
    if args.verify:
        verify_data(client)
        print("PASS: persisted account and shopping list after recreation")
    else:
        create_data(client)
        print("PASS: pages, static assets, registration, recipe creation, 550 g total")


if __name__ == "__main__":
    main()
