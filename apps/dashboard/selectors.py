from datetime import timedelta

from apps.core.scoping import scoped
from apps.tasks.models import Task

from .models import DashboardLayout


def list_layouts(user):
    return list(scoped(DashboardLayout.objects.all(), user))


def get_layout(user, layout_id):
    if not str(layout_id or "").isdigit():
        return None
    return scoped(DashboardLayout.objects.filter(pk=layout_id), user).first()


def default_layout(user):
    return scoped(DashboardLayout.objects.filter(is_default=True), user).first()


def week_bars(user, today):
    start = today - timedelta(days=6)
    per_day = {today - timedelta(days=i): 0 for i in range(6, -1, -1)}
    done = scoped(Task.objects.filter(status="done", completed_at__date__gte=start), user)
    for ts in done.values_list("completed_at", flat=True):
        if ts.date() in per_day:
            per_day[ts.date()] += 1
    peak = max([*per_day.values(), 1])
    return [{"day": d, "n": n, "pct": round(n * 100 / peak)} for d, n in per_day.items()]


def stats(user, today):
    base = scoped(Task.objects.all(), user)
    open_qs = base.exclude(status="done")
    return {
        "done_week": sum(b["n"] for b in week_bars(user, today)),
        "open": open_qs.count(),
        "overdue": open_qs.filter(due_date__lt=today).count(),
        "focus_minutes": sum(base.values_list("focus_seconds", flat=True)) // 60,
    }
