from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.ui.shell import page

from . import backup, health, selectors, services


def staff_only(view):
    @wraps(view)
    @login_required
    def wrapped(request, *a, **kw):
        if not request.user.is_staff:
            raise Http404
        return view(request, *a, **kw)
    return wrapped


@staff_only
def system(request):
    chain = request.session.pop("ops_chain", None)
    return page(request, "ops/system.html", "system", title=_("Sistem"),
                checks=health.checks(), schedules=selectors.schedules(), results=selectors.recent_job_results(),  # noqa: E501
                runs=selectors.recent_runs(), last=selectors.last_backup(), key_ok=backup.key_configured(),
                chain=chain, backups=[p.name for p in backup.list_backups()[:10]])


@staff_only
@require_POST
def run_backup(request):
    run = services.run_backup("manual")
    (messages.success if run.ok else messages.error)(
        request, run.filename if run.ok else _("Yedek alınamadı: %(e)s") % {"e": run.error})
    return redirect("system:index")


@staff_only
@require_POST
def verify_chain(request):
    bad = services.verify_activity_chain(request.user)
    request.session["ops_chain"] = {"available": bad is not None, "broken": bad or []}
    return redirect("system:index")


JOBS = {
    "retention": ("apps.ops.jobs", "retention"),
    "ocr_cleanup": ("apps.ocr.jobs", "cleanup"),
    "mail_poll": ("apps.capture.jobs", "poll_mail"),
}


@staff_only
@require_POST
def run_job(request, name):
    if name not in JOBS:
        raise Http404
    import importlib
    module, func = JOBS[name]
    result = getattr(importlib.import_module(module), func)()
    messages.success(request, f"{name}: {result}")
    return redirect("system:index")
