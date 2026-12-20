import threading

import pytest
from django.test import Client

from apps.sync import discovery
from apps.sync.models import Device, Peer

pytestmark = pytest.mark.django_db


@pytest.fixture
def client(user):
    c = Client()
    c.force_login(user)
    return c


def test_page_requires_login_and_lists_device(client):
    assert Client().get("/sync/").status_code == 302
    r = client.get("/sync/")
    assert r.status_code == 200 and str(Device.get().device_id) in r.content.decode()


def test_pair_new_shows_code_and_inline_svg_qr(client):
    r = client.post("/sync/pair/new/", {"base_url": "http://192.168.1.5:8000"})
    html = r.content.decode()
    assert r.status_code == 200 and "todopair1." in html and "<svg" in html


def test_sync_now_with_unreachable_peer_reports_error(client, user):
    Peer.objects.create(user=user, name="pc", device_id="55555555-5555-5555-5555-555555555555",
                        shared_key="cd" * 32, base_url="http://127.0.0.1:9")
    r = client.post("/sync/now/")
    assert r.status_code == 200 and "unreachable" in r.content.decode()


def test_join_with_garbage_code_shows_error(client):
    r = client.post("/sync/pair/join/", {"code": "nope"})
    assert r.status_code == 200 and "form-error" in r.content.decode()


def test_peer_remove_scoped_to_owner(client, user, other):
    p = Peer.objects.create(user=other, name="x", device_id="66666666-6666-6666-6666-666666666666",
                            shared_key="ef" * 32)
    assert client.post(f"/sync/peer/{p.pk}/remove/").status_code == 404


def test_nav_has_sync_link(client):
    assert "/sync/" in client.get("/bugun/").content.decode()


def test_udp_discovery_roundtrip_on_loopback():
    port = 47999
    stop = threading.Event()
    t = threading.Thread(target=discovery.serve, daemon=True, args=("dev-1", "Laptop", "http://x:8000"),
                         kwargs={"port": port, "stop": stop.is_set, "bind": "127.0.0.1"})
    t.start()
    try:
        found = []
        for _ in range(5):                      # the responder thread may still be binding
            found = discovery.scan(0.6, target="127.0.0.1", port=port)
            if found:
                break
        assert found == [{"device_id": "dev-1", "name": "Laptop", "url": "http://x:8000"}]
        assert discovery.scan(0.5, target="127.0.0.1", port=port, skip_device="dev-1") == []
    finally:
        stop.set()
        t.join(2)
