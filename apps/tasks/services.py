"""Write side for tasks (all business logic lives here)."""
from __future__ import annotations

from datetime import date, timedelta

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.activity import services as activity
from apps.core.errors import ConflictError, ValidationFailedError
from apps.core.scoping import scoped

from . import hooks, recurrence, selectors
from .checklist import add_checklist_item, delete_checklist_item, update_checklist_item  # noqa: F401
from .fields import (
    EDITABLE,
    apply_fields,
    apply_relations,
    check_type,
    clean_title,
    get_owned,
    resolve_labels,
    search_text,
)
from .models import Task
from .parsing import parse
from .undo import snapshot

INBOX = 0  # move_task(project_id=INBOX) moves a task to the Inbox (no project)


def _today() -> date:
    return timezone.localdate()


def refresh_search_text(task_ids) -> None:
    for t in Task.all_objects.filter(pk__in=list(task_ids)).prefetch_related("labels"):
        text = search_text(t, [lab.name for lab in t.labels.all()])
        if text != t.search_text:
            Task.all_objects.filter(pk=t.pk).update(search_text=text)


def _capitalize(name: str) -> str:
    first = {"i": "İ", "ı": "I"}.get(name[:1], name[:1].upper())
    return first + name[1:]


def _next_order(user) -> float:
    return (scoped(Task.objects.all(), user).aggregate(m=Max("order"))["m"] or 0) + 1


# ---------------------------------------------------------------- CRUD
@transaction.atomic
def create_task(user, *, title, **fields) -> Task:
    unknown = set(fields) - EDITABLE
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    task = Task(user=user, title=clean_title(title), order=_next_order(user))
    label_ids = apply_fields(user, task, dict(fields))
    labels = resolve_labels(user, label_ids)
    task.search_text = search_text(task, [lab.name for lab in labels])
    task.save()
    task.labels.set(labels)
    if task.due_date or task.recurrence:
        hooks.fire(hooks.SCHEDULE_CHANGED, user=user, task=task)
    return selectors.get_task(user, task.pk)


@transaction.atomic
def update_task(user, task_id, **fields) -> Task:
    unknown = set(fields) - EDITABLE
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    task = get_owned(user, task_id)
    label_ids = apply_fields(user, task, dict(fields))
    if label_ids is not None:
        labels = resolve_labels(user, label_ids)
    else:
        labels = list(task.labels.all())
    task.search_text = search_text(task, [lab.name for lab in labels])
    task.save()
    if label_ids is not None:
        task.labels.set(labels)
    if fields.keys() & {"due_date", "due_time", "recurrence"}:
        hooks.fire(hooks.SCHEDULE_CHANGED, user=user, task=task)
    return selectors.get_task(user, task.pk)


@transaction.atomic
def delete_task(user, task_id) -> None:
    task = get_owned(user, task_id)
    ts = timezone.now()
    Task.objects.filter(user=user, parent=task).update(deleted_at=ts)
    Task.objects.filter(pk=task.pk).update(deleted_at=ts)
    activity.log_event(user, "tasks.task.delete", task, {"title": task.title})


@transaction.atomic
def restore_task(user, task_id) -> Task:
    task = get_owned(user, task_id, deleted=True)
    ts = task.deleted_at
    Task.all_objects.filter(user=user, parent=task, deleted_at=ts).update(deleted_at=None)
    Task.all_objects.filter(pk=task.pk).update(deleted_at=None)
    return selectors.get_task(user, task.pk)


# ---------------------------------------------------------------- state changes
@transaction.atomic
def complete_task(user, task_id, expected_due_date: date | None = None, *,
                  today: date | None = None, calendar=None) -> Task:
    """Complete a task. Recurring tasks advance the SAME task to its next date."""
    task = get_owned(user, task_id)
    if task.status == "done":
        raise ConflictError("Task is already completed")
    if expected_due_date is not None and task.due_date != expected_due_date:
        raise ConflictError("Task due date changed (already advanced?)")
    today = today or _today()
    if calendar is None:
        calendar = hooks.get_calendar(user)
    before = snapshot(task)
    if task.recurrence:
        prev = task.due_date or today
        new = recurrence.next_due(task.recurrence, prev, today, calendar)
        if task.deadline and task.due_date:
            task.deadline += new - task.due_date
        task.due_date, task.my_day_date, task.status = new, None, "todo"
        task.save()
        task.checklist.update(done=False)
    else:
        task.status, task.completed_at = "done", timezone.now()
        task.save(update_fields=["status", "completed_at", "updated_at"])
    activity.log_event(user, "tasks.task.complete", task,
                       {"title": task.title, "recurring": bool(task.recurrence), "prev": before})
    hooks.fire(hooks.COMPLETED, user=user, task=task, recurring=bool(task.recurrence))
    if task.recurrence:
        hooks.fire(hooks.SCHEDULE_CHANGED, user=user, task=task)
    return selectors.get_task(user, task.pk)


