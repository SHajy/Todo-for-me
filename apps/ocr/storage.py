"""Files live under DATA_DIR/ocr with random names; user-supplied names are never used on disk."""
import re
import secrets
from pathlib import Path

from django.conf import settings

SAFE = re.compile(r"^[0-9a-f]{32}\.(pdf|jpg|png|webp|heic)$")


def root() -> Path:
    path = Path(settings.DATA_DIR) / "ocr"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sniff(head: bytes) -> tuple[str, str] | None:
    """(kind, ext) from magic bytes, never from the file name or declared content type."""
    if head.startswith(b"%PDF-"):
        return "pdf", "pdf"
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heif", b"hevc"):
        return "image", "heic"
    return None


def write(data: bytes, ext: str) -> str:
    name = f"{secrets.token_hex(16)}.{ext}"
    (root() / name).write_bytes(data)
    return name


def path_of(stored_name: str) -> Path:
    if not SAFE.match(stored_name):
        raise ValueError("bad stored name")
    return root() / stored_name


def remove(stored_name: str) -> None:
    try:
        path_of(stored_name).unlink(missing_ok=True)
    except ValueError:
        pass
