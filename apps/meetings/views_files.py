from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.errors import CoreError, ObjectNotFoundError

from . import chunks, selectors, services_files, storage, thumbs, transcription
from .views import meeting_or_404


def _err(request, exc, meeting_id):
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": False, "detail": str(exc)}, status=400)
    messages.error(request, str(exc))
    return redirect("meetings:detail", meeting_id=meeting_id)


def _att_or_404(user, meeting_id, att_id):
    try:
        return selectors.get_attachment(user, meeting_id, att_id)
    except ObjectNotFoundError:
        raise Http404 from None


@login_required
@require_POST
def upload(request, meeting_id):
    meeting_or_404(request.user, meeting_id)
    files = request.FILES.getlist("file")
    if not files:
        return _err(request, CoreError(_("Dosya seçilmedi")), meeting_id)
    out, transcribe = [], request.POST.get("transcribe", "1") != "0"
    try:
        for f in files[:20]:
            att, _created = services_files.add_upload(request.user, meeting_id, f, transcribe=transcribe)
            out.append({"id": att.pk, "name": att.original_name, "kind": att.kind})
    except CoreError as exc:
        return _err(request, exc, meeting_id)
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True, "files": out})
    messages.success(request, _("%(n)d dosya eklendi") % {"n": len(out)})
    return redirect("meetings:detail", meeting_id=meeting_id)


def _not_here(att):
    """Friendly 409 while the bytes of a synced attachment have not been downloaded yet."""
    if att.file_present:
        return None
    return HttpResponse(_("Dosya henüz indirilmedi; eşitleme bitince tekrar deneyin."), status=409,
                        content_type="text/plain; charset=utf-8")


def _headers(resp):
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
@require_GET
def download(request, meeting_id, att_id):
    att = _att_or_404(request.user, meeting_id, att_id)
    if (wait := _not_here(att)) is not None:
        return wait
    try:
        fh = open(storage.path_of(att.stored_name), "rb")
    except (OSError, ValueError):
        raise Http404 from None
    return _headers(FileResponse(fh, as_attachment=True, filename=att.original_name,
                                 content_type="application/octet-stream"))


@login_required
@require_GET
def thumb(request, meeting_id, att_id):
    att = _att_or_404(request.user, meeting_id, att_id)
    if att.kind != "image" or not att.file_present:
        raise Http404
    try:
        data = thumbs.jpeg(storage.path_of(att.stored_name), 1600 if request.GET.get("big") else 360)
    except Exception:
        raise Http404 from None
    return _headers(HttpResponse(data, content_type="image/jpeg"))


@login_required
@require_POST
def delete(request, meeting_id, att_id):
    _att_or_404(request.user, meeting_id, att_id)
    services_files.delete_attachment(request.user, meeting_id, att_id)
    messages.success(request, _("Dosya silindi"))
    return redirect("meetings:detail", meeting_id=meeting_id)


# ---- browser recording: resumable chunks -------------------------------------------------------
def _int(raw, default=-1):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return default


@login_required
def chunk(request, meeting_id):
    user = request.user
    meeting_or_404(user, meeting_id)
    try:
        if request.method == "GET":  # resume: which indexes does the server already have
            return JsonResponse({"ok": True, "received": chunks.received(user, meeting_id,
                                                                         request.GET.get("upload_id"))})
        if request.method != "POST":
            return HttpResponse(status=405)
        f = request.FILES.get("chunk")
        n = chunks.put(user, meeting_id, request.POST.get("upload_id"), _int(request.POST.get("index")),
                       f.read() if f else b"")
        return JsonResponse({"ok": True, "count": n})
    except CoreError as exc:
        return JsonResponse({"ok": False, "detail": str(exc)}, status=400)


@login_required
@require_POST
def finish(request, meeting_id):
    user, p = request.user, request.POST
    meeting_or_404(user, meeting_id)
    try:
        dur = float(p.get("duration", "")) if p.get("duration") else None
        att = chunks.finish(user, meeting_id, p.get("upload_id"), _int(p.get("total")),
                            name=p.get("name", "kayit"), duration=dur, client_id=p.get("upload_id"))
    except (CoreError, ValueError) as exc:
        return JsonResponse({"ok": False, "detail": str(exc)}, status=400)
    return JsonResponse({"ok": True, "id": att.pk})


# ---- recording panel (htmx partial, polled while transcribing) -----------------------------------
def _panel(request, meeting_id):
    meeting = meeting_or_404(request.user, meeting_id)
    recs = list(selectors.list_recordings(request.user, meeting_id))
    return render(request, "meetings/_recordings.html", {
        "meeting": meeting, "recordings": recs, "whisper_hint": transcription.unavailable_message(),
        "polling": any(r.status in transcription.ACTIVE for r in recs)})


@login_required
@require_GET
def panel(request, meeting_id):
    return _panel(request, meeting_id)


@login_required
@require_POST
def transcribe(request, meeting_id, rec_id):
    meeting_or_404(request.user, meeting_id)
    try:
        transcription.retry(request.user, meeting_id, rec_id)
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError as exc:
        messages.error(request, str(exc))
    return _panel(request, meeting_id)


@login_required
@require_POST
def insert(request, meeting_id, rec_id):
    meeting_or_404(request.user, meeting_id)
    try:
        transcription.append_to_notes(request.user, meeting_id, rec_id)
        messages.success(request, _("Transkript notlara eklendi"))
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError as exc:
        messages.error(request, str(exc))
    return redirect("meetings:detail", meeting_id=meeting_id)
