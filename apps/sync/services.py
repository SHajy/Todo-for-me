"""Sync engine: pull then push per peer (transactional per batch), plus pairing from the joining side."""
from __future__ import annotations

import json
import secrets
import time

import requests
from django.db import transaction
from django.utils import timezone

from . import auth, blob_sync, tracking
from .apply import BatchError, apply_batch
from .models import Device, Peer
from .transport import HttpTransport, SyncError
from .wire import VERSION, export_changes

PULL_LIMIT = 500
PUSH_LIMIT = 200


def _pull(peer: Peer, tr) -> int:
    key, applied, resets = str(peer.device_id), 0, 0
    cursor = int(peer.last_pulled_version.get(key, 0))
    while True:
        r = tr.request("GET", f"/sync/v1/changes?since={cursor}&limit={PULL_LIMIT}")
        if r.status_code != 200:
            raise SyncError(f"pull failed: HTTP {r.status_code}")
        data = r.json()
        if data.get("device_id") != key:
            raise SyncError("peer identity changed")
        if int(data.get("cursor", 0)) < cursor and resets == 0:   # peer database was reset: full resync
            cursor, resets = 0, 1
            continue
        try:
            with transaction.atomic():
                res = apply_batch(peer.user, data, key)
                peer.last_pulled_version = {**peer.last_pulled_version, key: int(data["cursor"])}
                peer.save(update_fields=["last_pulled_version"])
        except BatchError as exc:
            raise SyncError(str(exc)) from exc
        applied += res["applied"]
        cursor = int(data["cursor"])
        if not data.get("has_more"):
            return applied


def _push(peer: Peer, tr) -> int:
    me, sent = str(Device.get().device_id), 0
    since = peer.last_pushed_version
    while True:
        batch = export_changes(peer.user, since, PUSH_LIMIT, exclude_source=str(peer.device_id),
                               reconcile=False)
        if batch["records"]:
            body = json.dumps({"v": VERSION, "device_id": me, "records": batch["records"]}).encode()
            r = tr.request("POST", "/sync/v1/apply", body)
            if r.status_code != 200:
                raise SyncError(f"push failed: HTTP {r.status_code}")
            sent += len(batch["records"])
        since = batch["cursor"]
        Peer.objects.filter(pk=peer.pk).update(last_pushed_version=since)
        peer.last_pushed_version = since
        if not batch["has_more"]:
            return sent


def _measure_skew(peer: Peer) -> None:
    """Record peer clock offset; last-writer-wins merge relies on roughly aligned clocks."""
    try:
        t0 = time.time()
        r = requests.get(peer.base_url.rstrip("/") + "/sync/v1/hello", timeout=auth_timeout())
        t1 = time.time()
        now = float(r.json()["now"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return
    skew = int(round(now - (t0 + t1) / 2))
    Peer.objects.filter(pk=peer.pk).update(clock_skew_s=skew)


def sync_with_peer(peer: Peer, transport=None) -> dict:
    """Pull, push, then exchange blob bytes. Never raises for network trouble: see result['error']."""
    tr = transport or HttpTransport(peer)
    result = {"peer": peer.name, "ok": False, "pulled": 0, "pushed": 0, "error": ""}
    try:
        if not peer.base_url and transport is None:
            raise SyncError("peer has no address")
        if transport is None:
            _measure_skew(peer)
        tracking.reconcile(peer.user)
        result["pulled"] = _pull(peer, tr)
        result["pushed"] = _push(peer, tr)
        result.update(blob_sync.exchange(peer.user, tr))
        result["ok"] = True
    except (SyncError, requests.RequestException, OSError) as exc:
        result["error"] = str(exc)[:300]
    Peer.objects.filter(pk=peer.pk).update(
        last_error=result["error"], **({"last_sync_at": timezone.now()} if result["ok"] else {}))
    return result


def sync_all() -> list[dict]:
    return [sync_with_peer(p) for p in Peer.objects.exclude(base_url="").select_related("user")]


# ---- pairing: joining side -----------------------------------------------------------------
def join_pairing(user, code: str, my_base_url: str = "", *, post=None) -> Peer:
    """Use a code shown by another device. ``post(url, json) -> dict`` is injectable for tests."""
    data = auth.decode_code(code)
    me = Device.get()
    nonce_b = secrets.token_hex(16)
    body = {"offer_id": data["o"], "device_id": str(me.device_id), "name": me.name,
            "base_url": my_base_url, "nonce": nonce_b,
            "proof": auth.request_proof(data["s"], data["o"], str(me.device_id), nonce_b)}
    url = data["u"].rstrip("/") + "/sync/v1/pair"
    if post is None:
        try:
            resp = requests.post(url, json=body, timeout=auth_timeout())
            if resp.status_code != 200:
                raise SyncError(f"pairing refused: HTTP {resp.status_code}")
            reply = resp.json()
        except requests.RequestException as exc:
            raise SyncError(f"unreachable: {type(exc).__name__}") from exc
    else:
        reply = post(url, body)
    expected = auth.response_proof(data["s"], data["o"], data["d"], reply["nonce"], nonce_b)
    if reply.get("device_id") != data["d"] or reply.get("proof") != expected:
        raise SyncError("peer could not prove the pairing secret")
    key = auth.derive_key(data["s"], data["o"], reply["nonce"], nonce_b)
    peer, _ = Peer.objects.update_or_create(device_id=data["d"], defaults={
        "user": user, "name": (reply.get("name") or data.get("n") or "Device")[:80],
        "base_url": data["u"], "shared_key": key})
    return peer


def auth_timeout():
    return (3, 10)
