"""Resumable chunked upload for browser recordings.

Chunks are kept in DATA_DIR/meetings_tmp/<sha1(user:upload_id)>/<index>. The client may ask which indexes
already arrived (resume after a dropped connection) and finishes with the total chunk count.
"""
import hashlib
import shutil
import time
import uuid
from pathlib import Path

from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError

from . import conf, selectors, services_files, storage

MAX_CHUNK = 8 * 1024 * 1024
MAX_CHUNKS = 5000
STALE_SECONDS = 24 * 3600


def _dir(user, meeting_id, upload_id) -> Path:
    try:
        uid = uuid.UUID(str(upload_id))
    except ValueError:
        raise ValidationFailedError(_("Yükleme kimliği geçersiz")) from None
    digest = hashlib.sha1(f"{user.pk}:{meeting_id}:{uid}".encode()).hexdigest()  # noqa: S324
    return storage.tmp_root() / digest


def received(user, meeting_id, upload_id) -> list[int]:
    selectors.get_meeting(user, meeting_id)
    d = _dir(user, meeting_id, upload_id)
    return sorted(int(p.name) for p in d.iterdir() if p.name.isdigit()) if d.is_dir() else []


def put(user, meeting_id, upload_id, index, data: bytes) -> int:
    selectors.get_meeting(user, meeting_id)
    if not isinstance(index, int) or not 0 <= index < MAX_CHUNKS:
        raise ValidationFailedError(_("Parça numarası geçersiz"))
    if not data or len(data) > MAX_CHUNK:
        raise ValidationFailedError(_("Parça boyutu geçersiz"))
    d = _dir(user, meeting_id, upload_id)
    d.mkdir(parents=True, exist_ok=True)
    if sum(p.stat().st_size for p in d.iterdir()) + len(data) > conf.max_audio_bytes():
        raise ValidationFailedError(_("Kayıt çok büyük"))
    part = d / f"{index}.part"
    part.write_bytes(data)
    part.replace(d / str(index))
    return len(received(user, meeting_id, upload_id))


def finish(user, meeting_id, upload_id, total, *, name="kayit", duration=None, client_id=None):
    selectors.get_meeting(user, meeting_id)
    d = _dir(user, meeting_id, upload_id)
    done = selectors.find_attachment_by_client_id(user, meeting_id, client_id)
    if done:  # finish retried after a lost response
        return done
    if not isinstance(total, int) or not 1 <= total <= MAX_CHUNKS:
        raise ValidationFailedError(_("Parça sayısı geçersiz"))
    missing = [i for i in range(total) if not (d / str(i)).is_file()]
    if missing:
        raise ValidationFailedError(_("Eksik parçalar: %(m)s") % {"m": ", ".join(map(str, missing[:20]))})
    data = b"".join((d / str(i)).read_bytes() for i in range(total))
    att, _created = services_files.add_bytes(user, meeting_id, data, name, client_id=client_id,
                                             duration=duration)
    shutil.rmtree(d, ignore_errors=True)
    return att


def discard_stale() -> int:
    n, now = 0, time.time()
    for d in storage.tmp_root().iterdir():
        if d.is_dir() and now - d.stat().st_mtime > STALE_SECONDS:
            shutil.rmtree(d, ignore_errors=True)
            n += 1
    return n
