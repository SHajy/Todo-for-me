from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.flags import is_enabled
from apps.reminders import jobs, selectors, services
from apps.reminders.models import Reminder
from apps.tasks import services as task_services

pytestmark = pytest.mark.django_db
UTC = UTC


@pytest.fixture
def user():
    return get_user_model().objects.create_user("a", password="x", email="a@example.com")


@pytest.fixture
def other():
    return get_user_model().objects.create_user("b", password="x")


def _task(user, **kw):
    return task_services.create_task(user, title="T", **{"due_date": date(2030, 5, 5),
                                                         "due_time": time(10, 0), **kw})


def test_relative_uses_user_timezone(user):
    t = _task(user)
    with override_settings(TIME_ZONE="Europe/Istanbul"):
        r = services.create_reminder(user, t.pk, minutes_before=60)
    assert r.remind_at == datetime(2030, 5, 5, 6, 0, tzinfo=UTC)  # 10:00+03 minus 1 h


def test_default_hour_without_time_and_no_date(user):
    t = _task(user, due_time=None)
    assert services.create_reminder(user, t.pk).remind_at == datetime(2030, 5, 5, 9, 0, tzinfo=UTC)
    nodate = task_services.create_task(user, title="N")
    assert services.create_reminder(user, nodate.pk).remind_at is None


def test_recalculated_on_schedule_change_and_refires(user):
    t = _task(user)
    r = services.create_reminder(user, t.pk, minutes_before=30, channels=["in_app", "email"])
    Reminder.objects.filter(pk=r.pk).update(seen_at=timezone.now(), email_sent_at=timezone.now())
    task_services.snooze_task(user, t.pk, date(2030, 5, 9))
    r.refresh_from_db()
    assert r.remind_at == datetime(2030, 5, 9, 9, 30, tzinfo=UTC)
    assert r.seen_at is None and r.email_sent_at is None
    task_services.update_task(user, t.pk, due_time=time(12, 0))
    r.refresh_from_db()
    assert r.remind_at == datetime(2030, 5, 9, 11, 30, tzinfo=UTC)
    task_services.update_task(user, t.pk, due_date=None)
    r.refresh_from_db()
    assert r.remind_at is None


def test_recurring_completion_moves_reminder(user):
    t = _task(user, due_date=timezone.localdate(), recurrence={"freq": "daily", "interval": 1})
    r = services.create_reminder(user, t.pk, minutes_before=0)
    task_services.complete_task(user, t.pk)
    r.refresh_from_db()
    assert r.remind_at.date() > timezone.now().date() - timedelta(days=1)
    assert r.remind_at.date() >= timezone.localdate() + timedelta(days=1)


def test_absolute_validation_and_limits(user):
    t = _task(user)
    with pytest.raises(ValidationFailedError):
        services.create_reminder(user, t.pk, kind="absolute", remind_at=datetime(2030, 1, 1))  # naive
    with pytest.raises(ValidationFailedError):
        services.create_reminder(user, t.pk, channels=["telegram"])
    for _i in range(services.MAX_PER_TASK):
        services.create_reminder(user, t.pk)
    with pytest.raises(ValidationFailedError):
        services.create_reminder(user, t.pk)


def test_other_users_task_is_404(user, other):
    t = _task(user)
    with pytest.raises(ObjectNotFoundError):
        services.create_reminder(other, t.pk)
    r = services.create_reminder(user, t.pk)
    with pytest.raises(ObjectNotFoundError):
        services.mark_seen(other, r.pk)


def test_email_sent_exactly_once_and_released_on_failure(user, monkeypatch):
    t = _task(user)
    now = timezone.now()
    r = services.create_reminder(user, t.pk, kind="absolute", remind_at=now - timedelta(minutes=1),
                                 channels=["email"])
    assert jobs.send_due_emails(now) == 1 and len(mail.outbox) == 1
    assert jobs.send_due_emails(now) == 0 and len(mail.outbox) == 1
    assert services.claim(r.pk, "email") is False
    Reminder.objects.filter(pk=r.pk).update(email_sent_at=None)

    def boom(*a, **k):
        raise OSError("smtp down")
    monkeypatch.setattr(jobs, "send_mail", boom)
    assert jobs.send_due_emails(now) == 0
    assert Reminder.objects.get(pk=r.pk).email_sent_at is None  # retried next tick


