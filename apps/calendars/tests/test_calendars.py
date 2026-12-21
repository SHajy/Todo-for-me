from datetime import date

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.calendars import jobs, selectors, services
from apps.calendars.csvimport import parse_csv
from apps.calendars.models import DeadlineRuleRun, Holiday
from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.tasks import services as task_services
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("a", password="x")


@pytest.fixture
def other():
    return get_user_model().objects.create_user("b", password="x")


def test_csv_parse_formats_and_errors():
    p = parse_csv("\ufefftarih;ad;tur;tahmini\n2026-01-01;Yılbaşı;holiday;0\n"
                  "20.03.2026;Bayram;tatil;1\n;;;\nbozuk;X\n2026-05-05;\n2026-06-06;Cmt;çalışma günü\n")
    r = p.rows
    assert [x.error for x in r] == ["", "", "date", "name", ""]
    assert r[1].date == date(2026, 3, 20) and r[1].estimated and r[0].kind == "holiday"
    assert r[4].kind == "workday"
    assert parse_csv("").error == "empty"
    assert parse_csv(b"\xff\xfe\x00").error == "encoding"
    assert parse_csv(b"x" * 1_000_001).error == "too_large"


def test_import_preview_then_confirm(user):
    services.add_holiday(user, date=date(2026, 1, 1), name="Yılbaşı")
    parsed = parse_csv("2026-01-01;Yılbaşı;holiday;1\n2026-04-23;Çocuk;holiday;1\nx;y\n")
    rows = services.preview_import(user, parsed)
    assert [r["status"] for r in rows] == ["duplicate", "new", "error"]
    assert Holiday.objects.count() == 1  # preview wrote nothing
    assert services.confirm_import(user, rows) == {"created": 1, "updated": 1}
    h = Holiday.objects.get(date=date(2026, 4, 23))
    assert h.is_estimated and Holiday.objects.get(date=date(2026, 1, 1)).is_estimated


def test_calendar_object(user):
    services.add_holiday(user, date=date(2026, 1, 1), name="H")            # Thursday
    services.add_holiday(user, date=date(2026, 1, 3), name="W", kind="workday")  # Saturday
    cal = selectors.get_calendar(user)
    assert cal.is_holiday(date(2026, 1, 1)) and not cal.is_business_day(date(2026, 1, 1))
    assert cal.is_business_day(date(2026, 1, 3)) and not cal.is_holiday(date(2026, 1, 3))
    assert not cal.is_business_day(date(2026, 1, 4))  # plain Sunday


def test_calendar_is_scoped(user, other):
    services.add_holiday(user, date=date(2026, 1, 1), name="H")
    assert not selectors.get_calendar(other).is_holiday(date(2026, 1, 1))
    h = Holiday.objects.get()
    with pytest.raises(ObjectNotFoundError):
        services.delete_holiday(other, h.pk)


def test_recurrence_uses_calendar_for_skip_and_business_day(user):
    # Monday 2026-06-01 is a holiday: a daily rule that skips holidays jumps over it
    services.add_holiday(user, date=date(2026, 6, 1), name="H")
    t = task_services.create_task(
        user, title="D", due_date=date(2026, 5, 31),
        recurrence={"freq": "daily", "interval": 1, "skip_holidays": True})
    task_services.complete_task(user, t.pk, today=date(2026, 5, 31))
    assert Task.objects.get(pk=t.pk).due_date == date(2026, 6, 2)
    # first business day of June skips the holiday
    t2 = task_services.create_task(user, title="M", due_date=date(2026, 5, 1),
                                   recurrence={"freq": "monthly", "business_day": 1})
    task_services.complete_task(user, t2.pk, today=date(2026, 5, 2))
    assert Task.objects.get(pk=t2.pk).due_date == date(2026, 6, 2)


def test_rule_validation(user):
    with pytest.raises(ValidationFailedError):
        services.create_rule(user, name="", freq="monthly", day=1)
    with pytest.raises(ValidationFailedError):
        services.create_rule(user, name="x", freq="yearly", day=1)  # month missing
    with pytest.raises(ValidationFailedError):
        services.create_rule(user, name="x", freq="monthly", day=40)


def test_generation_once_per_period_with_shift(user):
    services.add_holiday(user, date=date(2026, 6, 15), name="H")   # Monday -> shift to Tuesday
    services.create_rule(user, name="Beyanname", freq="monthly", day=15, days_before=3, priority=1)
    assert services.generate_deadline_tasks(user, today=date(2026, 6, 11)) == []  # window not open
    made = services.generate_deadline_tasks(user, today=date(2026, 6, 13))
    assert len(made) == 1
    t = Task.objects.get(pk=made[0].pk)
    assert t.deadline == date(2026, 6, 16) and t.due_date == date(2026, 6, 13) and t.priority == 1
    assert services.generate_deadline_tasks(user, today=date(2026, 6, 14)) == []  # deduped
    assert DeadlineRuleRun.objects.count() == 1
    # next period creates again
    assert len(services.generate_deadline_tasks(user, today=date(2026, 7, 12))) == 1


def test_generation_yearly_once_last_day_and_disabled(user):
    services.create_rule(user, name="Y", freq="yearly", day=-1, month=2, shift_if_holiday=False)
    services.create_rule(user, name="O", freq="once", day=5, month=3, year=2026, shift_if_holiday=False)
    off = services.create_rule(user, name="Off", freq="monthly", day=1, shift_if_holiday=False, enabled=False)
    made = services.generate_deadline_tasks(user, today=date(2027, 2, 28))
    assert [t.title for t in made] == ["Y"] and made[0].deadline == date(2027, 2, 28)
    assert [t.title for t in services.generate_deadline_tasks(user, today=date(2026, 3, 5))] == ["O"]
    assert not DeadlineRuleRun.objects.filter(rule=off).exists()


def test_daily_job_only_enabled_users(user, other):
    services.create_rule(user, name="R", freq="monthly", day=1, shift_if_holiday=False)
    assert jobs.generate_all() >= 0
    assert Task.objects.filter(user=other).count() == 0
    assert Task.objects.filter(user=user, title="R").count() <= 1


def test_rule_soft_delete(user):
    r = services.create_rule(user, name="R", freq="monthly", day=1)
    services.delete_rule(user, r.pk)
    assert not selectors.list_rules(user).exists()
    from apps.calendars.models import DeadlineRule
    assert DeadlineRule.all_objects.filter(pk=r.pk).exists()


def test_pages_and_import_flow(client, user, other):
    client.force_login(user)
    assert client.get("/calendars/").status_code == 200
    f = SimpleUploadedFile("h.csv", "2026-01-01;Yılbaşı;holiday;1\n".encode(), content_type="text/csv")
    assert client.post("/calendars/import/", {"file": f}).status_code == 302
    html = client.get("/calendars/").content.decode()
    assert "Yılbaşı" in html and Holiday.objects.count() == 0
    client.post("/calendars/import/confirm/")
    assert Holiday.objects.get().is_estimated
    h = Holiday.objects.get()
    client.force_login(other)
    assert client.post(f"/calendars/holidays/{h.pk}/delete/").status_code == 404
    client.force_login(user)
    client.post("/calendars/rules/new/", {"name": "R", "freq": "monthly", "day": "5", "priority": "2"})
    assert selectors.list_rules(user).count() == 1
    rid = selectors.list_rules(user).get().pk
    client.post(f"/calendars/rules/{rid}/toggle/")
    assert not selectors.list_rules(user).get().enabled
    assert client.post(f"/calendars/holidays/{h.pk}/delete/").status_code == 302
    assert client.get("/calendars/").status_code == 200
