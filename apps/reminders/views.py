from __future__ import annotations

from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import CoreError, ObjectNotFoundError

from . import selectors, services
from .tz import user_tz


def due_payload(user) -> dict:
    now = timezone.now()
    items = [{"id": r.pk, "task_id": r.task_id, "title": r.task.title,
              "remind_at": r.remind_at.isoformat(), "url": f"/gorev/{r.task_id}/"}
             for r in selectors.due_in_app(user, now)]
    return {"items": items, "server_time": now.isoformat()}


@login_required
@require_GET
def due(request):
    return JsonResponse(due_payload(request.user))


def _json_errors(fn):
    def wrapper(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except ObjectNotFoundError:
            return JsonResponse({"ok": False, "message": _("Hatırlatma bulunamadı")}, status=404)
        except CoreError as exc:
            return JsonResponse({"ok": False, "message": str(exc)}, status=400)
    wrapper.__name__ = fn.__name__
    return wrapper


@login_required
@require_POST
@_json_errors
def seen(request, reminder_id):
    services.mark_seen(request.user, reminder_id)
    return JsonResponse({"ok": True})


@login_required
@require_POST
@_json_errors
def snooze(request, reminder_id):
    minutes = request.POST.get("minutes", "10")
    services.snooze(request.user, reminder_id, int(minutes) if minutes.isdigit() else 0)
    return JsonResponse({"ok": True, "message": _("Ertelendi")})


def _section(request, task_id, error=""):
    from apps.tasks.selectors import get_task
    task = get_task(request.user, task_id)
    return render(request, "reminders/_section.html", {
        "task": task, "reminders": list(selectors.for_task(request.user, task_id)),
        "error": error, "tz": user_tz(request.user)})


@login_required
@require_GET
def task_section(request, task_id):
    try:
        return _section(request, task_id)
    except ObjectNotFoundError:
        return HttpResponse(status=404)


@login_required
@require_POST
def task_add(request, task_id):
    P = request.POST
    channels = [c for c in P.getlist("channels") if c]
    error = ""
    try:
        if P.get("kind") == "absolute":
            try:
                at = datetime.fromisoformat(P.get("remind_at", "")).replace(tzinfo=user_tz(request.user))
            except ValueError:
                raise CoreError(_("Geçersiz tarih")) from None
            services.create_reminder(request.user, task_id, kind="absolute", remind_at=at, channels=channels)
        else:
            mins = P.get("minutes_before", "0")
            services.create_reminder(request.user, task_id, minutes_before=int(mins) if mins.isdigit() else 0,
                                     channels=channels)
    except ObjectNotFoundError:
        return HttpResponse(status=404)
    except CoreError as exc:
        error = str(exc)
    return _section(request, task_id, error)


@login_required
@require_POST
def task_remove(request, task_id, reminder_id):
    try:
        rem = selectors.get_reminder(request.user, reminder_id)
        if rem.task_id != task_id:
            raise ObjectNotFoundError("mismatch")
        services.delete_reminder(request.user, reminder_id)
        return _section(request, task_id)
    except ObjectNotFoundError:
        return HttpResponse(status=404)
