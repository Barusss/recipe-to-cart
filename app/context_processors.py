from .selection import selection_count as _selection_count


def selection_count(request):
    return {"selection_count": _selection_count(request)}
