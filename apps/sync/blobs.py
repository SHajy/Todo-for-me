"""Content-addressed file store (sha256) shared by every app that attaches binaries (meetings audio, files).

Typical use from another app::

    blob = blobs.store(user, data_or_fileobj, name="rec.m4a", content_type="audio/mp4")
    blob.sha256            # keep this in your own row
    with blobs.open_blob(user, sha) as fh: ...
The registry row (``SyncBlob``) syncs like any record; the BYTES move over /sync/v1/blob/<sha256>.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.db import transaction

from .models import SyncBlob

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
CHUNK = 1024 * 256
# callbacks ``fn(user, sha | None)`` run when bytes arrived from a peer (apps materialise their local files)
on_arrival: list = []
NAMESPACE = uuid.UUID("6f1c2f0e-6d3a-4a53-9d0e-3a1b5c7d9e11")


def root() -> Path:
    p = Path(getattr(settings, "SYNC_BLOB_DIR", None) or Path(settings.DATA_DIR) / "blobs")
    p.mkdir(parents=True, exist_ok=True)
    return p


def path_for(sha: str) -> Path:
    if not SHA_RE.match(sha):
        raise ValueError("bad sha256")
    return root() / sha[:2] / sha


def blob_uuid(user_id: int, sha: str) -> uuid.UUID:
    """Same bytes -> same record uuid on every device (so independent registrations merge)."""
    return uuid.uuid5(NAMESPACE, f"{user_id}:{sha}")


def _register(user, sha: str, size: int, name: str, content_type: str) -> SyncBlob:
    blob, _ = SyncBlob.objects.get_or_create(
        user=user, sha256=sha, defaults={"uuid": blob_uuid(user.pk, sha), "size": size, "name": name[:200],
                                         "content_type": content_type[:120]})
    if not blob.present:
        SyncBlob.objects.filter(pk=blob.pk).update(present=True, size=size)
        blob.present, blob.size = True, size
    return blob


def store(user, data, *, name: str = "", content_type: str = "") -> SyncBlob:
    """Save bytes (``bytes`` or a binary file object); returns the registry row."""
    tmp = root() / f".incoming-{uuid.uuid4().hex}"
    h, size = hashlib.sha256(), 0
    stream = [data] if isinstance(data, bytes | bytearray) else iter(lambda: data.read(CHUNK), b"")
    with tmp.open("wb") as out:
        for chunk in stream:
            h.update(chunk)
            out.write(chunk)
            size += len(chunk)
    return _finish(user, tmp, h.hexdigest(), size, name, content_type)


def _finish(user, tmp: Path, sha: str, size: int, name: str, content_type: str) -> SyncBlob:
    dest = path_for(sha)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp.replace(dest)
    with transaction.atomic():
        return _register(user, sha, size, name, content_type)


def notify_arrival(user, sha: str | None = None) -> None:
    for fn in on_arrival:
        fn(user, sha)


def store_verified(user, sha: str, chunks, *, size_hint: int = 0) -> SyncBlob:
    """Store a streamed upload/download; raises ValueError if the bytes do not hash to ``sha``."""
    tmp = root() / f".incoming-{uuid.uuid4().hex}"
    h, size = hashlib.sha256(), 0
    with tmp.open("wb") as out:
        for chunk in chunks:
            h.update(chunk)
            out.write(chunk)
            size += len(chunk)
    if h.hexdigest() != sha:
        tmp.unlink(missing_ok=True)
        raise ValueError("sha256 mismatch")
    meta = SyncBlob.objects.filter(user=user, sha256=sha).first()
    blob = _finish(user, tmp, sha, size, meta.name if meta else "", meta.content_type if meta else "")
    notify_arrival(user, sha)
    return blob


def has_bytes(sha: str) -> bool:
    try:
        return path_for(sha).is_file()
    except ValueError:
        return False


def open_blob(user, sha: str):
    if not SyncBlob.objects.filter(user=user, sha256=sha, present=True).exists() or not has_bytes(sha):
        raise FileNotFoundError(sha)
    return path_for(sha).open("rb")


def missing(user) -> list[SyncBlob]:
    """Registry rows whose bytes this device still has to download."""
    return [b for b in SyncBlob.objects.filter(user=user) if not has_bytes(b.sha256)]
