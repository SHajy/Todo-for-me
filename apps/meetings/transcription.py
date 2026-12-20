"""Local, offline speech-to-text with faster-whisper. No cloud, no network at transcription time.

The model must already be on disk: WHISPER_MODEL_PATH (a directory) or the cache filled by the
`whisper_indir` command. A missing model sets the recording to `unavailable` (never a crash).
"""
import logging
import threading
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import ConflictError, ValidationFailedError

from . import conf, selectors, storage
from .models import MeetingRecording

log = logging.getLogger(__name__)
STALE_PROCESSING = timedelta(hours=2)
ACTIVE = ("queued", "processing")
_model = None
_lock = threading.Lock()


class ModelUnavailable(Exception):
    """Model cannot be loaded (missing files, no faster-whisper, offline)."""


def unavailable_message() -> str:
    return _("Model indirilemedi / çevrimdışı model yolu: WHISPER_MODEL_PATH")


def model_source() -> str:
    return conf.whisper_model_path() or conf.whisper_model()


def load_model():
    """Loaded lazily and cached. Offline only: local_files_only=True."""
    global _model
    with _lock:
        if _model is None:
            try:
                from faster_whisper import WhisperModel
                _model = WhisperModel(model_source(), device=conf.whisper_device(),
                                      compute_type=conf.whisper_compute_type(),
                                      download_root=str(conf.whisper_dir()), local_files_only=True)
            except Exception as exc:
                log.warning("whisper model unavailable: %s", type(exc).__name__)
                raise ModelUnavailable(type(exc).__name__) from None
        return _model


def reset_model() -> None:
    global _model
    _model = None


def queue(recording: MeetingRecording) -> None:
    """Mark queued and hand over to django-q2. Failure to enqueue leaves a retryable `failed`."""
    from django_q.tasks import async_task
    MeetingRecording.objects.filter(pk=recording.pk).update(status="queued", error="")
    recording.status, recording.error = "queued", ""
    try:
        async_task("apps.meetings.jobs.transcribe_job", recording.pk, timeout=6 * 3600,
                   task_name=f"meetings-transcribe-{recording.pk}")
    except Exception as exc:
        log.warning("cannot queue transcription: %s", type(exc).__name__)
        MeetingRecording.objects.filter(pk=recording.pk).update(
            status="failed", error=_("Sıraya alınamadı; yeniden deneyin."))


def retry(user, meeting_id, recording_id) -> MeetingRecording:
    rec = selectors.get_recording(user, meeting_id, recording_id)
    stale = rec.status == "processing" and timezone.now() - rec.updated_at > STALE_PROCESSING
    if rec.status in ACTIVE and not stale:
        raise ConflictError(_("Yazıya çevirme zaten sürüyor"))
    if not rec.attachment.file_present:
        raise ConflictError(_("Ses dosyası bu cihaza henüz indirilmedi"))
    queue(rec)
    rec.refresh_from_db()
    return rec


def _claim(recording_id) -> bool:
    return bool(MeetingRecording.objects.filter(pk=recording_id).exclude(
        status__in=["processing", "done"]).update(status="processing", error="",
                                                  updated_at=timezone.now()))


def transcribe(recording_id) -> str:
    """Run one transcription; returns the final status. Safe to call twice (second call is a no-op).

    Only ever started by ``queue`` on the device that holds the audio; a transcript that arrived by sync
    (status ``done``) is never re-run, and a recording whose audio is not on this device is skipped."""
    if MeetingRecording.all_objects.filter(pk=recording_id, attachment__file_present=False).exists():
        return "skipped"
    if not _claim(recording_id):
        return "skipped"
    rec = MeetingRecording.all_objects.select_related("attachment").get(pk=recording_id)
    if rec.deleted_at or rec.attachment.deleted_at:
        return "skipped"
    try:
        model = load_model()
    except ModelUnavailable:
        _finish(rec, "unavailable", error=unavailable_message())
        return "unavailable"
    try:
        path = storage.path_of(rec.attachment.stored_name)
        segments, info = model.transcribe(str(path), vad_filter=True, beam_size=5)
        parts = [{"start": round(float(s.start), 2), "end": round(float(s.end), 2), "text": s.text.strip()}
                 for s in segments if s.text.strip()]
    except Exception as exc:
        log.warning("transcription failed for %s: %s", recording_id, type(exc).__name__)
        _finish(rec, "failed", error=_("Ses dosyası yazıya çevrilemedi; yeniden deneyebilirsiniz."))
        return "failed"
    _finish(rec, "done", transcript="\n".join(p["text"] for p in parts), segments=parts,
            language=getattr(info, "language", "") or "",
            duration=getattr(info, "duration", None) or rec.duration)
    return "done"


@transaction.atomic
def _finish(rec, status, **fields):
    for k, v in fields.items():
        setattr(rec, k, v)
    rec.status = status
    rec.save()


def format_transcript(rec: MeetingRecording) -> str:
    lines = []
    for seg in rec.segments or []:
        t = int(seg.get("start", 0))
        lines.append(f"[{t // 60:02d}:{t % 60:02d}] {seg.get('text', '')}")
    return "\n".join(lines) or rec.transcript


def append_to_notes(user, meeting_id, recording_id):
    """Insert the transcript as an editable section at the end of the notes ("Notlara ekle")."""
    from . import services
    rec = selectors.get_recording(user, meeting_id, recording_id)
    if rec.status != "done" or not rec.transcript:
        raise ValidationFailedError(_("Henüz transkript yok"))
    meeting = selectors.get_meeting(user, meeting_id)
    block = f"\n\n## {_('Transkript')} ({rec.attachment.original_name})\n\n{format_transcript(rec)}\n"
    meeting = services.update_meeting(user, meeting.pk, notes=(meeting.notes.rstrip() + block).lstrip("\n"))
    MeetingRecording.objects.filter(pk=rec.pk).update(inserted_at=timezone.now())
    return meeting
