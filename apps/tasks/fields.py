"""Validation / field-application helpers shared by task services."""
from __future__ import annotations

from datetime import date, datetime
from datetime import time as dtime

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped
from apps.core.text import fold

from . import recurrence
from .models import Task

EDITABLE = {"title", "description", "project_id", "section_id", "parent_id", "label_ids", "priority",
            "status", "due_date", "due_time", "deadline", "estimate_min", "recurrence",
            "recurrence_text", "waiting_for", "follow_up_date", "order", "my_day_date"}


def get_owned(user, task_id, *, deleted=False) -> Task:
    qs = Task.all_objects.filter(deleted_at__isnull=not deleted) if deleted else Task.objects.all()
    try:
        return scoped(qs, user).get(pk=task_id)
    except (Task.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Task not found") from None


def clean_title(title) -> str:
    title = (title or "").strip()
    if not title:
        raise ValidationFailedError("Title must not be empty")
    if len(title) > 500:
        raise ValidationFailedError("Title too long (max 500)")
    return title


def search_text(task: Task, label_names) -> str:
    return fold(" ".join([task.title, task.description or "", *label_names]))


def resolve_labels(user, label_ids):
    from apps.labels.selectors import get_label
    return [get_label(user, i) for i in dict.fromkeys(label_ids or [])]


def check_recurrence(rule):
    if rule in (None, {}):
        return None
    try:
        return recurrence.validate_rule(rule)
    except ValueError as e:
        raise ValidationFailedError(f"Invalid recurrence: {e}") from None


def apply_relations(user, task: Task, f: dict) -> None:
    """Resolve project/section/parent ids (ownership checked) onto ``task``."""
    from apps.projects.selectors import get_project, get_section
    if f.get("parent_id") is not None:
        parent = get_owned(user, f["parent_id"])
        if task.pk and parent.pk == task.pk or parent.parent_id:
            raise ValidationFailedError("Invalid parent task (max one level of subtasks)")
        task.parent = parent
        f.setdefault("project_id", parent.project_id)
    elif "parent_id" in f:
        task.parent = None
    if f.get("section_id"):
        section = get_section(user, f["section_id"])
        if f.get("project_id") not in (None, section.project_id):
            raise ValidationFailedError("Section does not belong to that project")
        task.section, task.project = section, section.project
    else:
        if "section_id" in f:
            task.section = None
        if f.get("project_id"):
            project = get_project(user, f["project_id"])
            if task.section and task.section.project_id != project.pk:
                task.section = None
            task.project = project
        elif "project_id" in f:
            task.project = task.section = None


def apply_fields(user, task: Task, f: dict) -> list[str]:
    apply_relations(user, task, f)
    for k in ("description", "waiting_for", "recurrence_text", "estimate_min", "order", "deadline",
              "follow_up_date", "my_day_date"):
        if k in f:
            setattr(task, k, f[k] if f[k] is not None or k in ("estimate_min", "deadline",
                    "follow_up_date", "my_day_date") else "")
    if "title" in f:
        task.title = clean_title(f["title"])
    if "priority" in f:
        if f["priority"] not in (1, 2, 3, 4):
            raise ValidationFailedError("priority must be 1..4")
        task.priority = f["priority"]
    if "status" in f:
        if f["status"] not in ("todo", "doing", "waiting"):
            raise ValidationFailedError("status must be todo/doing/waiting (use complete_task)")
        task.status = f["status"]
    if "due_date" in f:
        check_type(f["due_date"], date, "due_date")
        task.due_date = f["due_date"]
    if "due_time" in f:
        check_type(f["due_time"], dtime, "due_time")
        task.due_time = f["due_time"]
    if "recurrence" in f:
        task.recurrence = check_recurrence(f["recurrence"])
        if task.recurrence is None and "recurrence_text" not in f:
            task.recurrence_text = ""
    return f.get("label_ids")


def check_type(v, typ, name):
    if v is not None and (not isinstance(v, typ) or isinstance(v, datetime)):
        raise ValidationFailedError(f"{name} has wrong type")
