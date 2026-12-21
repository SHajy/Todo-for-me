from datetime import date, time

import pytest
from django.urls import reverse

from apps.capture import ics, selectors, services
from apps.capture.models import CalendarFeed
from apps.tasks import services as tasks

pytestmark = pytest.mark.django_db


def test_escape_and_fold():
    assert ics.esc("a,b;c\\d\nx") == "a\\,b\\;c\\\\d\\nx"
    folded = ics.fold("SUMMARY:" + "ş" * 100)
    assert all(len(line.encode()) <= 75 for line in folded.split("\r\n"))
    assert folded.replace("\r\n ", "") == "SUMMARY:" + "ş" * 100


def test_token_stored_only_as_hash(user):
    feed, token = services.create_feed(user, name="Ana")
    assert token not in (feed.token_hash, feed.token_hint) and len(token) >= 40
    assert feed.token_hash == selectors.hash_token(token)
    assert not any(token in str(v) for v in CalendarFeed.objects.values())


def test_feed_endpoint_serves_open_dated_tasks(client, user, other):
    tasks.create_task(user, title="Fatura, öde; acil", due_date=date(2030, 5, 1))
    tasks.create_task(user, title="Toplantı", due_date=date(2030, 5, 2), due_time=time(14, 30))
    tasks.create_task(user, title="Tarihsiz")
    done = tasks.create_task(user, title="Bitti", due_date=date(2030, 5, 3))
    tasks.complete_task(user, done.pk)
    tasks.create_task(other, title="Başkasının", due_date=date(2030, 5, 1))
    _feed, token = services.create_feed(user, name="Ana")
    r = client.get(reverse("ics_feed", args=[token]))
    body = r.content.decode()
    assert r.status_code == 200 and r["Content-Type"].startswith("text/calendar")
    assert "Fatura\\, öde\\; acil" in body and "DTSTART;VALUE=DATE:20300501" in body
    assert "DTSTART:2030050" in body and "Tarihsiz" not in body and "Bitti" not in body
    assert "Başkasının" not in body and body.startswith("BEGIN:VCALENDAR\r\n")


def test_revoked_or_unknown_token_404(client, user):
    feed, token = services.create_feed(user, name="Ana")
    services.revoke_feed(user, feed.pk)
    assert client.get(reverse("ics_feed", args=[token])).status_code == 404
    assert client.get("/ics/nope.ics").status_code == 404


def test_feed_is_read_only(client, user):
    _feed, token = services.create_feed(user, name="Ana")
    assert client.post(reverse("ics_feed", args=[token])).status_code == 405


def test_holidays_optional(client, user):
    from apps.calendars import services as cal
    cal.add_holiday(user, date=date(2030, 4, 23), name="23 Nisan")
    _f, with_h = services.create_feed(user, name="Tatilli", include_holidays=True)
    _f, without = services.create_feed(user, name="Tatilsiz")
    assert "23 Nisan" in client.get(reverse("ics_feed", args=[with_h])).content.decode()
    assert "23 Nisan" not in client.get(reverse("ics_feed", args=[without])).content.decode()


def test_manage_ui_shows_url_once_and_scopes(client, user, other):
    client.force_login(user)
    client.post(reverse("capture:feed_create"), {"name": "Telefon"})
    first = client.get(reverse("capture:index")).content.decode()
    assert "/ics/" in first
    assert "/ics/" not in client.get(reverse("capture:index")).content.decode()
    feed = CalendarFeed.objects.get()
    client.force_login(other)
    assert client.post(reverse("capture:feed_revoke", args=[feed.pk])).status_code == 404
    assert client.post(reverse("capture:feed_delete", args=[feed.pk])).status_code == 404
    client.force_login(user)
    client.post(reverse("capture:feed_revoke", args=[feed.pk]))
    feed.refresh_from_db()
    assert feed.revoked_at


def test_feed_limit(user):
    for i in range(10):
        services.create_feed(user, name=f"f{i}")
    with pytest.raises(Exception, match="10"):
        services.create_feed(user, name="x")


def test_mail_schedule_exists():
    from django_q.models import Schedule
    s = Schedule.objects.get(name="capture-mail-poll")
    assert s.minutes == 5 and s.func == "apps.capture.jobs.poll_mail"
