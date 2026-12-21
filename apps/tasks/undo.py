"""Activity snapshots + undo handlers for task events (registered from TasksConfig.ready)."""
from __future__ import annotations

from datetime import date

from django.utils.dateparse import parse_datetime

from apps.activity.services import register_undo
from apps.core.errors import ValidationFailedError
from apps.core.scoping import scoped

from . import hooks
from .models import ChecklistItem, Task

_DATES = ("due_date", "my_day_date", "deadline")
_PLAIN = ("status", "project_id", "section_id", "order")


def snapshot(task: Task) -> dict:
    """JSON-safe copy of the fields that complete/snooze/move change."""
    snap = {k: getattr(task, k) for k in _PLAIN}
    snap.update({k: (getattr(task, k).isoformat() if getattr(task, k) else None) for k in _DATES})
    snap["completed_at"] = task.completed_at.isoformat() if task.completed_at else None
    snap["checklist_done"] = list(task.checklist.filter(done=True).values_list("pk", flat=True))
    return snap


def apply_snapshot(user, task_id, snap: dict) -> None:
    qs = scoped(Task.all_objects.filter(pk=task_id), user)
    values = {k: snap[k] for k in _PLAIN if k in snap}
    for k in _DATES:
        if k in snap:
            values[k] = date.fromisoformat(snap[k]) if snap[k] else None
    if "completed_at" in snap:
        values["completed_at"] = parse_datetime(snap["completed_at"]) if snap["completed_at"] else None
    if not qs.update(**values):
        raise ValidationFailedError("Task no longer exists")
    ids = snap.get("checklist_done")
    if ids:
        ChecklistItem.objects.filter(task_id=task_id, pk__in=ids).update(done=True)
    task = qs.first()
    if task:
        hooks.fire(hooks.SCHEDULE_CHANGED, user=user, task=task)


@register_undo("tasks.task.complete")
@register_undo("tasks.task.snooze")
@register_undo("tasks.task.move")
def _undo_snapshot(user, event) -> None:
    apply_snapshot(user, event.target_id, event.data["prev"])


@register_undo("tasks.task.delete")
def _undo_delete(user, event) -> None:
    from . import services
    services.restore_task(user, event.target_id)


@register_undo("tasks.task.bulk")
def _undo_bulk(user, event) -> None:
    from . import services
    action = event.data.get("action")
    if action not in ("complete", "move", "reschedule", "delete"):
        raise ValidationFailedError("This bulk action cannot be undone")
    for item in event.data.get("items", []):
        if action == "delete":
            services.restore_task(user, item["id"])
        else:
            apply_snapshot(user, item["id"], item["prev"])

