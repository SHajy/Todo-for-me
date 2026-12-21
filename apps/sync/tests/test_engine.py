import pytest

from apps.sync import blobs, services
from apps.sync.models import Peer, SyncBlob
from apps.tasks import services as tsvc
from apps.tasks.models import Task

from .helpers import DeviceTransport, pair_devices

pytestmark = pytest.mark.django_db


@pytest.fixture
def paired(dev, user, tmp_path, monkeypatch):
    monkeypatch.setattr(blobs, "root", lambda: _dir(tmp_path, dev))
    dev.use("B")
    dev.use("A")
    pb, pa = pair_devices(dev, "A", "B")     # B joined A's code
    dev.use("B")
    return dev, pb, pa


def _dir(tmp_path, dev):
    p = tmp_path / (dev.active or "A")
    p.mkdir(exist_ok=True)
    return p


def test_pairing_establishes_shared_key(paired):
    dev, pb, pa = paired
    assert pb.shared_key == pa.shared_key and len(pb.shared_key) == 64
    assert str(pb.device_id) == dev.ids["A"] and str(pa.device_id) == dev.ids["B"]
    assert pb.base_url == "http://a.lan:8000"


def test_pull_then_push_converges_and_cursors_advance(paired, user):
    dev, pb, _ = paired
    tr = DeviceTransport(dev, "B", "A", pb)
    dev.use("A")
    tsvc.create_task(user, title="from A")
    dev.use("B")
    tsvc.create_task(user, title="from B")
    res = services.sync_with_peer(pb, tr)
    assert res["ok"] and res["pulled"] >= 1 and res["pushed"] >= 1
    assert sorted(Task.objects.values_list("title", flat=True)) == ["from A", "from B"]
    dev.use("A")
    assert sorted(Task.objects.values_list("title", flat=True)) == ["from A", "from B"]
    dev.use("B")
    pb.refresh_from_db()
    assert pb.last_pulled_version[str(pb.device_id)] > 0 and pb.last_sync_at
    again = services.sync_with_peer(pb, tr)       # nothing new: nothing applied, nothing pushed
    assert again["ok"] and again["pulled"] == 0 and again["pushed"] == 0


def test_many_records_paginate(paired, user, monkeypatch):
    dev, pb, _ = paired
    monkeypatch.setattr(services, "PULL_LIMIT", 3)
    dev.use("A")
    for i in range(8):
        tsvc.create_task(user, title=f"t{i}")
    dev.use("B")
    assert services.sync_with_peer(pb, DeviceTransport(dev, "B", "A", pb))["ok"]
    assert Task.objects.count() == 8


def test_unreachable_peer_is_skipped_and_error_recorded(paired):
    dev, pb, _ = paired
    pb.base_url = "http://127.0.0.1:9"
    pb.save()
    out = services.sync_all()
    assert out[0]["ok"] is False and "unreachable" in out[0]["error"]
    pb.refresh_from_db()
    assert pb.last_error and pb.last_sync_at is None


def test_failed_batch_does_not_advance_cursor(paired, user, monkeypatch):
    dev, pb, _ = paired
    dev.use("A")
    tsvc.create_task(user, title="x")
    dev.use("B")
    import apps.sync.services as svc

    def boom(*a, **k):
        raise svc.BatchError("nope")
    monkeypatch.setattr(svc, "apply_batch", boom)
    res = services.sync_with_peer(pb, DeviceTransport(dev, "B", "A", pb))
    assert not res["ok"]
    pb.refresh_from_db()
    assert pb.last_pulled_version == {}


def test_blob_bytes_travel_and_resume(paired, user, tmp_path):
    dev, pb, _ = paired
    dev.use("A")
    data = b"voice" * 100_000
    blob = blobs.store(user, data, name="rec.m4a", content_type="audio/mp4")
    dev.use("B")
    res = services.sync_with_peer(pb, DeviceTransport(dev, "B", "A", pb))
    assert res["ok"] and res["blobs_down"] == 1
    assert blobs.open_blob(user, blob.sha256).read() == data
    assert SyncBlob.objects.get().uuid == blob.uuid        # same bytes -> same record uuid everywhere


def test_blob_created_on_guest_is_uploaded_to_host(paired, user):
    dev, pb, _ = paired
    blob = blobs.store(user, b"attachment-bytes")
    assert services.sync_with_peer(pb, DeviceTransport(dev, "B", "A", pb))["blobs_up"] == 1
    dev.use("A")
    assert blobs.open_blob(user, blob.sha256).read() == b"attachment-bytes"


def test_job_syncs_only_peers_with_address(user, dev):
    Peer.objects.create(user=user, name="phone", device_id="11111111-1111-1111-1111-111111111111",
                        shared_key="ab" * 32, base_url="")
    assert services.sync_all() == []
