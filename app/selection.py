SESSION_KEY = "shopping_selection"
MAX_SELECTION_ITEMS = 50


def get_selection(request):
    raw = request.session.get(SESSION_KEY, [])
    if not isinstance(raw, list):
        return []
    items = []
    seen = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        recipe_id = entry.get("recipe_id")
        servings = entry.get("servings")
        if (
            not isinstance(recipe_id, int)
            or isinstance(recipe_id, bool)
            or recipe_id <= 0
            or recipe_id in seen
        ):
            continue
        if (
            servings is not None
            and (
                not isinstance(servings, int)
                or isinstance(servings, bool)
                or servings <= 0
            )
        ):
            servings = None
        items.append({"recipe_id": recipe_id, "servings": servings})
        seen.add(recipe_id)
    return items


def save_selection(request, items):
    request.session[SESSION_KEY] = [
        {
            "recipe_id": item["recipe_id"],
            "servings": item.get("servings"),
        }
        for item in items
    ]
    request.session.modified = True


def selection_count(request):
    return len(get_selection(request))


def selection_ids(request):
    return {item["recipe_id"] for item in get_selection(request)}


def add_to_selection(request, recipe):
    items = get_selection(request)
    if any(item["recipe_id"] == recipe.id for item in items):
        return False
    if len(items) >= MAX_SELECTION_ITEMS:
        raise ValueError(
            f"В выборе может быть не более {MAX_SELECTION_ITEMS} блюд."
        )
    items.append(
        {
            "recipe_id": recipe.id,
            "servings": recipe.servings,
        }
    )
    save_selection(request, items)
    return True


def remove_from_selection(request, recipe_id):
    items = get_selection(request)
    remaining = [
        item for item in items if item["recipe_id"] != recipe_id
    ]
    if len(remaining) == len(items):
        return False
    save_selection(request, remaining)
    return True


def set_selection_servings(request, recipe_id, servings):
    items = get_selection(request)
    for item in items:
        if item["recipe_id"] == recipe_id:
            item["servings"] = servings
            save_selection(request, items)
            return True
    return False
