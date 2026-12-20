import hashlib
import io
import logging
import mimetypes
import shutil

from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError
from apps.sync import blobs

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
                stored_name=stored, file_present=True, kind=kind, size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
                client_id=client_id)
            if kind == "audio":
                rec = MeetingRecording.objects.create(user=user, meeting=meeting, attachment=att,
                                                      duration=duration)
    except Exception:
        storage.remove(stored)
        raise
    register_blob(att)
    if kind == "audio" and transcribe:
        from . import transcription
        transcription.queue(rec)
    return att, True


def register_blob(att) -> None:
    """Make the file available to peers: content-addressed SyncBlob row (+ bytes) keyed by sha256."""
    with storage.path_of(att.stored_name).open("rb") as fh:
        blobs.store(att.user, fh, name=att.original_name,
                    content_type=mimetypes.guess_type(att.original_name)[0] or "application/octet-stream")


def materialize(user, sha: str | None = None) -> int:
    """Give synced attachment rows their local file once the blob bytes are on this device.

    A fresh random ``stored_name`` is made here (never synced), so the unique column cannot collide."""
    qs = MeetingAttachment.all_objects.filter(user=user, file_present=False)
    if sha:
        qs = qs.filter(sha256=sha)
    done = 0
    for att in qs:
        if not blobs.has_bytes(att.sha256):
            continue
        with blobs.path_for(att.sha256).open("rb") as fh:
            ext = storage.sniff(fh.read(16), att.original_name)[1]
        name = storage.write(b"", ext)
        shutil.copyfile(blobs.path_for(att.sha256), storage.path_of(name))
        MeetingAttachment.all_objects.filter(pk=att.pk).update(stored_name=name, file_present=True)
        done += 1
    return done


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
