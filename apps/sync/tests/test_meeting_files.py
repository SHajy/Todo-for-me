"""Meeting attachment/recording files follow their rows to the other device through SyncBlob."""
import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from apps.meetings import services, services_files, storage, transcription
from apps.meetings.models import MeetingAttachment, MeetingRecording
from apps.meetings.tests.conftest import WAV, png_bytes
from apps.sync import blobs
from apps.sync import services as sync
from apps.sync.models import SyncBlob

from . import test_engine
from .helpers import DeviceTransport

pytestmark = pytest.mark.django_db
paired = test_engine.paired       # reuse the two-device pairing fixture


@pytest.fixture(autouse=True)
def _per_device_storage(paired, tmp_path, monkeypatch):
    dev = paired[0]

    def root():
        p = tmp_path / ("m-" + (dev.active or "A"))
        p.mkdir(exist_ok=True)
        return p
    monkeypatch.setattr(storage, "root", root)


def _sync(dev, pb):
    return sync.sync_with_peer(pb, DeviceTransport(dev, "B", "A", pb))


def _seed(dev, user):
    dev.use("A")
    m = services.create_meeting(user, title="Haftalık")
    img, _ = services_files.add_bytes(user, m.pk, png_bytes(), "foto.png")
    aud, _ = services_files.add_bytes(user, m.pk, WAV + b"x", "kayit.wav", transcribe=False, duration=3)
    rec = MeetingRecording.objects.get(attachment=aud)
    rec.status, rec.transcript, rec.language = "done", "merhaba", "tr"
    rec.save()
    return m, img, aud


def test_files_and_metadata_converge_with_fresh_local_names(paired, user):
    dev, pb, _pa = paired
    m, img, aud = _seed(dev, user)
    dev.use("B")
    res = _sync(dev, pb)
    assert res["ok"] and res["blobs_down"] == 2, res
    got = MeetingAttachment.objects.get(sha256=img.sha256)
    assert got.file_present and got.original_name == "foto.png" and got.kind == "image"
    assert storage.path_of(got.stored_name).read_bytes() == png_bytes()
    dev.use("A")
    assert got.stored_name != MeetingAttachment.objects.get(pk=img.pk).stored_name
    dev.use("B")
    rec = MeetingRecording.objects.get()
    assert rec.status == "done" and rec.transcript == "merhaba" and rec.attachment.file_present
    assert storage.path_of(rec.attachment.stored_name).read_bytes() == WAV + b"x"


def test_replay_is_idempotent_and_synced_done_transcript_not_requeued(paired, user, monkeypatch):
    dev, pb, _ = paired
    _seed(dev, user)
    dev.use("B")
    _sync(dev, pb)
    names = set(MeetingAttachment.objects.values_list("stored_name", flat=True))
    again = _sync(dev, pb)
    assert again["ok"] and again["blobs_down"] == 0
    assert set(MeetingAttachment.objects.values_list("stored_name", flat=True)) == names
    rec = MeetingRecording.objects.get()
    monkeypatch.setattr(transcription, "load_model", lambda: pytest.fail("must not transcribe"))
    assert transcription.transcribe(rec.pk) == "skipped"
    assert MeetingRecording.objects.get().status == "done"


def test_row_without_bytes_is_not_present_and_download_is_409(paired, user):
    dev, pb, _ = paired
    m, img, _aud = _seed(dev, user)
    dev.use("B")
    tr = DeviceTransport(dev, "B", "A", pb)
    from apps.sync import apply, wire
    dev.use("A")
    batch = wire.export_changes(user, 0, 500, exclude_source="")
    dev.use("B")
    batch["records"] = [r for r in batch["records"] if r["model"] != "sync.syncblob"]
    apply.apply_batch(user, batch, dev.ids["A"])
    att = MeetingAttachment.objects.get(sha256=img.sha256)
    assert not att.file_present and att.stored_name.startswith("pending-")
    rec = MeetingRecording.objects.get()
    assert transcription.transcribe(rec.pk) == "skipped"
    c = Client()
    c.force_login(user)
    url = reverse("meetings:download", args=[att.meeting_id, att.pk])
    assert c.get(url).status_code == 409
    assert c.get(reverse("meetings:thumb", args=[att.meeting_id, att.pk])).status_code == 404
    assert "henüz indirilmedi" in c.get(reverse("meetings:detail", args=[att.meeting_id])).content.decode()
    res = sync.sync_with_peer(pb, tr)           # blob phase now fetches the bytes and materialises
    assert res["ok"] and MeetingAttachment.objects.get(pk=att.pk).file_present
    assert c.get(url).status_code == 200


def test_tampered_bytes_rejected_and_other_users_never_served(paired, user):
    dev, pb, _ = paired
    _m, img, _ = _seed(dev, user)
    other = get_user_model().objects.create_user("zz", password="x" * 12)
    with pytest.raises(FileNotFoundError):
        blobs.open_blob(other, img.sha256)
    with pytest.raises(ValueError):
        blobs.store_verified(user, img.sha256, iter([b"tampered"]))
    assert SyncBlob.objects.filter(user=other).count() == 0
    assert blobs.has_bytes(img.sha256)


def test_tampered_download_over_the_wire_is_discarded(paired,
 user, monkeypatch):
    dev, pb, _ = paired
    _seed(dev, user)
    dev.use("B")
    tr = DeviceTransport(dev, "B", "A", pb)
    real = tr.request

    def evil(method, path, body=None, headers=None, stream=False):
        r = real(method, path, body, headers, stream)
        if path.startswith("/sync/v1/blob/") and method == "GET":
            r.body = b"X" * len(r.body)
        return r
    monkeypatch.setattr(tr, "request", evil)
    res = sync.sync_with_peer(pb, tr)
    assert not res["ok"] and "hash" in res["error"]
    assert not MeetingAttachment.objects.filter(file_present=True).exists()
