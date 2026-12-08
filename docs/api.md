# REST API v1

Base path: `/api/v1`. Requests and responses use JSON. Recipe and shopping-list endpoints use Django session authentication; there are no bearer tokens.

## Session and CSRF

1. Call `GET /api/v1/auth/csrf/` and keep the `csrftoken` cookie and returned `csrfToken`.
2. Send the cookie and `X-CSRFToken: <csrfToken>` on every `POST`, `PUT`, `PATCH`, and `DELETE`.
3. Registration and login set the `sessionid` cookie. Send it with subsequent requests.

## Authentication

| Method | Path | Access | Result |
| --- | --- | --- | --- |
| GET | `/auth/csrf/` | Public | CSRF token and cookie |
| POST | `/auth/register/` | Public | Creates an account and starts a session (`201`) |
| POST | `/auth/login/` | Public | Starts a session (`200`) |
| POST | `/auth/logout/` | Authenticated | Ends the session (`204`) |
| GET | `/auth/me/` | Authenticated | Current user |

Register and login request:

```json
{"username": "cook", "password": "a-long-password"}
```

User response:

```json
{"id": 12, "username": "cook"}
```

Invalid credentials or input return `400`; unauthenticated access to a protected endpoint returns `403` with session authentication.

## Recipes

| Method | Path | Access |
| --- | --- | --- |
| GET | `/recipes/` | Public recipes; authenticated users also see their own drafts |
| POST | `/recipes/` | Authenticated |
| POST | `/recipes/import/` | Authenticated; imports by TheMealDB ID |
| GET | `/recipes/{id}/` | Published recipes or the owner's recipes |
| PATCH | `/recipes/{id}/` | Owner only |
| DELETE | `/recipes/{id}/` | Owner only (`204`) |

`GET /recipes/?q=pancake` searches title and description. The response is an array; pagination is not currently enabled.

Create/update request:

```json
{
  "title": "Блины",
  "description": "",
  "instructions": "Смешать и пожарить.",
  "servings": 4,
  "source_url": "",
  "is_published": false,
  "ingredients": [
    {"name": "мука", "quantity": "200", "unit": "г", "note": ""},
    {"name": "соль", "quantity": null, "unit": "", "note": "по вкусу"}
  ]
}
```

`title` and `servings` are required on create. `servings` must be a positive integer or `null` when unknown; `instructions` may be empty. Imported recipes have unknown `servings` (`null`). `ingredients` may be omitted. Each ingredient needs a `name`; `quantity` is a positive decimal string or `null` for an unknown amount. `unit` and `note` are optional. The response includes `id`, `owner`, timestamps and `ingredient_name` for each ingredient. On update, omitting `ingredients` leaves them unchanged; including it replaces the recipe's ingredient rows.

Import a recipe by its TheMealDB ID (arbitrary URLs are not accepted):

```json
{"meal_id": "52772"}
```

The imported recipe is saved as a private draft. A missing source recipe returns `404`; provider or parsing failures return `502`.

Private recipes owned by another user are returned as `404`.

## Shopping lists

| Method | Path | Access |
| --- | --- | --- |
| GET | `/shopping-lists/` | Authenticated; own lists only |
| POST | `/shopping-lists/` | Authenticated |
| GET | `/shopping-lists/{id}/` | Owner only |
| DELETE | `/shopping-lists/{id}/` | Owner only (`204`) |
| PATCH | `/shopping-lists/{id}/items/{item_id}/` | Owner only; checks/unchecks an item |

Create a list from recipes:

```json
{
  "name": "На выходные",
  "recipes": [
    {"recipe_id": 12, "servings": 4},
    {"recipe_id": 18}
  ]
}
```

`recipes` must contain at least one visible recipe. `servings` is optional; when omitted or `null`, the recipe's original quantities are used. The response contains a saved snapshot of the calculated items. Only matching normalized product names with the same unit are combined. Unknown quantities and notes are retained separately. Calculated quantities are stored to three decimal places, rounded half-up; values below the supported precision or outside the model's range return `400`.

Check or uncheck an item:

```json
{"is_checked": true}
```

The list item response contains `id`, `name`, `ingredient_name`, `quantity`, `unit`, `note`, and `is_checked`. Quantity is serialized as a decimal string or `null`.

## Errors

Validation errors return `400` with field names and messages, for example:

```json
{"servings": ["Ensure this value is greater than or equal to 1."]}
```

Missing resources and resources not visible to the caller return `404`. Requests without an authenticated session to protected endpoints return `403`.
