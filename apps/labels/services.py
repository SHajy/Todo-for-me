from apps.core.errors import ConflictError, ValidationFailedError
from apps.core.text import fold

from . import selectors
from .models import Label


def _clean_name(name) -> str:
    name = (name or "").strip().lstrip("@")
    if not name or len(name) > 60:
        raise ValidationFailedError("Label name must be 1-60 characters")
    return name


def _color(c) -> str:
    if len(c) not in (4, 7, 9) or not c.startswith("#"):
        raise ValidationFailedError("Invalid color")
    return c


def create_label(user, *, name, color="#14b8a6", is_favorite=False) -> Label:
    name = _clean_name(name)
    if selectors.find_by_name(user, name):
        raise ConflictError("Label already exists")
    return Label.objects.create(user=user, name=name, color=_color(color), is_favorite=is_favorite)


def get_or_create_label(user, name) -> Label:
    return selectors.find_by_name(user, _clean_name(name)) or create_label(user, name=name)


def update_label(user, label_id, **fields) -> Label:
    label = selectors.get_label(user, label_id)
    unknown = set(fields) - {"name", "color", "is_favorite"}
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    if "name" in fields:
        name = _clean_name(fields["name"])
        other = selectors.find_by_name(user, name)
        if other and other.pk != label.pk and fold(other.name) == fold(name):
            raise ConflictError("Label already exists")
        label.name = name
    if "color" in fields:
        label.color = _color(fields["color"])
    if "is_favorite" in fields:
        label.is_favorite = bool(fields["is_favorite"])
    label.save()
    _refresh(label)
    return label


def delete_label(user, label_id) -> None:
    label = selectors.get_label(user, label_id)
    ids = list(label.tasks.values_list("pk", flat=True))
    label.delete()
    _refresh_ids(ids)


def _refresh(label) -> None:
    _refresh_ids(list(label.tasks.values_list("pk", flat=True)))


def _refresh_ids(ids) -> None:
    from apps.tasks.services import refresh_search_text
    refresh_search_text(ids)
