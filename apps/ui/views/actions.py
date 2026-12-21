"""Task actions (JSON for fetch), detail panel and quick-add (HTML/HTMX)."""
import json
import uuid
from datetime import date, time, timedelta
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.activity import selectors as activity_sel
from apps.core.errors import ConflictError, CoreError, ObjectNotFoundError
from apps.notes import selectors as notes_sel
from apps.tasks import services
from apps.ui import queries
from apps.ui.focus_service import add_focus_time
from apps.ui.shell import page

__all__ = ["task_action", "task_detail", "task_detail_page", "task_save", "quick_add", "quick_preview",
           "sidebar_counts", "task_search_json"]


def _iso(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def json_errors(fn):
    @wraps(fn)
    def wrapper(request, *a, **kw):
        try:
            return fn(request, *a, **kw)
        except ObjectNotFoundError:
            return JsonResponse({"ok": False, "message": _("Görev bulunamadı")}, status=404)
        except ConflictError:
            return JsonResponse({"ok": False, "message": _("Görev zaten güncellenmiş"),
                                 "reload": True}, status=409)
        except CoreError as exc:
            return JsonResponse({"ok": False, "message": str(exc) or _("Geçersiz istek")}, status=400)
    return wrapper


def _with_event(user, verb, task_id, undo):
    """Point the toast's undo at the activity log (POST /geri-al/<id>/) when an event exists."""
    ev = activity_sel.latest(user, verb, task_id)
    if undo and ev and activity_sel.can_undo(ev):
        return {**undo, "url": reverse("ui:undo", args=[ev.pk])}
    return undo


def _ok(message="", undo=None, **extra):
    return JsonResponse({"ok": True, "message": message, "undo": undo, **extra})


def _move_params(post):
    """Drag & drop target -> keyword args for move/update."""
    out = {}
    if post.get("priority", "").isdigit() and 1 <= int(post["priority"]) <= 4:
        out["priority"] = int(post["priority"])
    if "due_date" in post:
        out["due_date"] = _iso(post["due_date"])
    return out


@login_required
@require_POST
@json_errors
def task_action(request, task_id, action):
    user, P = request.user, request.POST
    today = timezone.localdate()
    if action == "complete":
        services.complete_task(user, task_id, expected_due_date=_iso(P.get("due")))
        undo = {"action": "uncomplete", "label": _("Geri al")}
        return _ok(_("Görev tamamlandı"), _with_event(user, "tasks.task.complete", task_id, undo))
    if action == "uncomplete":
        services.uncomplete_task(user, task_id)
        return _ok(_("Görev yeniden açıldı"))
    if action == "delete":
        services.delete_task(user, task_id)
        undo = {"action": "restore", "label": _("Geri al")}
        return _ok(_("Görev silindi"), _with_event(user, "tasks.task.delete", task_id, undo))
    if action == "restore":
        services.restore_task(user, task_id)
        return _ok(_("Görev geri yüklendi"))
    if action == "snooze":
        prev = queries.get_task(user, task_id).due_date
        services.snooze_task(user, task_id, _iso(P.get("to")) or today + timedelta(days=1))
        undo = {"action": "setdue", "label": _("Geri al"), "to": prev.isoformat() if prev else ""}
        return _ok(_("Yarına ertelendi"), _with_event(user, "tasks.task.snooze", task_id, undo))
    if action == "setdue":
        services.update_task(user, task_id, due_date=_iso(P.get("to")))
        return _ok(_("Tarih güncellendi"))
    if action == "myday":
        services.add_to_my_day(user, task_id)
        return _ok(_("Günüme eklendi"))
    if action == "move":
        fields = _move_params(P)
        if not fields:
            return JsonResponse({"ok": False, "message": _("Geçersiz istek")}, status=400)
        services.update_task(user, task_id, **fields)
        return _ok(_("Görev taşındı"))
    if action == "board":
        sec = P.get("section_id", "")
        services.move_task(user, task_id, section_id=int(sec) if sec.isdigit() else 0)
        return _ok(_("Görev taşındı"))
    if action == "focus":
        secs = max(0, min(int(P.get("seconds", "0") or 0), 6 * 3600))
        add_focus_time(user, task_id, secs)
        return _ok(_("Odak süresi kaydedildi"))
    return JsonResponse({"ok": False, "message": _("Bilinmeyen işlem")}, status=400)


def _detail_ctx(request, task):
    return {"task": task, "projects": list(queries.projects(request.user)),
            "all_labels": list(queries.labels(request.user)),
            "task_label_ids": {lab.id for lab in task.labels.all()}, "today": timezone.localdate()}


@login_required
@require_GET
def task_detail(request, task_id):
    try:
        task = queries.get_task(request.user, task_id)
    except ObjectNotFoundError:
        return HttpResponse(status=404)
    return render(request, "ui/_detail.html", _detail_ctx(request, task))


@login_required
@require_GET
def task_detail_page(request, task_id):
    task = queries.get_task(request.user, task_id)
    return page(request, "ui/detail_page.html", "task", title=task.title, **_detail_ctx(request, task))


@login_required
@require_POST
def task_save(request, task_id):
    P = request.POST
    fields = {
        "title": P.get("title", "").strip(), "description": P.get("description", ""),
        "due_date": _iso(P.get("due_date")), "priority": int(P.get("priority", 4) or 4),
        "estimate_min": int(P["estimate_min"]) if P.get("estimate_min", "").isdigit() else None,
        "project_id": int(P["project_id"]) if P.get("project_id", "").isdigit() else None,
    }
    try:
        fields["due_time"] = time.fromisoformat(P["due_time"]) if P.get("due_time") else None
    except ValueError:
        fields["due_time"] = None
    if "labels_present" in P:
        fields["label_ids"] = [int(x) for x in P.getlist("labels") if x.isdigit()]
    error = ""
    try:
        if not fields["title"]:
            raise CoreError(_("Başlık boş olamaz"))
        task = services.update_task(request.user, task_id, **fields)
    except ObjectNotFoundError:
        return HttpResponse(status=404)
    except CoreError as exc:
        error, task = str(exc), queries.get_task(request.user, task_id)
    ctx = _detail_ctx(request, queries.get_task(request.user, task.id))
    ctx.update(error=error, saved=not error)
    resp = render(request, "ui/_detail.html", ctx)
    if not error:
        resp["HX-Trigger"] = json.dumps({"todo:changed": {}, "todo:toast": {"message": _("Kaydedildi")}})
    return resp


@login_required
@require_POST
def quick_add(request):
    text = request.POST.get("text", "").strip()
    if not text:
        return JsonResponse({"ok": False, "message": _("Bir şey yazın")}, status=400)
    try:
        cid = uuid.UUID(request.POST.get("client_id", ""))
    except ValueError:
        cid = None
    try:
        task, created = services.quick_add(request.user, text, client_id=cid)
    except CoreError as exc:
        return JsonResponse({"ok": False, "message": str(exc)}, status=400)
    msg = _("Görev eklendi") if created else _("Bu görev zaten eklenmiş")
    return JsonResponse({"ok": True, "created": created, "task_id": task.id, "title": task.title,
                         "message": msg,
                         "undo": {"action": "delete", "label": _("Geri al")} if created else None})


def _first(obj, *names):
    for n in names:
        v = obj.get(n) if isinstance(obj, dict) else getattr(obj, n, None)
        if v not in (None, "", [], ()):
            return v
    return None


def build_badges(parsed):
    """Parser result -> [{kind, text}] for the live preview (shape tolerant)."""
    badges = []
    due = _first(parsed, "due_date", "date")
    if due:
        t = _first(parsed, "due_time", "time")
        badges.append({"kind": "date", "text": f"{due:%d.%m.%Y}" + (f" {t:%H:%M}" if t else "")
                       if hasattr(due, "strftime") else str(due)})
    pr = _first(parsed, "priority")
    if pr and int(pr) < 4:
        badges.append({"kind": f"p{int(pr)}", "text": f"P{int(pr)}"})
    proj = _first(parsed, "project_name", "project")
    if proj:
        badges.append({"kind": "project", "text": f"#{getattr(proj, 'name', proj)}"})
    for lab in _first(parsed, "labels", "label_names") or []:
        badges.append({"kind": "label", "text": f"@{getattr(lab, 'name', lab)}"})
    rec = _first(parsed, "recurrence_text", "recurrence")
    if rec:
        badges.append({"kind": "repeat", "text": str(rec)})
    est = _first(parsed, "estimate_min", "estimate")
    if est:
        badges.append({"kind": "estimate", "text": f"~{est} dk"})
    return badges


@login_required
@require_GET
def quick_preview(request):
    text = request.GET.get("text", "")
    title, badges = text.strip(), []
    if title:
        try:
            from apps.tasks.parsing import parse
            parsed = parse(text, timezone.localdate())
            title = _first(parsed, "title") or title
            badges = build_badges(parsed)
        except ImportError:
            pass
        except Exception:  # preview must never raise
            badges = []
    return render(request, "ui/_preview.html",
                  {"title": title, "badges": badges, "has_text": bool(text.strip())})


@login_required
@require_GET
def sidebar_counts(request):
    data = queries.counts(request.user, timezone.localdate())
    data["projects"] = {str(p.id): p.open_count for p in queries.projects(request.user)}
    return JsonResponse(data)


@login_required
@require_GET
def task_search_json(request):
    q = request.GET.get("q", "").strip()
    items = []
    if q:
        for t in list(queries.search(request.user, q))[:8]:
            items.append({"id": t.id, "label": t.title, "url": f"/gorev/{t.id}/", "kind": "task"})
        items += notes_sel.search_items(request.user, q, limit=5)
    return JsonResponse({"items": items})
