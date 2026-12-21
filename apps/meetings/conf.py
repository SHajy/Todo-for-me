"""Meeting module knobs: Django setting first, then environment variable, then default."""
import os
from pathlib import Path

from django.conf import settings


def _get(name, default):
    return getattr(settings, name, None) or os.environ.get(name) or default


def max_file_bytes() -> int:
    return int(_get("MEETINGS_MAX_FILE_BYTES", 25 * 1024 * 1024))


def max_audio_bytes() -> int:
    return int(_get("MEETINGS_MAX_AUDIO_BYTES", 300 * 1024 * 1024))


def whisper_model() -> str:
    return str(_get("WHISPER_MODEL", "small"))


def whisper_model_path() -> str:
    return str(_get("WHISPER_MODEL_PATH", ""))


def whisper_dir() -> Path:
    return Path(_get("WHISPER_DIR", Path(settings.DATA_DIR) / "whisper"))


def whisper_device() -> str:
    return str(_get("WHISPER_DEVICE", "cpu"))


def whisper_compute_type() -> str:
    return str(_get("WHISPER_COMPUTE_TYPE", "int8"))
