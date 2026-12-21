"""django-q2 entry points."""
from . import chunks, transcription


def transcribe_job(recording_id) -> str:
    return transcription.transcribe(recording_id)


def cleanup() -> int:
    return chunks.discard_stale()
