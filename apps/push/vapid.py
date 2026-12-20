"""VAPID key handling (py_vapid ships with pywebpush)."""
import base64
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from django.conf import settings
from py_vapid import Vapid


def generate() -> tuple[str, str]:
    """Return (private_pem, public_key_base64url)."""
    v = Vapid()
    v.generate_keys()
    pem = v.private_pem().decode()
    pub = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return pem, base64.urlsafe_b64encode(pub).rstrip(b"=").decode()


def private_key():
    """Vapid instance from settings.VAPID_PRIVATE_KEY (PEM text or path to a PEM file), else None."""
    raw = (settings.VAPID_PRIVATE_KEY or "").strip()
    if not raw:
        return None
    if "BEGIN" in raw:
        return Vapid.from_pem(raw.replace("\\n", "\n").encode())
    path = Path(raw)
    return Vapid.from_file(str(path)) if path.is_file() else None


def configured() -> bool:
    return bool(settings.VAPID_PUBLIC_KEY) and private_key() is not None
