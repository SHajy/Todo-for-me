"""Files live under DATA_DIR/meetings with random names; user-supplied names are never used on disk."""
import os
import re
import secrets
import unicodedata
from pathlib import Path

from django.conf import settings

SAFE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp|gif|heic|webm|ogg|wav|mp3|m4a|flac|aac|bin)$")
M4A_BRANDS = (b"M4A ", b"M4B ", b"M4P ", b"3gp4", b"3gp5", b"3gp6", b"3ge6", b"3gg6", b"3g2a")
AUDIO_EXT_HINT = {".m4a", ".aac", ".3gp", ".mp4", ".m4b"}
HEIC_BRANDS = (b"heic", b"heix", b"mif1", b"msf1", b"heif", b"hevc")


def root() -> Path:
    path = Path(settings.DATA_DIR) / "meetings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def tmp_root() -> Path:
    path = Path(settings.DATA_DIR) / "meetings_tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sniff(head: bytes, name: str = "") -> tuple[str, str]:
    """(kind, ext) from magic bytes. The name only breaks the tie for generic MP4-family containers."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "webp"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "image", "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio", "wav"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio", "webm"
    if head.startswith(b"OggS"):
        return "audio", "ogg"
    if head.startswith(b"fLaC"):
        return "audio", "flac"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE6 == 0xE2):
        return "audio", "mp3"
    if len(head) > 1 and head[0] == 0xFF and head[1] & 0xF6 == 0xF0:
        return "audio", "aac"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in HEIC_BRANDS:
            return "image", "heic"
        if brand in M4A_BRANDS or os.path.splitext(name.lower())[1] in AUDIO_EXT_HINT:
            return "audio", "m4a"
    return "file", "bin"


def clean_name(name: str, default: str = "dosya") -> str:
    base = os.path.basename((name or "").replace("\\", "/"))
    base = "".join(c for c in unicodedata.normalize("NFC", base) if c.isprintable() and c not in '<>:"|?*\x7f')  # noqa: E501
    return base.strip(" .")[:200] or default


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
