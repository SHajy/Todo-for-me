"""Machine endpoints (/sync/v1/*). Signed requests only; CSRF-exempt (no cookies involved)."""
from __future__ import annotations

import json
import re
import time

from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from . import auth, blobs
from .apply import BatchError, apply_batch
from .models import Device, SyncBlob
from .wire import DEFAULT_LIMIT, VERSION, export_changes

MAX_BODY = 32 * 1024 * 1024
RECONCILE_EVERY = 10.0   # seconds; module-level so tests can zero it
_last_reconcile: dict[int, float] = {}


def _err(msg: str, status: int = 400):
    return JsonResponse({"error": msg}, status=status)


@require_http_methods(["GET"])
def hello(request):
    d = Device.get()
    return JsonResponse({"v": VERSION, "device_id": str(d.device_id), "name": d.name,
                         "now": time.time()})


@csrf_exempt
@require_http_methods(["POST"])
def pair(request):
    try:
        reply = auth.accept_pairing(json.loads(request.body or b"{}"))
    except (PermissionError, ValueError):
        return _err("invalid or expired code", 403)
    return JsonResponse(reply)


@auth.signed_required
@require_http_methods(["GET"])
def changes(request):
    try:
        since = max(0, int(request.GET.get("since", 0)))
        limit = int(request.GET.get("limit", DEFAULT_LIMIT))
    except ValueError:
        return _err("bad since/limit")
    user = request.sync_user
    due = time.monotonic() - _last_reconcile.get(user.pk, -1e9) >= RECONCILE_EVERY
    if due:
        _last_reconcile[user.pk] = time.monotonic()
    return JsonResponse(export_changes(user, since, limit, reconcile=due,
                                        exclude_source=str(request.sync_peer.device_id)))


@auth.signed_required
@require_http_methods(["POST"])
def apply(request):
    if len(request.body) > MAX_BODY:
        return _err("batch too large", 413)
    try:
        payload = json.loads(request.body or b"{}")
        result = apply_batch(request.sync_user, payload, str(request.sync_peer.device_id))
    except (ValueError, BatchError) as exc:
        return _err(str(exc))
    return JsonResponse({"v": VERSION, "device_id": str(Device.get().device_id), **result})


# ---- blobs --------------------------------------------------------------------------------
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _slice(path, start: int, end: int, chunk: int = 262144):
    with path.open("rb") as fh:
        fh.seek(start)
        left = end - start + 1
        while left > 0:
            data = fh.read(min(chunk, left))
            if not data:
                break
            left -= len(data)
            yield data


def _get_blob(request, sha: str):
    user = request.sync_user
    if not SyncBlob.objects.filter(user=user, sha256=sha).exists() or not blobs.has_bytes(sha):
        return _err("not found", 404)
    path = blobs.path_for(sha)
    size = path.stat().st_size
    start, end, status = 0, size - 1, 200
    if m := RANGE.match(request.headers.get("Range", "")):
        a, b = m.groups()
        start = int(a) if a else max(0, size - int(b or 0))
        end = min(int(b), size - 1) if (a and b) else size - 1
        if start >= size or start > end:
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        status = 206
    if request.method == "HEAD":
        resp = HttpResponse(status=200)
    else:
        resp = StreamingHttpResponse(_slice(path, start, end), status=status)
    resp["Content-Type"] = "application/octet-stream"
    resp["Content-Length"] = str(end - start + 1)
    resp["Accept-Ranges"] = "bytes"
    resp["X-Blob-Size"] = str(size)
    if status == 206:
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    return resp


def _put_blob(request, sha: str):
    user = request.sync_user
    if not SyncBlob.objects.filter(user=user, sha256=sha).exists():
        return _err("unknown blob (sync records first)", 404)
    try:
        chunks = iter(lambda: request.read(262144), b"")
        blobs.store_verified(user, sha, chunks)
    except ValueError:
        return _err("sha256 mismatch", 400)
    return JsonResponse({"ok": True}, status=201)


@auth.signed_required
@require_http_methods(["GET", "HEAD", "PUT"])
def blob(request, sha: str):
    if not blobs.SHA_RE.match(sha):
        return _err("bad sha256")
    return _put_blob(request, sha) if request.method == "PUT" else _get_blob(request, sha)


@auth.signed_required
@require_http_methods(["GET"])
def blobs_missing(request):
    return JsonResponse({"missing": [b.sha256 for b in blobs.missing(request.sync_user)]})