@transaction.atomic
def uncomplete_task(user, task_id) -> Task:
    task = get_owned(user, task_id)
    if task.status == "done":
        task.status, task.completed_at = "todo", None
        task.save(update_fields=["status", "completed_at", "updated_at"])
    return selectors.get_task(user, task.pk)


def snooze_task(user, task_id, to: date) -> Task:
    check_type(to, date, "to")
    if to is None:
        raise ValidationFailedError("to is required")
    task = get_owned(user, task_id)
    before = snapshot(task)
    task.due_date = to
    task.save(update_fields=["due_date", "updated_at"])
    activity.log_event(user, "tasks.task.snooze", task, {"title": task.title, "to": to, "prev": before})
    hooks.fire(hooks.SCHEDULE_CHANGED, user=user, task=task)
    return selectors.get_task(user, task.pk)


@transaction.atomic
def move_task(user, task_id, *, project_id=None, section_id=None, order=None) -> Task:
    """project_id None = unchanged, INBOX (0) = no project; section_id 0 = no section."""
    task = get_owned(user, task_id)
    before = snapshot(task)
    f: dict = {}
    if project_id is not None:
        f["project_id"] = project_id or None
        if not section_id:
            f["section_id"] = None
    if section_id is not None:
        f["section_id"] = section_id or None
        if section_id and project_id == INBOX:
            f.pop("project_id")
    apply_relations(user, task, f)
    if order is not None:
        task.order = order
    task.save()
    activity.log_event(user, "tasks.task.move", task, {"title": task.title, "prev": before})
    return selectors.get_task(user, task.pk)


def add_to_my_day(user, task_id) -> Task:
    task = get_owned(user, task_id)
    task.my_day_date = _today()
    task.save(update_fields=["my_day_date", "updated_at"])
    return selectors.get_task(user, task.pk)


# ---------------------------------------------------------------- quick add
def quick_add(user, text: str, client_id=None) -> tuple[Task, bool]:
    """Parse ``text`` and create a task. Idempotent per ``client_id`` for 24 h."""
    from apps.labels.services import get_or_create_label
    from apps.projects import selectors as psel
    from apps.projects import services as psrv
    if client_id:
        since = timezone.now() - timedelta(hours=24)
        existing = scoped(Task.objects.filter(client_id=client_id, created_at__gte=since), user).first()
        if existing:
            return selectors.get_task(user, existing.pk), False
    parsed = parse(text or "", _today())
    if not parsed.title:
        raise ValidationFailedError("Title must not be empty")
    with transaction.atomic():
        project_id = None
        if parsed.project:
            project = psel.find_by_name(user, parsed.project) or psrv.create_project(
                user, name=_capitalize(parsed.project))
            project_id = project.pk
        label_ids = [get_or_create_label(user, n).pk for n in parsed.labels]
        task = create_task(
            user, title=parsed.title, project_id=project_id, label_ids=label_ids,
            priority=parsed.priority, due_date=parsed.due_date, due_time=parsed.due_time,
            recurrence=parsed.recurrence, recurrence_text=parsed.recurrence_text)
        if client_id:
            Task.objects.filter(pk=task.pk).update(client_id=client_id)
    return selectors.get_task(user, task.pk), True


# ---------------------------------------------------------------- bulk
def bulk_action(user, ids: list[int], action: str, **kw) -> int:
    """complete | move(project_id, section_id) | reschedule(to) | label(add, remove) | delete.

    Only tasks owned by ``user`` are touched; returns how many were affected.
    """
    if action not in ("complete", "move", "reschedule", "label", "delete"):
        raise ValidationFailedError(f"Unknown action: {action}")
    owned = list(scoped(Task.objects.filter(pk__in=ids), user).values_list("pk", flat=True))
    if action == "label":
        add, rem = resolve_labels(user, kw.get("add")), resolve_labels(user, kw.get("remove"))
    if action == "reschedule" and not isinstance(kw.get("to"), date):
        raise ValidationFailedError("to (date) is required")
    n, items = 0, []
    with transaction.atomic(), activity.suppress():
        for pk in owned:
            prev = snapshot(get_owned(user, pk)) if action in ("complete", "move", "reschedule") else None
            if action == "complete":
                try:
                    complete_task(user, pk)
                except ConflictError:
                    continue
            elif action == "move":
                move_task(user, pk, project_id=kw.get("project_id"), section_id=kw.get("section_id"))
            elif action == "reschedule":
                snooze_task(user, pk, kw["to"])
            elif action == "delete":
                delete_task(user, pk)
            else:
                t = get_owned(user, pk)
                t.labels.add(*add)
                t.labels.remove(*rem)
                refresh_search_text([pk])
            items.append({"id": pk, "prev": prev} if prev else {"id": pk})
            n += 1
    if n:
        activity.log_event(user, "tasks.task.bulk", None, {"action": action, "count": n, "items": items})
    return n
