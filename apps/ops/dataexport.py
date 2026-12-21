"""CSV / JSON export of the user's own data."""
import csv
import io
import json

from django.utils import timezone

from apps.core.scoping import scoped

SCHEMA = "todo-export"
VERSION = 1
HEADERS = ["id", "title", "description", "project", "section", "parent_id", "labels", "priority", "status",
           "due_date", "due_time", "deadline", "estimate_min", "recurrence_text", "created_at", "completed_at"]  # noqa: E501
TEXT_COLUMNS = {"title", "description", "project", "section", "labels", "recurrence_text"}
DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value) -> str:
    """Neutralise spreadsheet formulas: =,+,-,@ (also after spaces) get a leading apostrophe."""
    text = "" if value is None else str(value)
    if text.lstrip(" ").startswith(DANGEROUS):
        return "'" + text
    return text


def unsafe_cell(text: str) -> str:
    """Inverse of safe_cell for our own files."""
    if text.startswith("'") and text[1:].lstrip(" ").startswith(DANGEROUS):
        return text[1:]
    return text


def tasks_qs(user, *, include_done=True):
    from apps.tasks.models import Task
    qs = scoped(Task.objects.all(), user).select_related("project", "section").prefetch_related(
        "labels", "checklist", "comments").order_by("id")
    return qs if include_done else qs.exclude(status="done")


def to_csv(user, *, delimiter=",", include_done=True) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\r\n")
    w.writerow(HEADERS)
    for t in tasks_qs(user, include_done=include_done):
        row = {
            "id": t.pk, "title": t.title, "description": t.description,
            "project": t.project.name if t.project else "", "section": t.section.name if t.section else "",
            "parent_id": t.parent_id or "", "labels": "|".join(sorted(lab.name for lab in t.labels.all())),
            "priority": t.priority, "status": t.status, "due_date": t.due_date or "",
            "due_time": t.due_time.strftime("%H:%M") if t.due_time else "", "deadline": t.deadline or "",
            "estimate_min": t.estimate_min or "", "recurrence_text": t.recurrence_text,
            "created_at": t.created_at.isoformat(timespec="seconds"),
            "completed_at": t.completed_at.isoformat(timespec="seconds") if t.completed_at else "",
        }
        w.writerow([safe_cell(row[c]) if c in TEXT_COLUMNS else row[c] for c in HEADERS])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")   # BOM: Excel reads UTF-8


def to_json(user) -> bytes:
    from apps.filters.models import SavedFilter
    from apps.labels.models import Label
    from apps.projects.models import Project, Section
    iso = lambda v: v.isoformat() if v else None  # noqa: E731
    tasks = []
    for t in tasks_qs(user):
        tasks.append({
            "id": t.pk, "title": t.title, "description": t.description, "project_id": t.project_id,
            "section_id": t.section_id, "parent_id": t.parent_id,
            "labels": sorted(lab.name for lab in t.labels.all()), "priority": t.priority, "status": t.status,
            "due_date": iso(t.due_date), "due_time": t.due_time.strftime("%H:%M") if t.due_time else None,
            "deadline": iso(t.deadline), "estimate_min": t.estimate_min, "recurrence": t.recurrence,
            "recurrence_text": t.recurrence_text, "waiting_for": t.waiting_for,
            "follow_up_date": iso(t.follow_up_date), "created_at": iso(t.created_at),
            "completed_at": iso(t.completed_at),
            "checklist": [{"text": c.text, "done": c.done} for c in t.checklist.all()],
            "comments": [{"body": c.body, "created_at": iso(c.created_at)} for c in t.comments.all()],
        })
    doc = {
        "schema": SCHEMA, "version": VERSION, "exported_at": timezone.now().isoformat(timespec="seconds"),
        "projects": [{"id": p.pk, "name": p.name, "color": p.color, "parent_id": p.parent_id,
                      "is_favorite": p.is_favorite, "is_archived": p.is_archived, "view": p.view}
                     for p in scoped(Project.objects.all(), user).order_by("id")],
        "sections": [{"id": s.pk, "project_id": s.project_id, "name": s.name}
                     for s in scoped(Section.objects.all(), user).order_by("id")],
        "labels": [{"id": lab.pk, "name": lab.name, "color": lab.color}
                   for lab in scoped(Label.objects.all(), user).order_by("id")],
        "filters": [{"name": f.name, "query": f.query, "color": f.color}
                    for f in scoped(SavedFilter.objects.all(), user).order_by("id")],
        "tasks": tasks,
    }
    return json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
