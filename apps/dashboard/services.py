from __future__ import annotations

from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped

from . import registry, selectors
from .models import DashboardLayout

MAX_LAYOUTS = 20


def normalize(items) -> list[dict]:
    """Keep known, enabled widgets once each with a valid size; drop the rest."""
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        w = registry.get(it.get("key")) if isinstance(it, dict) else None
        if not w or w.key in seen:
            continue
        seen.add(w.key)
        out.append({"key": w.key, "size": it.get("size") if it.get("size") in w.sizes else w.default_size})
    return out


def default_items() -> list[dict]:
    return [{"key": w.key, "size": w.default_size} for w in registry.all_widgets()]


def current_layout(user, layout_id=None):
    return selectors.get_layout(user, layout_id) or selectors.default_layout(user)


@transaction.atomic
def save_layout(user, items, *, layout_id=None, name=None, make_default=False) -> DashboardLayout:
    items = normalize(items)
    if layout_id:
        layout = selectors.get_layout(user, layout_id)
        if layout is None:
            raise ObjectNotFoundError("Layout not found")
    else:
        name = (name or "").strip()[:60] or (_("Varsayılan") if not selectors.list_layouts(user) else "")
        if not name:
            raise ValidationFailedError("name is required")
        layout = scoped(DashboardLayout.objects.filter(name=name), user).first()
        if layout is None:
            if len(selectors.list_layouts(user)) >= MAX_LAYOUTS:
                raise ValidationFailedError("too many layouts")
            layout = DashboardLayout(user=user, name=name)
    layout.layout = items
    layout.save()
    if make_default or not selectors.default_layout(user):
        set_default(user, layout.pk)
        layout.refresh_from_db()
    return layout


@transaction.atomic
def set_default(user, layout_id) -> DashboardLayout:
    layout = selectors.get_layout(user, layout_id)
    if layout is None:
        raise ObjectNotFoundError("Layout not found")
    scoped(DashboardLayout.objects.exclude(pk=layout.pk), user).update(is_default=False)
    layout.is_default = True
    layout.save()
    return layout


def delete_layout(user, layout_id) -> None:
    layout = selectors.get_layout(user, layout_id)
    if layout is None:
        raise ObjectNotFoundError("Layout not found")
    layout.delete()


def build_context(user, today, layout_id=None) -> dict:
    """Everything the dashboard template needs, widget data included."""
    layout = current_layout(user, layout_id)
    items = normalize(layout.layout) if layout else default_items()
    shown = []
    for it in items:
        w = registry.get(it["key"])
        shown.append({"key": w.key, "title": w.title, "size": it["size"], "sizes": w.sizes,
                      "template": w.template, "data": w.data(user, today)})
    used = {s["key"] for s in shown}
    return {"widgets": shown, "layout": layout, "layouts": selectors.list_layouts(user),
            "addable": [{"key": w.key, "title": w.title} for w in registry.all_widgets()
                        if w.key not in used], "today": today}