def test_email_skips_done_deleted_and_blank_email(user, other):
    now = timezone.now()
    done = _task(user)
    services.create_reminder(user, done.pk, kind="absolute", remind_at=now - timedelta(minutes=1),
                             channels=["email"])
    task_services.complete_task(user, done.pk)
    t2 = task_services.create_task(other, title="x", due_date=date(2030, 1, 1))
    services.create_reminder(other, t2.pk, kind="absolute", remind_at=now - timedelta(minutes=1),
                             channels=["email"])
    assert jobs.send_due_emails(now) == 0


def test_due_endpoint_in_app_and_api(client, user, other):
    t = _task(user)
    now = timezone.now()
    r = services.create_reminder(user, t.pk, kind="absolute", remind_at=now - timedelta(minutes=1))
    services.create_reminder(user, t.pk, kind="absolute", remind_at=now + timedelta(hours=1))
    services.create_reminder(user, t.pk, kind="absolute", remind_at=now - timedelta(days=3))  # stale
    assert client.get("/reminders/due/").status_code == 302  # login required
    client.force_login(user)
    for url in ("/reminders/due/", "/api/v1/reminders/due/"):
        items = client.get(url).json()["items"]
        assert [i["id"] for i in items] == [r.pk] and items[0]["title"] == "T"
    client.force_login(other)
    assert client.get("/reminders/due/").json()["items"] == []
    assert client.post(f"/reminders/{r.pk}/seen/").status_code == 404
    client.force_login(user)
    assert client.post(f"/reminders/{r.pk}/seen/").json()["ok"]
    assert client.get("/reminders/due/").json()["items"] == []


def test_snooze(client, user):
    t = _task(user)
    r = services.create_reminder(user, t.pk, kind="absolute", remind_at=timezone.now() - timedelta(minutes=1))
    client.force_login(user)
    assert client.post(f"/reminders/{r.pk}/snooze/", {"minutes": "10"}).json()["ok"]
    assert selectors.due_in_app(user, timezone.now()) == []
    assert client.post(f"/reminders/{r.pk}/snooze/", {"minutes": "x"}).status_code == 400


def test_task_section_add_remove(client, user, other):
    t = _task(user)
    client.force_login(user)
    assert "rem-box" in client.get(f"/reminders/task/{t.pk}/").content.decode()
    r = client.post(f"/reminders/task/{t.pk}/add/", {"minutes_before": "30", "channels": ["in_app", "email"]})
    assert r.status_code == 200 and Reminder.objects.get().use_email
    client.post(f"/reminders/task/{t.pk}/add/", {"kind": "absolute", "remind_at": "2030-01-01T08:00"})
    assert Reminder.objects.count() == 2
    assert "form-error" in client.post(f"/reminders/task/{t.pk}/add/", {"kind": "absolute"}).content.decode()
    rid = Reminder.objects.first().pk
    client.force_login(other)
    assert client.get(f"/reminders/task/{t.pk}/").status_code == 404
    assert client.post(f"/reminders/task/{t.pk}/{rid}/delete/").status_code == 404
    client.force_login(user)
    client.post(f"/reminders/task/{t.pk}/{rid}/delete/")
    assert Reminder.objects.count() == 1


def test_detail_panel_lazy_loads_section(client, user):
    t = _task(user)
    client.force_login(user)
    assert f"/reminders/task/{t.pk}/" in client.get(f"/ui/gorev/{t.pk}/").content.decode()


def test_feature_flags(settings):
    assert is_enabled("telegram") is False
    settings.FEATURE_TELEGRAM = True
    assert is_enabled("telegram") is True
    from django.template import Context, Template
    out = Template('{% load core_flags %}{% flag_enabled "telegram" as on %}{{ on }}').render(Context())
    assert out == "True"


def test_schedules_created_by_migration():
    from django_q.models import Schedule
    names = set(Schedule.objects.values_list("name", flat=True))
    assert {"reminders-email", "calendars-deadlines"} <= names
