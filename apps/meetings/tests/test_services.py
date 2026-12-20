from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.meetings import actions, selectors, services, services_actions
from apps.meetings.models import Meeting
from apps.projects import services as project_services
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def test_models_are_synced_and_soft_deleted(user, meeting):
    assert meeting.uuid and meeting.sync_version >= 0
    services.delete_meeting(user, meeting.pk)
    assert not Meeting.objects.filter(pk=meeting.pk).exists()
    assert Meeting.all_objects.filter(pk=meeting.pk).exists()


def test_quick_create_parses_date_time_and_project(user):
    project = project_services.create_project(user, name="Satış")
    m = services.quick_create(user, "Müşteri görüşmesi yarın 14:00 #satış")
    assert m.title == "Müşteri görüşmesi" and m.project_id == project.pk
    local = m.starts_at.astimezone(services.user_tz(user))
    assert local.date() == timezone.localdate() + timedelta(days=1) and local.hour == 14


def test_quick_create_without_date_has_no_start(user):
    assert services.quick_create(user, "Fikir toplantısı").starts_at is None


def test_validation(user, meeting):
    with pytest.raises(ValidationFailedError):
        services.update_meeting(user, meeting.pk, title="  ")
    with pytest.raises(ValidationFailedError):
        services.update_meeting(user, meeting.pk, notes="x" * 20001)
    with pytest.raises(ValidationFailedError):
        services.update_meeting(user, meeting.pk, bogus=1)
    now = timezone.now()
    with pytest.raises(ValidationFailedError):
        services.update_meeting(user, meeting.pk, starts_at=now, ends_at=now - timedelta(hours=1))


def test_other_users_meeting_is_not_found(other, meeting):
    with pytest.raises(ObjectNotFoundError):
        selectors.get_meeting(other, meeting.pk)
    with pytest.raises(ObjectNotFoundError):
        services.update_meeting(other, meeting.pk, title="x")


def test_other_users_project_rejected(user, other):
    foreign = project_services.create_project(other, name="Gizli")
    m = services.create_meeting(user, title="t")
    with pytest.raises(ObjectNotFoundError):
        services.update_meeting(user, m.pk, project_id=foreign.pk)


def test_client_id_idempotent(user):
    import uuid
    cid = uuid.uuid4()
    a = services.create_meeting(user, title="a", client_id=cid)
    b = services.create_meeting(user, title="a", client_id=cid)
    assert a.pk == b.pk


def test_upcoming_and_past(user):
    now = timezone.now()
    future = services.create_meeting(user, title="f", starts_at=now + timedelta(days=1))
    old = services.create_meeting(user, title="o", starts_at=now - timedelta(days=3))
    assert [m.pk for m in selectors.upcoming(user)] == [future.pk]
    assert [m.pk for m in selectors.past(user)] == [old.pk]


def test_extract_action_lines():
    notes = "intro\n- [ ] Teklif gönder\n- [x] bitti\nTODO: Ara\nyapılacak: Rapor\n* [ ] teklif   GÖNDER\nnot todo: x"  # noqa: E501
    found = actions.extract(notes)
    assert [a["text"] for a in found] == ["Teklif gönder", "Ara", "Rapor"]  # dup folded, [x] ignored


def test_create_tasks_dedupes_and_links(user):
    project = project_services.create_project(user, name="P")
    m = services.create_meeting(user, title="Plan", project_id=project.pk,
                                notes="- [ ] Sözleşmeyi oku\nTODO: Fatura kes")
    first = services_actions.create_tasks_from_notes(user, m.pk)
    again = services_actions.create_tasks_from_notes(user, m.pk)
    assert len(first) == 2 and again == []
    assert Task.objects.filter(user=user).count() == 2
    assert all(t.project_id == project.pk and "Plan" in t.description for t in first)
    panel = services_actions.panel(user, m)
    assert all(row["item"] and row["item"].task_id for row in panel)


def test_create_single_line_by_key_and_new_line_later(user):
    m = services.create_meeting(user, title="T", notes="- [ ] Bir")
    services_actions.create_tasks_from_notes(user, m.pk)
    services.update_meeting(user, m.pk, notes="- [ ] Bir\n- [ ] İki")
    key = actions.extract("- [ ] İki")[0]["key"]
    made = services_actions.create_tasks_from_notes(user, m.pk, [key])
    assert [t.title for t in made] == ["İki"]
    with pytest.raises(ValidationFailedError):
        services_actions.create_tasks_from_notes(user, m.pk, ["nope"])


def test_other_user_cannot_make_tasks(other, meeting):
    with pytest.raises(ObjectNotFoundError):
        services_actions.create_tasks_from_notes(other, meeting.pk)


def test_reminder_creates_task_with_relative_reminder(user):
    m = services.create_meeting(user, title="Sunum", starts_at=timezone.now() + timedelta(days=2))
    task = services.create_reminder(user, m.pk, 30)
    assert task.reminders.count() == 1 and task.reminders.first().minutes_before == 30
    services.create_reminder(user, m.pk, 60)  # reuses task, replaces reminder
    m.refresh_from_db()
    assert m.reminder_task_id == task.pk and task.reminders.count() == 1
    no_start = services.create_meeting(user, title="x")
    with pytest.raises(ValidationFailedError):
        services.create_reminder(user, no_start.pk)
