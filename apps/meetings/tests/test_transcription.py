from types import SimpleNamespace

import pytest

from apps.core.errors import ConflictError
from apps.meetings import conf, selectors, services, services_files, transcription
from apps.meetings.models import MeetingRecording

from .conftest import WAV

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fresh_model():
    transcription.reset_model()
    yield
    transcription.reset_model()


@pytest.fixture
def rec(user, meeting, monkeypatch):
    monkeypatch.setattr("django_q.tasks.async_task", lambda *a, **k: None)
    att, _ = services_files.add_bytes(user, meeting.pk, WAV, "k.wav")
    return MeetingRecording.objects.get(attachment=att)


class FakeModel:
    def transcribe(self, path, **kw):
        segs = [SimpleNamespace(start=0.0, end=2.5, text=" Merhaba "), SimpleNamespace(start=65.0, end=70, text="Kararlar"),  # noqa: E501
                SimpleNamespace(start=71, end=72, text="  ")]
        return iter(segs), SimpleNamespace(language="tr", duration=72.0)


def test_transcribe_success_with_mocked_whisper(rec, monkeypatch):
    monkeypatch.setattr(transcription, "load_model", lambda: FakeModel())
    assert transcription.transcribe(rec.pk) == "done"
    rec.refresh_from_db()
    assert rec.status == "done" and rec.language == "tr" and rec.duration == 72.0
    assert rec.transcript == "Merhaba\nKararlar"
    assert rec.segments[1] == {"start": 65.0, "end": 70.0, "text": "Kararlar"}
    assert transcription.transcribe(rec.pk) == "skipped"  # already done


def test_whisper_model_called_offline_and_with_env_config(monkeypatch, settings, tmp_path):
    calls = {}

    class Spy:
        def __init__(self, source, **kw):
            calls.update(source=source, **kw)

    import faster_whisper
    monkeypatch.setattr(faster_whisper, "WhisperModel", Spy)
    settings.WHISPER_MODEL = "tiny"
    settings.WHISPER_MODEL_PATH = str(tmp_path)
    transcription.load_model()
    assert calls["source"] == str(tmp_path) and calls["local_files_only"] is True
    assert calls["device"] == "cpu" and calls["compute_type"] == "int8"
    assert conf.whisper_model() == "tiny"


def test_missing_model_marks_unavailable(rec, monkeypatch, settings, tmp_path):
    settings.WHISPER_MODEL_PATH = str(tmp_path / "yok")
    assert transcription.transcribe(rec.pk) == "unavailable"
    rec.refresh_from_db()
    assert rec.status == "unavailable" and "WHISPER_MODEL_PATH" in rec.error


def test_decode_failure_marks_failed_without_leaking(rec, monkeypatch):
    class Broken:
        def transcribe(self, *a, **k):
            raise RuntimeError("/secret/path exploded")
    monkeypatch.setattr(transcription, "load_model", lambda: Broken())
    assert transcription.transcribe(rec.pk) == "failed"
    rec.refresh_from_db()
    assert "secret" not in rec.error and rec.status == "failed"


def test_retry_requeues_but_not_while_active(user, meeting, rec, monkeypatch):
    queued = []
    monkeypatch.setattr(transcription, "queue", lambda r: (queued.append(r.pk),
                        MeetingRecording.objects.filter(pk=r.pk).update(status="queued")))
    MeetingRecording.objects.filter(pk=rec.pk).update(status="failed")
    transcription.retry(user, meeting.pk, rec.pk)
    assert queued == [rec.pk]
    with pytest.raises(ConflictError):
        transcription.retry(user, meeting.pk, rec.pk)


def test_queue_uses_django_q(rec, monkeypatch):
    seen = {}
    monkeypatch.setattr("django_q.tasks.async_task", lambda *a, **k: seen.update(args=a, kw=k))
    transcription.queue(rec)
    assert seen["args"] == ("apps.meetings.jobs.transcribe_job", rec.pk) and seen["kw"]["timeout"] > 120
    rec.refresh_from_db()
    assert rec.status == "queued"


def test_append_to_notes(user, meeting, rec):
    MeetingRecording.objects.filter(pk=rec.pk).update(
        status="done", transcript="Merhaba", segments=[{"start": 65, "end": 70, "text": "Merhaba"}])
    services.update_meeting(user, meeting.pk, notes="Önceki")
    m = transcription.append_to_notes(user, meeting.pk, rec.pk)
    assert m.notes.startswith("Önceki") and "[01:05] Merhaba" in m.notes and "## " in m.notes
    assert selectors.get_recording(user, meeting.pk, rec.pk).inserted_at


def test_append_requires_done(user, meeting, rec):
    from apps.core.errors import ValidationFailedError
    with pytest.raises(ValidationFailedError):
        transcription.append_to_notes(user, meeting.pk, rec.pk)
