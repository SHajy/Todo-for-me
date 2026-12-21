"""Device-to-device authentication: one-time pairing code -> shared key -> HMAC-signed requests."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta
from functools import wraps

from django.http import JsonResponse
from django.utils import timezone

from .models import Device, PairingOffer, Peer

MAX_SKEW = 300          # seconds a signed request stays valid
OFFER_TTL = timedelta(minutes=10)
MAX_FAILURES = 5
CODE_PREFIX = "todopair1."
H_DEVICE, H_TS, H_SIG = "X-Sync-Device", "X-Sync-Timestamp", "X-Sync-Signature"


def _hmac(key: bytes | str, *parts: str) -> str:
    key = key.encode() if isinstance(key, str) else key
    return hmac.new(key, "|".join(parts).encode(), hashlib.sha256).hexdigest()


# ---- signing ------------------------------------------------------------------------------
def sign(key: str, method: str, path: str, ts: str, body: bytes) -> str:
    """HMAC-SHA256(key_bytes, METHOD "\\n" path_and_query "\\n" ts "\\n" sha256hex(body)); key is hex."""
    msg = f"{method.upper()}\n{path}\n{ts}\n{hashlib.sha256(body).hexdigest()}"
    return hmac.new(bytes.fromhex(key), msg.encode(), hashlib.sha256).hexdigest()


def signed_headers(peer_key: str, my_device: str, method: str, path: str, body: bytes = b"") -> dict:
    ts = str(int(time.time()))
    return {H_DEVICE: my_device, H_TS: ts, H_SIG: sign(peer_key, method, path, ts, body)}


def signed_required(view):
    """Authenticate a sync request (sets request.sync_peer / sync_user). CSRF-exempt by design."""
    @wraps(view)
    def wrapper(request, *a, **kw):
        dev, ts, sig = (request.headers.get(h, "") for h in (H_DEVICE, H_TS, H_SIG))
        peer = Peer.objects.filter(device_id=dev).select_related("user").first() if _is_uuid(dev) else None
        if peer is None or not ts.isdigit() or abs(time.time() - int(ts)) > MAX_SKEW:
            return JsonResponse({"error": "unauthorized"}, status=401)
        body = b"" if request.method == "PUT" else request.body   # PUT: streamed blob, sha256-checked
        expected = sign(peer.shared_key, request.method, request.get_full_path(), ts, body)
        if not hmac.compare_digest(expected, sig):
            return JsonResponse({"error": "unauthorized"}, status=401)
        request.sync_peer, request.sync_user = peer, peer.user
        return view(request, *a, **kw)
    wrapper.csrf_exempt = True
    return wrapper


def _is_uuid(text: str) -> bool:
    import uuid
    try:
        uuid.UUID(text)
        return True
    except ValueError:
        return False


# ---- pairing ------------------------------------------------------------------------------
def create_offer(user) -> PairingOffer:
    return PairingOffer.objects.create(user=user, secret=secrets.token_hex(16),
                                       expires_at=timezone.now() + OFFER_TTL)


def encode_code(offer: PairingOffer, base_url: str) -> str:
    dev = Device.get()
    raw = json.dumps({"u": base_url, "o": str(offer.offer_id), "s": offer.secret,
                      "d": str(dev.device_id), "n": dev.name}, separators=(",", ":"))
    return CODE_PREFIX + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_code(code: str) -> dict:
    code = (code or "").strip()
    if not code.startswith(CODE_PREFIX):
        raise ValueError("not a pairing code")
    body = code[len(CODE_PREFIX):]
    data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if not all(k in data for k in ("u", "o", "s", "d")):
        raise ValueError("incomplete pairing code")
    return data


def derive_key(secret: str, offer_id: str, nonce_a: str, nonce_b: str) -> str:
    return _hmac(secret, "key", offer_id, nonce_a, nonce_b)


def request_proof(secret: str, offer_id: str, device_b: str, nonce_b: str) -> str:
    return _hmac(secret, "pair-req", offer_id, device_b, nonce_b)


def response_proof(secret: str, offer_id: str, device_a: str, nonce_a: str, nonce_b: str) -> str:
    return _hmac(secret, "pair-res", offer_id, device_a, nonce_a, nonce_b)


def accept_pairing(data: dict) -> dict:
    """Host side (device that showed the code). Raises PermissionError on any failure."""
    offer = PairingOffer.objects.filter(offer_id=data.get("offer_id") if _is_uuid(
        str(data.get("offer_id"))) else None).select_related("user").first()
    if offer is None or offer.used_at or offer.expires_at < timezone.now() or offer.failures >= MAX_FAILURES:
        raise PermissionError("invalid or expired code")
    dev_b, nonce_b = str(data.get("device_id", "")), str(data.get("nonce", ""))
    ok = (_is_uuid(dev_b) and 8 <= len(nonce_b) <= 64 and hmac.compare_digest(
        request_proof(offer.secret, str(offer.offer_id), dev_b, nonce_b), str(data.get("proof", ""))))
    if not ok:
        PairingOffer.objects.filter(pk=offer.pk).update(failures=offer.failures + 1)
        raise PermissionError("invalid or expired code")
    me = Device.get()
    nonce_a = secrets.token_hex(16)
    key = derive_key(offer.secret, str(offer.offer_id), nonce_a, nonce_b)
    Peer.objects.update_or_create(device_id=dev_b, defaults={
        "user": offer.user, "name": str(data.get("name", ""))[:80] or "Device",
        "base_url": str(data.get("base_url", ""))[:300], "shared_key": key})
    PairingOffer.objects.filter(pk=offer.pk).update(used_at=timezone.now())
    return {"device_id": str(me.device_id), "name": me.name, "nonce": nonce_a,
            "proof": response_proof(offer.secret, str(offer.offer_id), str(me.device_id), nonce_a, nonce_b)}
