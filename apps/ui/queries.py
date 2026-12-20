"""Read adapter for the UI.

Task reads go through apps.tasks.selectors (the contract). The few read shapes the
contract does not name (sidebar lists, calendar range, matrix, stats) live here and
always go through `scoped()`.
"""
from datetime import timedelta

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.filters import selectors as filters_sel
from apps.labels import selectors as labels_sel
from apps.projects import selectors as projects_sel
from apps.tasks import selectors
from apps.tasks.models import Task


# ---- contract selectors -------------------------------------------------
def inbox(user):
    return selectors.inbox(user)


def today(user, day):
    return selectors.today(user, day)


def overdue(user, day):
    return selectors.overdue(user, day)


def upcoming(user, day, days=7):
    return selectors.upcoming(user, day, days)


def by_project(user, project_id):
    return selectors.by_project(user, project_id)


def by_label(user, label_id):
    return selectors.by_label(user, label_id)


def trash(user):
    return selectors.trash(user)


def search(user, q):
    return selectors.search(user, q)


def get_task(user, task_id):
    return selectors.get_task(user, task_id)


def counts(user, day):
    try:
        data = dict(selectors.counts(user, day))
    except Exception:  # sidebar must never break a page
        data = {}
    return {k: data.get(k, 0) for k in ("inbox", "today", "overdue", "upcoming")}


# ---- sidebar lists, matrix, calendar (projects/labels/filters selectors + scoped gaps) ----
def projects(user):
    return projects_sel.list_projects(user)


def get_project(user, project_id):
    try:
        return projects_sel.get_project(user, project_id)
    except ObjectNotFoundError:
        return None


def sections(user, project_id):
    return projects_sel.list_sections(user, project_id)


def labels(user):
    return labels_sel.list_labels(user)


def get_label(user, label_id):
    try:
        return labels_sel.get_label(user, label_id)
    except ObjectNotFoundError:
        return None


def saved_filters(user):
    return filters_sel.list_filters(user)


def get_saved_filter(user, filter_id):
    try:
        return filters_sel.get_filter(user, filter_id)
    except ObjectNotFoundError:
        return None


def open_tasks(user):
    return selectors.open_tasks(user).filter(parent__isnull=True)


def tasks_between(user, start, end):
    return selectors.decorate(scoped(Task.objects.filter(
        due_date__gte=start, due_date__lte=end, parent__isnull=True), user)).order_by(
        "due_date", "due_time", "order")


def dashboard_stats(user, day):
    base = scoped(Task.objects.all(), user)
    week_ago = day - timedelta(days=6)
    done_week = base.filter(status="done", completed_at__date__gte=week_ago)
    per_day = {day - timedelta(days=i): 0 for i in range(6, -1, -1)}
    for t in done_week.values_list("completed_at", flat=True):
        d = t.date()
        if d in per_day:
            per_day[d] += 1
    focus = sum(base.values_list("focus_seconds", flat=True)) // 60
    return {
        "done_week": sum(per_day.values()),
        "per_day": list(per_day.items()),
        "open": base.exclude(status="done").count(),
        "focus_minutes": focus,
        "waiting": base.filter(status="waiting").count(),
    }


def run_filter(user, query, day):
    return filters_sel.run_filter(user, query, day)
