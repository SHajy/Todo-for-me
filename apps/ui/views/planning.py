"""Planning pages: Eisenhower matrix, calendar, focus mode."""
import calendar as pycal
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l

from apps.core.errors import CoreError
from apps.ui import queries
from apps.ui.shell import page

__all__ = ["matrix", "calendar_view", "focus"]

# priority -> quadrant. Dragging a card to a quadrant sets this priority.
QUADRANTS = [
    {"priority": 1, "key": "q1", "title": _l("Hemen yap"), "hint": _l("Acil ve önemli"), "tone": "danger"},
    {"priority": 2, "key": "q2", "title": _l("Planla"), "hint": _l("Önemli, acil değil"), "tone": "accent"},
    {"priority": 3, "key": "q3", "title": _l("Devret"), "hint": _l("Acil, önemli değil"), "tone": "warn"},
    {"priority": 4, "key": "q4", "title": _l("Ele"), "hint": _l("Ne acil ne önemli"), "tone": "muted"},
]


@login_required
def matrix(request):
    buckets = {q["priority"]: [] for q in QUADRANTS}
    for t in queries.open_tasks(request.user):
        buckets[t.priority if t.priority in buckets else 4].append(t)
    quads = [{**q, "tasks": buckets[q["priority"]]} for q in QUADRANTS]
    return page(request, "ui/matrix.html", "matrix", title=_("Matris"), quads=quads)


def _parse_date(raw, fallback):
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        return fallback


def _meetings_by_day(user, first, last):
    from datetime import datetime, time

    from apps.meetings import selectors as meeting_selectors
    from apps.meetings import services as meeting_services
    tz = meeting_services.user_tz(user)
    out = {}
    for m in meeting_selectors.between(user, datetime.combine(first, time.min, tzinfo=tz),
                                       datetime.combine(last + timedelta(days=1), time.min, tzinfo=tz)):
        out.setdefault(m.starts_at.astimezone(tz).date(), []).append(m)
    return out


@login_required
def calendar_view(request):
    today = timezone.localdate()
    mode = "week" if request.GET.get("gorunum") == "hafta" else "month"
    anchor = _parse_date(request.GET.get("tarih"), today)
    if mode == "week":
        start = anchor - timedelta(days=anchor.weekday())
        weeks_days = [[start + timedelta(days=i) for i in range(7)]]
        prev_a, next_a = start - timedelta(days=7), start + timedelta(days=7)
        title_date = start
    else:
        weeks_days = [[d for d in w] for w in pycal.Calendar(0).monthdatescalendar(anchor.year, anchor.month)]
        first = anchor.replace(day=1)
        prev_a = (first - timedelta(days=1)).replace(day=1)
        next_a = (first + timedelta(days=32)).replace(day=1)
        title_date = first
    rng = (weeks_days[0][0], weeks_days[-1][-1])
    by_day = {}
    for t in queries.tasks_between(request.user, *rng):
        by_day.setdefault(t.due_date, []).append(t)
    meetings_by_day = _meetings_by_day(request.user, *rng)
    weeks = [[{"date": d, "tasks": by_day.get(d, []), "meetings": meetings_by_day.get(d, []),
               "other": mode == "month" and d.month != anchor.month,
               "is_today": d == today} for d in w] for w in weeks_days]
    weekdays = [date(2024, 1, 1) + timedelta(days=i) for i in range(7)]  # Monday-based labels
    return page(request, "ui/calendar.html", "calendar", title=_("Takvim"), weeks=weeks, mode=mode,
                title_date=title_date, prev_anchor=prev_a, next_anchor=next_a, weekdays=weekdays)


@login_required
def focus(request):
    task = None
    raw = request.GET.get("gorev")
    if raw and raw.isdigit():
        try:
            task = queries.get_task(request.user, int(raw))
        except CoreError:
            task = None
    candidates = [] if task else list(queries.today(request.user, timezone.localdate()))[:8]
    return page(request, "ui/focus.html", "focus", title=_("Odak"), task=task, candidates=candidates)
