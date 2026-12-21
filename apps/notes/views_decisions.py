from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError, ObjectNotFoundError
from apps.ui.shell import page

from . import selectors, services
from .forms import to_date, to_int
from .markdown import render
from .models import Decision


def _or_404(fn, *a):
    try:
        return fn(*a)
    except ObjectNotFoundError:
        raise Http404 from None


@login_required
def decision_list(request):
    status = request.GET.get("durum")
    if status not in {s for s, _ in Decision.STATUS}:
        status = None
    q = request.GET.get("q", "").strip()
    return page(request, "notes/decisions.html", "notes", title=_("Karar defteri"),
                decisions=list(selectors.list_decisions(request.user, status=status, q=q)),
                status=status, nq=q, statuses=Decision.STATUS)


@login_required
def decision_detail(request, decision_id):
    d = _or_404(selectors.get_decision, request.user, decision_id)
    others = [x for x in selectors.list_decisions(request.user) if x.pk != d.pk]
    return page(request, "notes/decision_detail.html", "notes", title=_("Karar"), d=d, others=others,
                why_html=render(d.why), alt_html=render(d.alternatives))


def _form_page(request, d, error=""):
    return page(request, "notes/decision_edit.html", "notes", title=_("Karar"), d=d, error=error,
                statuses=[s for s in Decision.STATUS if s[0] != "superseded"])


@login_required
def decision_edit(request, decision_id=None):
    d = _or_404(selectors.get_decision, request.user, decision_id) if decision_id else None
    if request.method != "POST":
        return _form_page(request, d)
    P = request.POST
    f = {"what": P.get("what", ""), "why": P.get("why", ""), "alternatives": P.get("alternatives", ""),
         "decided_on": to_date(P.get("decided_on")), "decided_by": P.get("decided_by", ""),
         "task_id": to_int(P.get("task_id")), "project_id": to_int(P.get("project_id"))}
    if P.get("status"):
        f["status"] = P["status"]
    try:
        if d:
            d = services.update_decision(request.user, d.pk, **f)
        else:
            d = services.create_decision(request.user, **f)
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError as exc:
        return _form_page(request, d, str(exc))
    return redirect("notes:decision_detail", d.pk)


@login_required
@require_POST
def decision_action(request, decision_id, action):
    d = _or_404(selectors.get_decision, request.user, decision_id)
    try:
        if action == "supersede":
            services.supersede_decision(request.user, d.pk, to_int(request.POST.get("by")) or 0)
        elif action == "delete":
            services.delete_decision(request.user, d.pk)
            return redirect("notes:decisions")
        else:
            raise Http404
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError:
        pass
    return redirect("notes:decision_detail", d.pk)


@login_required
def decision_export(request):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="decisions.csv"'
    resp.write("\ufeff")
    services.export_decisions_csv(request.user, resp)
    return resp
