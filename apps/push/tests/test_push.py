from unittest import mock

import pytest
from django.core.management import call_command
from django.urls import reverse
from pywebpush import WebPushException

from apps.core.errors import ValidationFailedError
from apps.push import selectors, services, vapid
from apps.push.models import PushSubscription

pytestmark = pytest.mark.django_db
EP = "https://push.example.com/send/secret-token-123"


@pytest.fixture
def configured(settings, tmp_path):
    pem, pub = vapid.generate()
    f = tmp_path / "k.pem"
    f.write_text(pem)
    settings.VAPID_PRIVATE_KEY, settings.VAPID_PUBLIC_KEY = str(f), pub


def _sub(user, ep=EP):
    return services.subscribe(user, endpoint=ep, p256dh="p", auth="a")


def test_generate_command(tmp_path, capsys):
    target = tmp_path / "v.pem"
    call_command("vapid_anahtar_uret", "--dosya", str(target))
    out = capsys.readouterr().out
    assert "VAPID_PUBLIC_KEY=" in out and target.read_text().startswith("-----BEGIN")
    with pytest.raises(Exception, match="zaten var"):
        call_command("vapid_anahtar_uret", "--dosya", str(target))


def test_subscribe_multi_device_and_upsert(user, other):
    _sub(user)
    _sub(user, "https://push.example.com/send/two")
    assert selectors.list_subscriptions(user).count() == 2
    # the same browser endpoint re-registered by another account moves, never duplicates
    _sub(other)
    assert PushSubscription.objects.filter(endpoint=EP).count() == 1
    assert selectors.list_subscriptions(user).count() == 1


def test_rejects_non_https_endpoint(user):
    with pytest.raises(ValidationFailedError):
        services.subscribe(user, endpoint="http://x.example/a", p256dh="p", auth="a")


def test_endpoints_http(client, user, other):
    client.force_login(user)
    r = client.post(reverse("push:subscribe"), {"endpoint": EP, "p256dh": "p", "auth": "a"})
    assert r.json() == {"ok": True}
    assert client.post(reverse("push:subscribe"), {"endpoint": "x"}).status_code == 400
    client.force_login(other)
    assert client.post(reverse("push:unsubscribe"), {"endpoint": EP}).status_code == 404
    client.force_login(user)
    assert client.post(reverse("push:unsubscribe"), {"endpoint": EP}).json() == {"ok": True}


def test_other_users_device_cannot_be_removed(client, user, other):
    sub = _sub(user)
    client.force_login(other)
    assert client.post(reverse("push:remove", args=[sub.pk])).status_code == 404
    assert PushSubscription.objects.filter(pk=sub.pk).exists()


def test_page_masks_endpoint(client, user):
    _sub(user)
    client.force_login(user)
    html = client.get(reverse("push:devices")).content.decode()
    assert "push.example.com" in html and "secret-token-123" not in html


def test_send_noop_when_unconfigured(user, settings):
    settings.VAPID_PRIVATE_KEY = ""
    _sub(user)
    assert services.send_push(user, "t") == 0


def test_send_success(user, configured):
    sub = _sub(user)
    with mock.patch("apps.push.services.webpush") as wp:
        assert services.send_push(user, "Başlık", "gövde", "/bugun/") == 1
    assert wp.call_args.kwargs["data"].count("bugun") == 1
    sub.refresh_from_db()
    assert sub.last_success_at and sub.active


@pytest.mark.parametrize("status,active", [(410, False), (404, False), (500, True)])
def test_failures_mask_and_deactivate(user, configured, status, active):
    sub = _sub(user)
    exc = WebPushException("boom https://push.example.com/send/secret-token-123",
                           response=mock.Mock(status_code=status))
    with mock.patch("apps.push.services.webpush", side_effect=exc):
        assert services.send_push(user, "t") == 0
    sub.refresh_from_db()
    assert sub.active is active and sub.last_error == f"HTTP {status}"
    assert "secret" not in sub.last_error


def test_send_only_to_own_active_devices(user, other, configured):
    _sub(user)
    _sub(other, "https://push.example.com/send/other")
    with mock.patch("apps.push.services.webpush") as wp:
        assert services.send_push(user, "t") == 1
    assert wp.call_count == 1


def test_open_redirect_url_is_neutralised(user, configured):
    _sub(user)
    with mock.patch("apps.push.services.webpush") as wp:
        services.send_push(user, "t", "b", "https://evil.example/")
    assert '"url": "/"' in wp.call_args.kwargs["data"]


def test_service_worker_has_push_handlers():
    from pathlib import Path
    sw = (Path(__file__).resolve().parents[3] / "static" / "sw.js").read_text()
    assert "'push'" in sw and "notificationclick" in sw and "VERSION = 'v2'" in sw
