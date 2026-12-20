"""Built-in widgets (data functions only read via selectors)."""
from datetime import timedelta

from django.utils.translation import gettext_lazy as _l

from apps.notes import selectors as notes_sel
from apps.tasks import selectors as task_sel

from . import review, selectors
from .registry import register


@register("today", _l("Bugün"), default_size="m")
def today_widget(user, today):
    return {"tasks": list(task_sel.today(user, today)[:8]), "today": today}


@register("overdue", _l("Gecikmiş"), default_size="m")
def overdue_widget(user, today):
    return {"tasks": list(task_sel.overdue(user, today)[:8]), "today": today}


@register("deadlines", _l("Yaklaşan son tarihler"), default_size="m")
def deadlines_widget(user, today):
    qs = task_sel.open_tasks(user).filter(deadline__gte=today, deadline__lte=today + timedelta(days=21))
    return {"tasks": list(qs.order_by("deadline", "priority")[:8]), "today": today}


@register("notes", _l("Son notlar"), default_size="m")
def notes_widget(user, today):
    return {"notes": notes_sel.recent_notes(user, 5)}


@register("focus", _l("Odak sayacı"), sizes=("s", "m"), default_size="s")
def focus_widget(user, today):
    return {"tasks": list(task_sel.today(user, today)[:1])}


@register("stats", _l("Özet"), default_size="l")
def stats_widget(user, today):
    return selectors.stats(user, today)


@register("week", _l("Haftalık tamamlama"), default_size="l")
def week_widget(user, today):
    return {"bars": selectors.week_bars(user, today)}


@register("plan", _l("Günlük plan önerisi"), default_size="m")
def plan_widget(user, today):
    return {"plan": review.daily_plan(user, today), "today": today}
