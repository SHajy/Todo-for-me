import hashlib
import io
import logging

from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError

from . import conf, selectors, storage
from .models import MeetingAttachment, MeetingRecording

log = logging.getLogger(__name__)


def _limit_for(kind: str) -> int:
    return conf.max_audio_bytes() if kind == "audio" else conf.max_file_bytes()


def add_bytes(user, meeting_id, data: bytes, name: str, *, client_id=None, transcribe=True,
              duration=None) -> tuple[MeetingAttachment, bool]:
    """Store ``data`` as an attachment. Idempotent per client_id. Returns (attachment, created)."""
    meeting = selectors.get_meeting(user, meeting_id)
    existing = selectors.find_attachment_by_client_id(user, meeting.pk, client_id)
    if existing:
        return existing, False
    if not data:
        raise ValidationFailedError(_("Dosya boş"))
    kind, ext = storage.sniff(data[:16], name)
    if len(data) > _limit_for(kind):
        raise ValidationFailedError(_("Dosya çok büyük (en fazla %(mb)d MB)") % {
            "mb": _limit_for(kind) // (1024 * 1024)})
    stored = storage.write(data, ext)
    default = {"audio": "kayit", "image": "resim"}.get(kind, "dosya")
    try:
        with transaction.atomic():
            att = MeetingAttachment.objects.create(
                user=user, meeting=meeting, original_name=storage.clean_name(name, f"{default}.{ext}"),
                stored_name=stored, kind=kind, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                client_id=client_id)
            if kind == "audio":
                rec = MeetingRecording.objects.create(user=user, meeting=meeting, attachment=att,
                                                      duration=duration)
    except Exception:
        storage.remove(stored)
        raise
    if kind == "audio" and transcribe:
        from . import transcription
        transcription.queue(rec)
    return att, True


def add_upload(user, meeting_id, uploaded, **kw):
    if uploaded is None:
        raise ValidationFailedError(_("Dosya seçilmedi"))
    if uploaded.size > conf.max_audio_bytes():
        raise ValidationFailedError(_("Dosya çok büyük"))
    buf = io.BytesIO()
    for chunk in uploaded.chunks():
        buf.write(chunk)
    return add_bytes(user, meeting_id, buf.getvalue(), getattr(uploaded, "name", ""), **kw)


@transaction.atomic
def delete_attachment(user, meeting_id, attachment_id) -> None:
    att = selectors.get_attachment(user, meeting_id, attachment_id)
    MeetingRecording.objects.filter(attachment=att).delete()
    att.delete()
