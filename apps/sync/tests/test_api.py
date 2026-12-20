import hashlib
import json
import time

import pytest
from django.test import Client

from apps.sync import auth, blobs
from apps.sync.models import Device, PairingOffer, Peer
from apps.tasks import services as tsvc

pytestmark = pytest.mark.django_db
PEER_ID = "22222222-2222-2222-2222-222222222222"
KEY = "0f" * 32


@pytest.fixture
def peer(user):
    return Peer.objects.create(user=user, name="phone", device_id=PEER_ID, shared_key=KEY)


def call(method, path, body=b"", *, key=KEY, device=PEER_ID, ts=None, extra=None):
    ts = str(ts if ts is not None else int(time.time()))
    sig = auth.sign(key, method, path, ts, b"" if method == "PUT" else body)
    hdr = {"HTTP_X_SYNC_DEVICE": device, "HTTP_X_SYNC_TIMESTAMP": ts, "HTTP_X_SYNC_SIGNATURE": sig,
           **(extra or {})}
    return Client(enforce_csrf_checks=True).generic(method, path, data=body, content_type="application/json",
                                                     **hdr)


def test_unsigned_and_badly_signed_requests_are_rejected(peer):
    c = Client(enforce_csrf_checks=True)
    assert c.get("/sync/v1/changes").status_code == 401
    assert call("GET", "/sync/v1/changes", key="aa" * 32).status_code == 401
    assert call("GET", "/sync/v1/changes", device="33333333-3333-3333-3333-333333333333").status_code == 401
    assert call("GET", "/sync/v1/changes", ts=int(time.time()) - 3600).status_code == 401
    assert call("GET", "/sync/v1/changes").status_code == 200       # signed GET: no session, no CSRF


def test_signature_covers_path_and_body(peer):
    ts = str(int(time.time()))
    sig = auth.sign(KEY, "GET", "/sync/v1/changes?since=0", ts, b"")
    r = Client().get("/sync/v1/changes?since=5", HTTP_X_SYNC_DEVICE=PEER_ID, HTTP_X_SYNC_TIMESTAMP=ts,
                     HTTP_X_SYNC_SIGNATURE=sig)
    assert r.status_code == 401
    body = json.dumps({"v": 1, "records": []}).encode()
    assert call("POST", "/sync/v1/apply", body).status_code == 200   # CSRF-exempt because signed
    bad = auth.sign(KEY, "POST", "/sync/v1/apply", ts, b"{}")
    r = Client(enforce_csrf_checks=True).post("/sync/v1/apply", data=body, content_type="application/json",
                                              HTTP_X_SYNC_DEVICE=PEER_ID, HTTP_X_SYNC_TIMESTAMP=ts,
                                              HTTP_X_SYNC_SIGNATURE=bad)
    assert r.status_code == 401


def test_test_vector_signature():
    sig = auth.sign("00" * 32, "GET", "/sync/v1/changes?since=0", "1700000000", b"")
    msg = "GET\n/sync/v1/changes?since=0\n1700000000\n" + hashlib.sha256(b"").hexdigest()
    import hmac
    assert sig == hmac.new(bytes(32), msg.encode(), hashlib.sha256).hexdigest()


def test_changes_only_contains_peer_owner_data(peer, user, other):
    tsvc.create_task(user, title="mine")
    tsvc.create_task(other, title="theirs")
    body = call("GET", "/sync/v1/changes?since=0").json()
    titles = [r["fields"]["title"] for r in body["records"] if r["model"] == "tasks.task"]
    assert titles == ["mine"] and body["v"] == 1 and body["device_id"] == str(Device.get().device_id)


def test_apply_rejects_bad_payloads(peer):
    assert call("POST", "/sync/v1/apply", b"not json").status_code == 400
    assert call("POST", "/sync/v1/apply", json.dumps({"v": 2, "records": []}).encode()).status_code == 400
    bad = json.dumps({"v": 1, "records": [{"model": "auth.user", "uuid": "x"}, {"model": "tasks.task",
                                                                               "uuid": "nope"}]}).encode()
    res = call("POST", "/sync/v1/apply", bad).json()
    assert len(res["rejected"]) == 2


