import uuid

import pytest
from rest_framework.test import APIClient

from apps.meetings import services

from .conftest import WAV, png_bytes, upload

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_requires_auth():
    assert APIClient().get("/api/v1/meetings/").status_code in (401, 403)


def test_create_list_detail_patch_delete(api):
    cid = str(uuid.uuid4())
    r = api.post("/api/v1/meetings/", {"title": "A", "client_id": cid, "starts_at": "2030-05-01T10:00:00Z"}, format="json")  # noqa: E501
    assert r.status_code == 201
    again = api.post("/api/v1/meetings/", {"title": "A", "client_id": cid}, format="json")
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
    pk = r.json()["id"]
    assert len(api.get("/api/v1/meetings/").json()) == 1
    assert api.patch(f"/api/v1/meetings/{pk}/", {"notes": "n"}, format="json").json()["notes"] == "n"
    assert api.delete(f"/api/v1/meetings/{pk}/").status_code == 204
    assert api.get(f"/api/v1/meetings/{pk}/").status_code == 404


def test_other_users_meeting_404(api, other):
    m = services.create_meeting(other, title="gizli")
    assert api.get(f"/api/v1/meetings/{m.pk}/").status_code == 404
    assert api.post(f"/api/v1/meetings/{m.pk}/attachments/", {"file": upload("a.png", png_bytes())},
                    format="multipart").status_code == 404
    assert api.get("/api/v1/meetings/").json() == []


def test_attachment_upload_idempotent_and_audio(api, meeting, monkeypatch):
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda r: None)
    url = f"/api/v1/meetings/{meeting.pk}/attachments/"
    cid = str(uuid.uuid4())
    r1 = api.post(url, {"file": upload("a.png", png_bytes()), "client_id": cid}, format="multipart")
    r2 = api.post(url, {"file": upload("a.png", png_bytes()), "client_id": cid}, format="multipart")
    assert r1.status_code == 201 and r2.status_code == 200 and r1.json()["id"] == r2.json()["id"]
    audio = api.post(url, {"file": upload("share.m4a", WAV)}, format="multipart").json()
    assert audio["kind"] == "audio" and audio["recording"]["status"] == "none"
    assert len(api.get(url).json()) == 2
    assert api.post(url, {}, format="multipart").status_code == 400
    assert api.post(url, {"file": upload("a.png", png_bytes()), "client_id": "bad"}, format="multipart").status_code == 400  # noqa: E501
