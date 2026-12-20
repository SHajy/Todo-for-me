"""List-style pages: Inbox, Today, Upcoming, Project, Label, Search, Trash, Filters."""
from collections import OrderedDict
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.ui import queries
from apps.ui.shell import page

__all__ = ["home", "inbox", "today", "upcoming", "project", "label", "search", "trash",
           "filters", "filter_run", "dashboard"]


def home(request):
    return redirect("ui:today")


def _none(groups, kind):
    """Empty-state kind only when no group holds a task."""
    return None if any(g["tasks"] for g in groups) else kind


def _group(title, tasks, **kw):
    return {"title": title, "tasks": list(tasks), **kw}


@login_required
def inbox(request):
    groups = [_group(None, queries.inbox(request.user))]
    return page(request, "ui/list_page.html", "inbox", title=_("Gelen Kutusu"),
                groups=groups, empty=_none(groups, "inbox"), quick_prefill="")


@login_required
def today(request):
    day = timezone.localdate()
    late = list(queries.overdue(request.user, day))
    late_ids = {t.id for t in late}
    todays = [t for t in queries.today(request.user, day) if t.id not in late_ids]
    groups = []
    if late:
        groups.append(_group(_("Gecikmiş"), late, tone="danger", move_all=True))
    groups.append(_group(_("Bugün") if late else None, todays))
    return page(request, "ui/list_page.html", "today", title=_("Bugün"), groups=groups,
                empty=_none(groups, "today"), quick_prefill="bugün ", subtitle=day)


@login_required
def upcoming(request):
    day = timezone.localdate()
    by_day = OrderedDict((day + timedelta(days=i), []) for i in range(1, 8))
    for t in queries.upcoming(request.user, day, 7):
        if t.due_date in by_day:
            by_day[t.due_date].append(t)
    groups = [_group(None, ts, date=d) for d, ts in by_day.items()]
    has_any = any(g["tasks"] for g in groups)
    return page(request, "ui/list_page.html", "upcoming", title=_("Yaklaşan"),
                groups=groups, empty="upcoming" if not has_any else None, hide_empty_groups=False)


@login_required
def project(request, project_id):
    proj = queries.get_project(request.user, project_id)
    if proj is None:
        raise Http404
    mode = request.GET.get("gorunum") or proj.view
    tasks = list(queries.by_project(request.user, proj.id))
    sections = list(queries.sections(request.user, proj.id))
    by_sec = {s.id: [] for s in sections}
    loose = []
    for t in tasks:
        (by_sec[t.section_id] if t.section_id in by_sec else loose).append(t)
    groups = [_group(None, loose, section_id="")]
    groups += [_group(s.name, by_sec[s.id], section_id=s.id) for s in sections]
    return page(request, "ui/project.html", "project", active_id=proj.id, title=proj.name, project=proj,
                groups=groups, mode="board" if mode == "board" else "list",
                empty=None if tasks else "project", quick_prefill=f"#{proj.name} ")


@login_required
def label(request, label_id):
    lab = queries.get_label(request.user, label_id)
    if lab is None:
        raise Http404
    groups = [_group(None, queries.by_label(request.user, lab.id))]
    return page(request, "ui/list_page.html", "label", active_id=lab.id, title=f"@{lab.name}",
                groups=groups, empty=_none(groups, "label"), quick_prefill=f"@{lab.name} ")


@login_required
def search(request):
    q = request.GET.get("q", "").strip()
    groups = [_group(None, queries.search(request.user, q))] if q else []
    return page(request, "ui/search.html", "search", title=_("Ara"), q=q, groups=groups,
                empty="search" if q and not groups[0]["tasks"] else None)


@login_required
def trash(request):
    groups = [_group(None, queries.trash(request.user))]
    return page(request, "ui/list_page.html", "trash", title=_("Çöp"), groups=groups,
                empty=_none(groups, "trash"), in_trash=True)


@login_required
def filters(request):
    return page(request, "ui/filters.html", "filters", title=_("Filtreler"))


@login_required
def filter_run(request, filter_id):
    sf = queries.get_saved_filter(request.user, filter_id)
    if sf is None:
        raise Http404
    error, tasks = "", []
    try:
        tasks = list(queries.run_filter(request.user, sf.query, timezone.localdate()))
    except Exception as exc:  # FilterSyntaxError carries message/pos
        error = getattr(exc, "message", None) or str(exc)
    return page(request, "ui/list_page.html", "filter", active_id=sf.id, title=sf.name,
                groups=[_group(None, tasks)], empty=None if error else _none([{"tasks": tasks}], "filter"),
                filter_obj=sf, filter_error=error)


@login_required
def dashboard(request):
    day = timezone.localdate()
    stats = queries.dashboard_stats(request.user, day)
    peak = max([n for _d, n in stats["per_day"]] + [1])
    bars = [{"day": d, "n": n, "pct": round(n * 100 / peak)} for d, n in stats["per_day"]]
    return page(request, "ui/dashboard.html", "dashboard", title=_("Pano"), stats=stats, bars=bars)
