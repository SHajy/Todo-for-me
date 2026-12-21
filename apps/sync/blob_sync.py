"""Moving blob BYTES between peers (resumable download, upload of what the peer lacks)."""
from __future__ import annotations

from . import blobs
from .transport import SyncError


def _read(path):
    with path.open("rb") as fh:
        while chunk := fh.read(blobs.CHUNK):
            yield chunk


def download(user, transport, sha: str, size: int = 0) -> bool:
    part = blobs.root() / f".part-{sha}"
    have = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    r = transport.request("GET", f"/sync/v1/blob/{sha}", headers=headers, stream=True)
    if r.status_code == 404:
        return False
    if r.status_code not in (200, 206):
        raise SyncError(f"blob download failed: HTTP {r.status_code}")
    if r.status_code == 200:
        have = 0
    with part.open("ab" if have else "wb") as out:
        for chunk in r.chunks():
            out.write(chunk)
    try:
        blobs.store_verified(user, sha, _read(part))
    except ValueError:
        part.unlink(missing_ok=True)       # corrupt partial: restart from zero next time
        raise SyncError("blob hash mismatch") from None
    part.unlink(missing_ok=True)
    return True


def upload(user, transport, sha: str) -> None:
    data = blobs.path_for(sha).read_bytes()
    r = transport.request("PUT", f"/sync/v1/blob/{sha}", data, {"Content-Type": "application/octet-stream"})
    if r.status_code not in (200, 201):
        raise SyncError(f"blob upload failed: HTTP {r.status_code}")


def exchange(user, transport) -> dict:
    got = sent = 0
    for b in blobs.missing(user):
        got += 1 if download(user, transport, b.sha256, b.size) else 0
    r = transport.request("GET", "/sync/v1/blobs/missing")
    if r.status_code == 200:
        for sha in r.json().get("missing", []):
            if blobs.has_bytes(sha):
                upload(user, transport, sha)
                sent += 1
    blobs.notify_arrival(user)      # also covers rows whose bytes were already here (same sha)
    return {"blobs_down": got, "blobs_up": sent}
