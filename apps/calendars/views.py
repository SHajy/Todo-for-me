"""Holiday calendar + deadline rules pages."""
from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError, ObjectNotFoundError
from apps.ui.shell import page

from . import selectors, services
from .csvimport import parse_csv
from .models import DeadlineRule

SESSION_KEY = "holiday_import"
_ERRORS = {"too_large": _l("Dosya çok büyük (en fazla 1 MB)"), "encoding": _l("Dosya UTF-8 olmalı"),
           "too_many_rows": _l("Çok fazla satır (en fazla 5000)"), "empty": _l("Dosyada satır yok")}


def _int(v, default=None):
    v = (v or "").strip()
    try:
        return int(v)
    except ValueError:
        return default


def _iso(v):
    try:
        return date.fromisoformat(v) if v else None
    except ValueError:
        return None


def _load_preview(request):
    rows = request.session.get(SESSION_KEY) or []
    return [{**r, "date": _iso(r["date"])} for r in rows]


@login_required
def index(request):
    year = _int(request.GET.get("yil"), timezone.localdate().year)
    return page(request, "calendars/index.html", "calendars", title=_("Takvimler"), year=year,
                holidays=list(selectors.list_holidays(request.user, year)),
                preview=_load_preview(request), rules=list(selectors.list_rules(request.user)),
                freqs=DeadlineRule.FREQS, months=range(1, 13))


@login_required
@require_POST
def import_preview(request):
    upload = request.FILES.get("file")
    data = upload.read(1_000_001) if upload else request.POST.get("csv", "")
    parsed = parse_csv(data)
    if parsed.error:
        messages.error(request, str(_ERRORS[parsed.error]))
        return redirect("calendars:index")
    rows = services.preview_import(request.user, parsed)
    request.session[SESSION_KEY] = [{**r, "date": r["date"].isoformat() if r["date"] else None}
                                    for r in rows]
    return redirect("calendars:index")


@login_required
@require_POST
def import_confirm(request):
    rows = _load_preview(request)
    result = services.confirm_import(request.user, rows)
    request.session.pop(SESSION_KEY, None)
    n = result["created"] + result["updated"]
    messages.success(request, _("%(n)s tatil eklendi/güncellendi") % {"n": n})
    return redirect("calendars:index")


@login_required
@require_POST
def import_cancel(request):
    request.session.pop(SESSION_KEY, None)
    return redirect("calendars:index")


@login_required
@require_POST
def holiday_add(request):
    P = request.POST
    try:
        services.add_holiday(request.user, date=_iso(P.get("date")), name=P.get("name", ""),
                             kind=P.get("kind", "holiday"), is_estimated="estimated" in P)
    except CoreError:
        messages.error(request, _("Tarih ve ad gerekli"))
    return redirect("calendars:index")


@login_required
@require_POST
def holiday_delete(request, holiday_id):
    try:
        services.delete_holiday(request.user, holiday_id)
    except ObjectNotFoundError:
        raise Http404 from None
    return redirect("calendars:index")


@login_required
@require_POST
def rule_add(request):
    P = request.POST
    try:
        services.create_rule(
            request.user, name=P.get("name", ""), freq=P.get("freq", "monthly"), day=_int(P.get("day"), 1),
            month=_int(P.get("month")), year=_int(P.get("year")), shift_if_holiday="shift" in P,
            days_before=_int(P.get("days_before"), 0), priority=_int(P.get("priority"), 3))
    except CoreError as exc:
        messages.error(request, str(exc))
    return redirect("calendars:index")


@login_required
@require_POST
def rule_action(request, rule_id, action):
    try:
        if action == "toggle":
            rule = selectors.get_rule(request.user, rule_id)
            services.update_rule(request.user, rule.pk, enabled=not rule.enabled)
        elif action == "delete":
            services.delete_rule(request.user, rule_id)
        else:
            raise Http404
    except ObjectNotFoundError:
        raise Http404 from None
    return redirect("calendars:index")
