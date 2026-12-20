from apps.core.errors import ValidationFailedError

from . import selectors
from .models import SavedFilter
from .query import parse


def _name(name) -> str:
    name = (name or "").strip()
    if not name or len(name) > 80:
        raise ValidationFailedError("Name must be 1-80 characters")
    return name


def create_filter(user, *, name, query, color="#f59e0b", is_favorite=False) -> SavedFilter:
    parse(query)  # FilterSyntaxError (a ValidationFailedError) when invalid
    return SavedFilter.objects.create(user=user, name=_name(name), query=query, color=color,
                                      is_favorite=is_favorite)


def update_filter(user, filter_id, **fields) -> SavedFilter:
    obj = selectors.get_filter(user, filter_id)
    unknown = set(fields) - {"name", "query", "color", "is_favorite"}
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    if "query" in fields:
        parse(fields["query"])
        obj.query = fields["query"]
    if "name" in fields:
        obj.name = _name(fields["name"])
    for k in ("color", "is_favorite"):
        if k in fields:
            setattr(obj, k, fields[k])
    obj.save()
    return obj


def delete_filter(user, filter_id) -> None:
    selectors.get_filter(user, filter_id).delete()