def test_blob_range_download_and_upload(peer, user):
    data = bytes(range(256)) * 10
    b = blobs.store(user, data)
    path = f"/sync/v1/blob/{b.sha256}"
    full = call("GET", path)
    assert full.status_code == 200 and b"".join(full.streaming_content) == data
    part = call("GET", path, extra={"HTTP_RANGE": "bytes=100-199"})
    assert part.status_code == 206 and part["Content-Range"] == f"bytes 100-199/{len(data)}"
    assert b"".join(part.streaming_content) == data[100:200]
    tail = call("GET", path, extra={"HTTP_RANGE": "bytes=2500-"})
    assert b"".join(tail.streaming_content) == data[2500:]
    assert call("GET", path, extra={"HTTP_RANGE": "bytes=99999-"}).status_code == 416
    assert call("HEAD", path)["X-Blob-Size"] == str(len(data))
    assert call("GET", "/sync/v1/blob/" + "0" * 64).status_code == 404
    assert call("GET", "/sync/v1/blob/zz").status_code == 400


def test_blob_upload_verifies_hash(peer, user):
    from apps.sync.models import SyncBlob
    data = b"uploaded"
    sha = hashlib.sha256(data).hexdigest()
    SyncBlob.objects.create(user=user, sha256=sha, uuid=blobs.blob_uuid(user.pk, sha))
    assert call("PUT", f"/sync/v1/blob/{sha}", data).status_code == 201
    assert blobs.open_blob(user, sha).read() == data
    other_sha = hashlib.sha256(b"other").hexdigest()
    SyncBlob.objects.create(user=user, sha256=other_sha, uuid=blobs.blob_uuid(user.pk, other_sha))
    assert call("PUT", f"/sync/v1/blob/{other_sha}", b"tampered").status_code == 400


def test_pairing_code_is_single_use_and_expires(user):
    offer = auth.create_offer(user)
    me = "44444444-4444-4444-4444-444444444444"
    body = {"offer_id": str(offer.offer_id), "device_id": me, "name": "x", "nonce": "n" * 16,
            "proof": auth.request_proof(offer.secret, str(offer.offer_id), me, "n" * 16)}
    c = Client(enforce_csrf_checks=True)
    wrong = c.post("/sync/v1/pair", data={**body, "proof": "bad"}, content_type="application/json")
    assert wrong.status_code == 403
    ok = c.post("/sync/v1/pair", data=body, content_type="application/json")
    assert ok.status_code == 200 and Peer.objects.filter(device_id=me).exists()
    assert c.post("/sync/v1/pair", data=body, content_type="application/json").status_code == 403
    assert PairingOffer.objects.get().used_at


def test_pairing_burns_after_repeated_failures(user):
    offer = auth.create_offer(user)
    for _ in range(auth.MAX_FAILURES):
        Client().post("/sync/v1/pair", content_type="application/json", data={
            "offer_id": str(offer.offer_id), "device_id": PEER_ID, "nonce": "n" * 16, "proof": "x"})
    me = PEER_ID
    good = {"offer_id": str(offer.offer_id), "device_id": me, "name": "x", "nonce": "n" * 16,
            "proof": auth.request_proof(offer.secret, str(offer.offer_id), me, "n" * 16)}
    assert Client().post("/sync/v1/pair", data=good, content_type="application/json").status_code == 403


def test_pair_code_roundtrip(user):
    offer = auth.create_offer(user)
    code = auth.encode_code(offer, "http://10.0.0.5:8000")
    d = auth.decode_code(code)
    assert d["u"] == "http://10.0.0.5:8000" and d["s"] == offer.secret and d["o"] == str(offer.offer_id)
    with pytest.raises(ValueError):
        auth.decode_code("garbage")


def test_documented_test_vectors():
    """Same values as docs/SYNC.md section 'Test vectors' (the Android client must reproduce them)."""
    assert auth.sign("00" * 32, "GET", "/sync/v1/changes?since=0", "1700000000", b"") == (
        "384ec232e42fa8013c047d061afc107c5fc335beeb3153e8a48c0c0c31415b67")
    assert auth.sign("0f" * 32, "POST", "/sync/v1/apply", "1700000000", b'{"v":1,"records":[]}') == (
        "8f981b5e7b3ded695798d8100c49f480ce0015bd177a68c24133291ea69f16c3")
    o = "11111111-1111-1111-1111-111111111111"
    a = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    b = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    na, nb = "nonceA-1234567890", "nonceB-1234567890"
    assert auth.request_proof("s3cret", o, b, nb) == (
        "7faf47b0cbc24be5098a579b5e66dc4db2a8882f77b4c06a608fa6ccc6684e6f")
    assert auth.response_proof("s3cret", o, a, na, nb) == (
        "b153606c458e61d449ca734a804bc7126f8d2e80e159021d618a8565e1daeaf6")
    assert auth.derive_key("s3cret", o, na, nb) == (
        "62203f110cf39d2b121d882e6b6c8076f54ca199b0165a6c42f6095a28f2f044")
