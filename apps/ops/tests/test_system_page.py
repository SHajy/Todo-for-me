import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def test_system_is_staff_only(client, user, staff):
    assert client.get("/sistem/")["Location"].startswith("/giris/")
    client.force_login(user)
    assert client.get("/sistem/").status_code == 404
    assert client.post(reverse("system:backup")).status_code == 404
    client.force_login(staff)
    r = client.get("/sistem/")
    assert r.status_code == 200 and b"migrations" in r.content


def test_manual_backup_and_chain_buttons(client, staff, backup_env):
    client.force_login(staff)
    client.post(reverse("system:backup"))
    from apps.ops import backup
    assert len(backup.list_backups()) == 1
    client.post(reverse("system:chain"))
    assert "Zincir sağlam" in client.get("/sistem/").content.decode()


def test_manual_jobs(client, staff, backup_env):
    client.force_login(staff)
    for name in ("retention", "ocr_cleanup", "mail_poll"):
        assert client.post(reverse("system:job", args=[name])).status_code == 302
    assert client.post(reverse("system:job", args=["rm-rf"])).status_code == 404
    assert client.get(reverse("system:job", args=["retention"])).status_code == 405
