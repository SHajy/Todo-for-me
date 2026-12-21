from datetime import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError, ObjectNotFoundError
from apps.notes.markdown import render
from apps.projects import selectors as project_selectors
from apps.ui.shell import page

from . import selectors, services, services_actions, transcription


def meeting_or_404(user, meeting_id):
    try:
        return selectors.get_meeting(user, meeting_id)
    except ObjectNotFoundError:
        raise Http404 from None


def _local(user, dt):
    return dt.astimezone(services.user_tz(user)).strftime("%Y-%m-%dT%H:%M") if dt else ""


def _parse_dt(user, raw):
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw).replace(tzinfo=services.user_tz(user))
    except ValueError:
        raise CoreError(_("Tarih geçersiz")) from None


@login_required
def index(request):
    user = request.user
    return page(request, "meetings/index.html", "meetings", title=_("Toplantılar"),
                upcoming=selectors.upcoming(user)[:50], past=selectors.past(user)[:30])


@login_required
@require_POST
def create(request):
    try:
        meeting = services.quick_create(request.user, request.POST.get("text", ""))
    except CoreError as exc:
        messages.error(request, str(exc))
        return redirect("meetings:index")
    return redirect("meetings:detail", meeting_id=meeting.pk)


@login_required
def detail(request, meeting_id):
    user = request.user
    meeting = meeting_or_404(user, meeting_id)
    atts = list(selectors.list_attachments(user, meeting.pk))
    recs = list(selectors.list_recordings(user, meeting.pk))
    return page(request, "meetings/detail.html", "meetings", title=meeting.title, meeting=meeting,
                images=[a for a in atts if a.kind == "image"],
                files=[a for a in atts if a.kind == "file"],
                recordings=recs, polling=any(r.status in transcription.ACTIVE for r in recs),
                action_lines=services_actions.panel(user, meeting),
                projects=project_selectors.list_projects(user),
                starts_local=_local(user, meeting.starts_at), ends_local=_local(user, meeting.ends_at),
                whisper_hint=transcription.unavailable_message())


@login_required
@require_POST
def save(request, meeting_id):
    user, p = request.user, request.POST
    meeting_or_404(user, meeting_id)
    try:
        fields = {"title": p.get("title", ""), "location": p.get("location", ""),
                  "participants": p.get("participants", ""), "agenda": p.get("agenda", ""),
                  "notes": p.get("notes", ""), "starts_at": _parse_dt(user, p.get("starts_at")),
                  "ends_at": _parse_dt(user, p.get("ends_at")),
                  "project_id": int(p["project"]) if p.get("project", "").isdigit() else None}
        if p.get("status") in ("planned", "done"):
            fields["status"] = p["status"]
        services.update_meeting(user, meeting_id, **fields)
        messages.success(request, _("Kaydedildi"))
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError as exc:
        messages.error(request, str(exc))
    return redirect("meetings:detail", meeting_id=meeting_id)


@login_required
@require_POST
def delete(request, meeting_id):
    meeting_or_404(request.user, meeting_id)
    services.delete_meeting(request.user, meeting_id)
    messages.success(request, _("Toplantı silindi"))
    return redirect("meetings:index")


@login_required
@require_POST
def preview(request):
    resp = HttpResponse(render(request.POST.get("text", "")[:20000]))
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
@require_POST
def make_tasks(request, meeting_id):
    meeting_or_404(request.user, meeting_id)
    keys = request.POST.getlist("key") or None
    try:
        tasks = services_actions.create_tasks_from_notes(request.user, meeting_id, keys)
        messages.success(request, _("%(n)d görev oluşturuldu") % {"n": len(tasks)})
    except CoreError as exc:
        messages.error(request, str(exc))
    return redirect("meetings:detail", meeting_id=meeting_id)


@login_required
@require_POST
def remind(request, meeting_id):
    meeting_or_404(request.user, meeting_id)
    raw = request.POST.get("minutes", "30")
    try:
        services.create_reminder(request.user, meeting_id, int(raw) if raw.isdigit() else 30)
        messages.success(request, _("Hatırlatıcı ayarlandı"))
    except CoreError as exc:
        messages.error(request, str(exc))
    return redirect("meetings:detail", meeting_id=meeting_id)
