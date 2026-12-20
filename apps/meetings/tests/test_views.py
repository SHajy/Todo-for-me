import io
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.meetings import services, services_files, storage
from apps.meetings.models import Meeting

from .conftest import png_bytes, upload

pytestmark = pytest.mark.django_db


def test_pages_require_login(client, meeting):
    for name, args in (("index", []), ("detail", [meeting.pk])):
        r = client.get(reverse(f"meetings:{name}", args=args))
        assert r.status_code == 302 and "/giris/" in r["Location"]


def test_index_create_detail_and_save(logged, user):
    r = logged.post(reverse("meetings:create"), {"text": "Planlama yarın 10:00"})
    m = Meeting.objects.get(user=user)
    assert r.status_code == 302 and m.title == "Planlama"
    assert logged.get(reverse("meetings:index")).status_code == 200
    page = logged.get(reverse("meetings:detail", args=[m.pk]))
    assert page.status_code == 200 and "Kayıttan önce katılımcıları bilgilendirin" in page.content.decode()
    r = logged.post(reverse("meetings:save", args=[m.pk]), {
        "title": "Plan", "notes": "- [ ] Bir", "starts_at": "2030-01-02T09:30", "status": "done",
        "project": "", "location": "Zoom", "participants": "Ali", "agenda": "", "ends_at": ""})
    assert r.status_code == 302
    m.refresh_from_db()
    assert m.title == "Plan" and m.status == "done" and m.starts_at.astimezone(services.user_tz(user)).hour == 9  # noqa: E501


def test_other_user_gets_404_everywhere(client, other, meeting, user):
    att, _ = services_files.add_bytes(user, meeting.pk, png_bytes(), "a.png")
    client.force_login(other)
    m = meeting.pk
    gets = [reverse("meetings:detail", args=[m]), reverse("meetings:download", args=[m, att.pk]),
            reverse("meetings:thumb", args=[m, att.pk]), reverse("meetings:panel", args=[m])]
    assert [client.get(u).status_code for u in gets] == [404] * 4
    posts = ["save", "delete", "make_tasks", "remind", "upload", "finish"]
    assert [client.post(reverse(f"meetings:{n}", args=[m])).status_code for n in posts] == [404] * 6
    assert client.post(reverse("meetings:file_delete", args=[m, att.pk])).status_code == 404


def test_download_is_attachment_octet_stream_nosniff(logged, user, meeting):
    att, _ = services_files.add_bytes(user, meeting.pk, b"<html><script>alert(1)</script>", "x.html")
    r = logged.get(reverse("meetings:download", args=[meeting.pk, att.pk]))
    assert r.status_code == 200 and r["Content-Type"] == "application/octet-stream"
    assert r["X-Content-Type-Options"] == "nosniff" and "attachment" in r["Content-Disposition"]


def test_thumbnail_is_reencoded_jpeg_without_exif(logged, user, meeting):
    from PIL import Image
    buf = io.BytesIO()
    im = Image.new("RGB", (800, 600), "blue")
    exif = Image.Exif()
    exif[0x010E] = "SECRET-DESCRIPTION"
    im.save(buf, "JPEG", exif=exif)
    att, _ = services_files.add_bytes(user, meeting.pk, buf.getvalue(), "p.jpg")
    r = logged.get(reverse("meetings:thumb", args=[meeting.pk, att.pk]))
    data = b"".join(r.streaming_content) if r.streaming else r.content
    assert r["Content-Type"] == "image/jpeg" and r["X-Content-Type-Options"] == "nosniff"
    assert b"SECRET" not in data and max(Image.open(io.BytesIO(data)).size) <= 360


def test_upload_json_and_delete(logged, user, meeting, monkeypatch):
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda r: None)
    r = logged.post(reverse("meetings:upload", args=[meeting.pk]),
                    {"file": [upload("a.png", png_bytes()), upload("b.pdf", b"%PDF-1.4 x")]},
                    HTTP_X_REQUESTED_WITH="fetch")
    body = r.json()
    assert body["ok"] and [f["kind"] for f in body["files"]] == ["image", "file"]
    assert logged.post(reverse("meetings:upload", args=[meeting.pk]), HTTP_X_REQUESTED_WITH="fetch").status_code == 400  # noqa: E501
    att_id = body["files"][0]["id"]
    assert logged.post(reverse("meetings:file_delete", args=[meeting.pk, att_id])).status_code == 302
    assert logged.get(reverse("meetings:thumb", args=[meeting.pk, att_id])).status_code == 404


def test_preview_sanitises(logged):
    r = logged.post(reverse("meetings:preview"), {"text": "**b** <script>x</script> ![i](http://x/y.png)"})
    html = r.content.decode()
    assert "<strong>b</strong>" in html and "<script" not in html and "<img" not in html


def test_make_tasks_and_remind_views(logged, user):
    m = services.create_meeting(user, title="T", notes="- [ ] Yap", starts_at=timezone.now() + timedelta(days=1))  # noqa: E501
    assert logged.post(reverse("meetings:make_tasks", args=[m.pk])).status_code == 302
    assert logged.post(reverse("meetings:remind", args=[m.pk]), {"minutes": "30"}).status_code == 302
    page = logged.get(reverse("meetings:detail", args=[m.pk])).content.decode()
    assert "Göreve git" in page


def test_meetings_in_calendar_today_and_nav(logged, user):
    now = timezone.now()
    services.create_meeting(user, title="Bugünkü Sunum", starts_at=now.replace(hour=12, minute=0))
    today = logged.get(reverse("ui:today")).content.decode()
    cal = logged.get(reverse("ui:calendar")).content.decode()
    assert "Bugünkü Sunum" in cal and "/meetings/" in today


def test_recordings_panel_shows_unavailable_hint(logged, user, meeting, monkeypatch):
    from apps.meetings.models import MeetingRecording
    monkeypatch.setattr("apps.meetings.transcription.queue", lambda r: None)
    att, _ = services_files.add_bytes(user, meeting.pk, b"OggS" + b"\0" * 30, "k.ogg")
    MeetingRecording.objects.filter(attachment=att).update(status="unavailable")
    html = logged.get(reverse("meetings:panel", args=[meeting.pk])).content.decode()
    assert "WHISPER_MODEL_PATH" in html and "Yeniden dene" in html
    MeetingRecording.objects.filter(attachment=att).update(status="processing")
    assert "every 3s" in logged.get(reverse("meetings:panel", args=[meeting.pk])).content.decode()


def test_stored_names_are_random_and_not_user_controlled(user, meeting):
    att, _ = services_files.add_bytes(user, meeting.pk, png_bytes(), "../../x.png")
    assert "/" not in att.stored_name and storage.path_of(att.stored_name).parent == storage.root()
    with pytest.raises(ValueError):
        storage.path_of("../etc/passwd")
