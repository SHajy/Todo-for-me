"""Read side for tasks. Every query goes through ``scoped``."""
from __future__ import annotations

from datetime import date, timedelta

from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.core.text import fold

from .models import ChecklistItem, Task

DATE_ORDER = (F("due_date").asc(nulls_last=True), F("due_time").asc(nulls_last=True),
              "priority", "order", "id")


def _count(model, fk: str, **flt):
    sub = (model.objects.filter(**{fk: OuterRef("pk")}, **flt)
           .values(fk).annotate(c=Count("pk")).values("c"))
    return Coalesce(Subquery(sub, output_field=IntegerField()), 0)


def decorate(qs):
    """List-ready queryset: no N+1 (labels prefetched, counts via grouped subqueries).

    Adds ``subtask_count``, ``subtask_done_count``, ``checklist_count``, ``checklist_done_count``.
    """
    return qs.select_related("project", "section").prefetch_related("labels").annotate(
        subtask_count=_count(Task, "parent"),
        subtask_done_count=_count(Task, "parent", status="done"),
        checklist_count=_count(ChecklistItem, "task"),
        checklist_done_count=_count(ChecklistItem, "task", done=True))


def _base(user):
    return scoped(Task.objects.all(), user)


def open_tasks(user):
    """Not-done, not-deleted tasks (decorated)."""
    return decorate(_base(user).exclude(status="done"))


def inbox(user):
    return open_tasks(user).filter(project__isnull=True, parent__isnull=True)


def today(user, today: date):
    """Due today or planned in My Day today (overdue is separate: see ``overdue``)."""
    return open_tasks(user).filter(Q(due_date=today) | Q(my_day_date=today)).order_by(*DATE_ORDER)


def upcoming(user, today: date, days: int = 7):
    return open_tasks(user).filter(
        due_date__gt=today, due_date__lte=today + timedelta(days=days)).order_by(*DATE_ORDER)


def overdue(user, today: date):
    return open_tasks(user).filter(due_date__lt=today).order_by(*DATE_ORDER)


def by_project(user, project_id):
    """Top-level open tasks of a project (subtasks are nested by the UI)."""
    from apps.projects.selectors import get_project
    get_project(user, project_id)
    return open_tasks(user).filter(project_id=project_id, parent__isnull=True)


def by_label(user, label_id):
    from apps.labels.selectors import get_label
    get_label(user, label_id)
    return open_tasks(user).filter(labels__id=label_id).order_by(*DATE_ORDER)


def completed(user):
    return decorate(_base(user).filter(status="done")).order_by("-completed_at")


def trash(user):
    return decorate(scoped(Task.all_objects.filter(deleted_at__isnull=False), user)
                    ).order_by("-deleted_at")


def search(user, q: str):
    """Words are AND-ed, accent/Turkish-case insensitive, over title+description+labels."""
    qs = decorate(_base(user)).order_by("status", "-updated_at")
    words = fold(q).split()
    if not words:
        return qs.none()
    for w in words:
        qs = qs.filter(search_text__contains=w)
    return qs


def get_task(user, task_id) -> Task:
    try:
        return decorate(_base(user)).prefetch_related("checklist").get(pk=task_id)
    except (Task.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Task not found") from None


def subtasks(user, task_id):
    get_task(user, task_id)
    return decorate(_base(user).filter(parent_id=task_id))


def counts(user, today: date) -> dict:
    agg = open_base(user).aggregate(
        inbox=Count("pk", filter=Q(project__isnull=True, parent__isnull=True)),
        today=Count("pk", filter=Q(due_date=today) | Q(my_day_date=today)),
        overdue=Count("pk", filter=Q(due_date__lt=today)),
        upcoming=Count("pk", filter=Q(due_date__gt=today, due_date__lte=today + timedelta(days=7))))
    return agg


def open_base(user):
    return _base(user).exclude(status="done")
