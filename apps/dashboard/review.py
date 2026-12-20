"""Weekly review lists and the daily plan suggestion (reads via task selectors only)."""
from __future__ import annotations

from datetime import date, timedelta

from apps.tasks import selectors as task_sel

STALE_DAYS = 14
DEFAULT_ESTIMATE = 30       # minutes assumed for tasks without an estimate
DEFAULT_CAPACITY = 240      # minutes of planned work per day
LIMIT = 50


def weekly_review(user, today: date, now) -> dict:
    base = task_sel.open_tasks(user).filter(parent__isnull=True)
    stale_before = now - timedelta(days=STALE_DAYS)
    return {
        "overdue": list(task_sel.overdue(user, today)[:LIMIT]),
        "undated": list(base.filter(due_date__isnull=True, my_day_date__isnull=True)
                        .order_by("priority", "order")[:LIMIT]),
        "stale": list(base.filter(updated_at__lt=stale_before).order_by("updated_at")[:LIMIT]),
    }


def daily_plan(user, today: date, capacity: int = DEFAULT_CAPACITY) -> dict:
    """Overdue first, then today's; by priority then due date; fill ``capacity`` minutes."""
    late = list(task_sel.overdue(user, today))
    todays = [t for t in task_sel.today(user, today) if t not in late]
    pool = sorted(late + todays, key=lambda t: (t.priority, t.due_date or today, t.order))
    picked, used, skipped = [], 0, []
    for t in pool:
        cost = t.estimate_min or DEFAULT_ESTIMATE
        if used + cost <= capacity or not picked:  # always suggest at least the top task
            picked.append(t)
            used += cost
        else:
            skipped.append(t)
    return {"tasks": picked, "minutes": used, "capacity": capacity, "skipped": skipped[:10]}
