import re
from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.dateformat import format as dformat
from django.utils.translation import gettext as _

register = template.Library()
_HEX = re.compile(r"^#[0-9a-fA-F]{3,8}$")


@register.filter
def safe_color(value, default="#6366f1"):
    return value if value and _HEX.match(str(value)) else default


@register.filter
def due_text(task, today=None):
    """Human readable due date for a task (Bugün / Yarın / weekday / date)."""
    d = getattr(task, "due_date", None)
    if not d:
        return ""
    today = today or timezone.localdate()
    if d == today:
        text = _("Bugün")
    elif d == today + timedelta(days=1):
        text = _("Yarın")
    elif d == today - timedelta(days=1):
        text = _("Dün")
    elif today < d < today + timedelta(days=7):
        text = dformat(d, "l")
    else:
        text = dformat(d, "j M" if d.year == today.year else "j M Y")
    t = getattr(task, "due_time", None)
    return f"{text} {t.strftime('%H:%M')}" if t else text


@register.filter
def is_overdue(task, today=None):
    d = getattr(task, "due_date", None)
    return bool(d and d < (today or timezone.localdate()) and getattr(task, "status", "") != "done")


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.simple_tag
def priority_name(p):
    return {1: _("P1 Acil"), 2: _("P2 Yüksek"), 3: _("P3 Orta")}.get(p, _("P4 Yok"))


@register.filter
def minutes_text(minutes):
    try:
        m = int(minutes)
    except (TypeError, ValueError):
        return ""
    h, m = divmod(m, 60)
    hs, ms = _("%(n)s sa") % {"n": h}, _("%(n)s dk") % {"n": m}
    return f"{hs} {ms}" if h and m else (hs if h else ms)


@register.simple_tag
def ic(name, css=""):
    from django.utils.html import format_html
    return format_html('<svg class="ic {}" aria-hidden="true" focusable="false"><use href="#i-{}"/></svg>',
                       css, name)
