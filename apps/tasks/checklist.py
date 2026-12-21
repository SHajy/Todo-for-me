"""Checklist item services (re-exported from services)."""
from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped

from .models import ChecklistItem


def _item(user, item_id) -> ChecklistItem:
    try:
        return scoped(ChecklistItem.objects.all(), user).get(pk=item_id)
    except (ChecklistItem.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Checklist item not found") from None


def _text(text) -> str:
    text = (text or "").strip()
    if not text or len(text) > 300:
        raise ValidationFailedError("Text must be 1-300 characters")
    return text


def add_checklist_item(user, task_id, text) -> ChecklistItem:
    from .selectors import get_task
    task = get_task(user, task_id)
    last = task.checklist.order_by("-order").values_list("order", flat=True).first()
    return ChecklistItem.objects.create(user=user, task=task, text=_text(text), order=(last or 0) + 1)


def update_checklist_item(user, item_id, **fields) -> ChecklistItem:
    item = _item(user, item_id)
    unknown = set(fields) - {"text", "done", "order"}
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    if "text" in fields:
        item.text = _text(fields["text"])
    if "done" in fields:
        item.done = bool(fields["done"])
    if "order" in fields:
        item.order = fields["order"]
    item.save()
    return item


def delete_checklist_item(user, item_id) -> None:
    _item(user, item_id).delete()
