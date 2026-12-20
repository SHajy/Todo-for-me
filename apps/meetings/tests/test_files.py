import io

import pytest
from django.urls import reverse

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.meetings import chunks, selectors, services_files, storage
from apps.meetings.models import MeetingRecording

from .conftest import WAV, png_bytes

pytestmark = pytest.mark.django_db


def test_sniff_uses_magic_not_name():
    assert storage.sniff(png_bytes()[:16], "evil.exe") == ("image", "png")
    assert storage.sniff(b"OggS" + b"\0" * 12) == ("audio", "ogg")
    assert storage.sniff(b"\x1a\x45\xdf\xa3" + b"\0" * 12) == ("audio", "webm")
    assert storage.sniff(b"ID3\x03" + b"\0" * 12) == ("audio", "mp3")
    assert storage.sniff(WAV[:16]) == ("audio", "wav")
    assert storage.sniff(b"\0\0\0\x20ftypM4A " + b"\0" * 4) == ("audio", "m4a")
    assert storage.sniff(b"\0\0\0\x20ftypisom" + b"\0" * 4, "a.m4a") == ("audio", "m4a")
    assert storage.sniff(b"\0\0\0\x20ftypheic" + b"\0" * 4) == ("image", "heic")
    assert storage.sniff(b"MZ\x90\0") == ("file", "bin")


def test_clean_name_strips_paths_and_junk():
    assert storage.clean_name("../../etc/pass<wd>.txt") == "passwd.txt"
    assert storage.clean_name("C:\\x\\y.pdf") == "y.pdf"
    assert storage.clean_name("") == "dosya"


def test_add_attachment_random_name_and_hash(user, meeting):
    att, created = services_files.add_bytes(user, meeting.pk, png_bytes(), "../foto.png")
    assert created and att.kind == "image" and att.original_name == "foto.png"
    assert storage.SAFE.match(att.stored_name) and att.stored_name != "foto.png"
    assert len(att.sha256) == 64 and storage.path_of(att.stored_name).read_bytes() == png_bytes()


def test_client_id_makes_upload_idempotent(user, meeting):
    import uuid
    cid = uuid.uuid4()
    a, c1 = services_files.add_bytes(user, meeting.pk, png_bytes(), "a.png", client_id=cid)
    b, c2 = services_files.add_bytes(user, meeting.pk, png_bytes(), "a.png", client_id=cid)
    assert a.pk == b.pk and c1 and not c2


def test_size_limit(user, meeting, settings):
    settings.MEETINGS_MAX_FILE_BYTES = 100
    with pytest.raises(ValidationFailedError):
        services_files.add_bytes(user, meeting.pk, b"x" * 101, "big.bin")
    with pytest.raises(ValidationFailedError):
        services_files.add_bytes(user, meeting.pk, b"", "empty.bin")


def test_audio_creates_recording_and_queues(user, meeting, monkeypatch):
    queued = []
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda rec: queued.append(rec.pk))
    att, _ = services_files.add_bytes(user, meeting.pk, WAV, "toplanti.wav", duration=12)
    rec = MeetingRecording.objects.get(attachment=att)
    assert queued == [rec.pk] and rec.duration == 12
    att2, _ = services_files.add_bytes(user, meeting.pk, WAV + b"1", "b.wav", transcribe=False)
    assert MeetingRecording.objects.get(attachment=att2).status == "none" and len(queued) == 1


def test_delete_attachment_hides_recording(user, meeting, monkeypatch):
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda rec: None)
    att, _ = services_files.add_bytes(user, meeting.pk, WAV, "a.wav")
    services_files.delete_attachment(user, meeting.pk, att.pk)
    assert not selectors.list_attachments(user, meeting.pk).exists()
    assert not selectors.list_recordings(user, meeting.pk).exists()


def test_other_user_attachment_not_found(user, other, meeting):
    att, _ = services_files.add_bytes(user, meeting.pk, png_bytes(), "a.png")
    with pytest.raises(ObjectNotFoundError):
        selectors.get_attachment(other, meeting.pk, att.pk)


def test_chunks_resume_and_finish(user, meeting, monkeypatch):
    import uuid
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda rec: None)
    up = str(uuid.uuid4())
    chunks.put(user, meeting.pk, up, 1, WAV[20:] + b"b")
    assert chunks.received(user, meeting.pk, up) == [1]
    with pytest.raises(ValidationFailedError):  # chunk 0 missing
        chunks.finish(user, meeting.pk, up, 2, client_id=up)
    chunks.put(user, meeting.pk, up, 0, WAV[:20])
    att = chunks.finish(user, meeting.pk, up, 2, name="k.wav", duration=3, client_id=up)
    assert att.kind == "audio" and storage.path_of(att.stored_name).read_bytes() == WAV + b"b"
    assert chunks.finish(user, meeting.pk, up, 2, client_id=up).pk == att.pk  # retried finish
    assert chunks.received(user, meeting.pk, up) == []


def test_chunk_validation_and_isolation(user, other, meeting):
    with pytest.raises(ValidationFailedError):
        chunks.put(user, meeting.pk, "not-a-uuid", 0, b"x")
    with pytest.raises(ValidationFailedError):
        chunks.put(user, meeting.pk, "11111111-1111-4111-8111-111111111111", 99999, b"x")
    with pytest.raises(ObjectNotFoundError):
        chunks.put(other, meeting.pk, "11111111-1111-4111-8111-111111111111", 0, b"x")


def test_http_chunk_endpoints(logged, meeting, monkeypatch):
    import uuid
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda rec: None)
    up = str(uuid.uuid4())
    r = logged.post(reverse("meetings:chunk", args=[meeting.pk]),
                    {"upload_id": up, "index": 0, "chunk": io.BytesIO(WAV)})
    assert r.json()["ok"]
    assert logged.get(reverse("meetings:chunk", args=[meeting.pk]), {"upload_id": up}).json()["received"] == [0]  # noqa: E501
    r = logged.post(reverse("meetings:finish", args=[meeting.pk]), {"upload_id": up, "total": 1, "duration": "2"})  # noqa: E501
    assert r.json()["ok"]
    bad = logged.post(reverse("meetings:finish", args=[meeting.pk]), {"upload_id": "x", "total": 1})
    assert bad.status_code == 400
