import uuid
from datetime import date, time, timedelta

import pytest
from django.utils import timezone

from apps.core.errors import ConflictError, ObjectNotFoundError, ValidationFailedError
from apps.labels import services as lsrv
from apps.projects import services as psrv
from apps.tasks import selectors, services
from apps.tasks.models import Task

TODAY = date(2026, 3, 4)


def mk(user, title="t", **kw):
    return services.create_task(user, title=title, **kw)


def test_create_basic(user):
    t = mk(user, "  Rapor  ", priority=2, due_date=TODAY)
    assert t.title == "Rapor" and t.priority == 2 and t.status == "todo"


def test_create_empty_title(user):
    with pytest.raises(ValidationFailedError):
        mk(user, "   ")


def test_create_unknown_field(user):
    with pytest.raises(ValidationFailedError):
        mk(user, "x", bogus=1)


def test_create_invalid_priority(user):
    with pytest.raises(ValidationFailedError):
        mk(user, "x", priority=9)


def test_create_with_labels_and_search_text(user):
    lab = lsrv.create_label(user, name="İş")
    t = mk(user, "Çay Molası", label_ids=[lab.pk])
    assert "cay molasi" in t.search_text and "is" in t.search_text.split()


def test_create_with_other_users_project_is_404(user, other):
    p = psrv.create_project(other, name="x")
    with pytest.raises(ObjectNotFoundError):
        mk(user, "x", project_id=p.pk)


def test_create_with_other_users_label_is_404(user, other):
    lab = lsrv.create_label(other, name="x")
    with pytest.raises(ObjectNotFoundError):
        mk(user, "x", label_ids=[lab.pk])


def test_section_sets_project(user):
    p = psrv.create_project(user, name="P")
    s = psrv.create_section(user, p.pk, "S")
    t = mk(user, "x", section_id=s.pk)
    assert t.project_id == p.pk and t.section_id == s.pk


def test_section_project_mismatch(user):
    p1, p2 = psrv.create_project(user, name="A"), psrv.create_project(user, name="B")
    s = psrv.create_section(user, p1.pk, "S")
    with pytest.raises(ValidationFailedError):
        mk(user, "x", section_id=s.pk, project_id=p2.pk)


def test_subtask_inherits_project_and_depth_limit(user):
    p = psrv.create_project(user, name="P")
    parent = mk(user, "a", project_id=p.pk)
    child = mk(user, "b", parent_id=parent.pk)
    assert child.project_id == p.pk
    with pytest.raises(ValidationFailedError):
        mk(user, "c", parent_id=child.pk)


def test_update_changes_search_text(user):
    t = mk(user, "eski")
    t = services.update_task(user, t.pk, title="Yeni Başlık")
    assert "yeni baslik" in t.search_text


def test_update_clear_recurrence_clears_text(user):
    t = mk(user, "x", recurrence={"freq": "daily"}, recurrence_text="her gün", due_date=TODAY)
    t = services.update_task(user, t.pk, recurrence=None)
    assert t.recurrence is None and t.recurrence_text == ""


def test_update_invalid_recurrence(user):
    t = mk(user, "x")
    with pytest.raises(ValidationFailedError):
        services.update_task(user, t.pk, recurrence={"freq": "bad"})


def test_update_status_done_rejected(user):
    t = mk(user, "x")
    with pytest.raises(ValidationFailedError):
        services.update_task(user, t.pk, status="done")


def test_update_other_user_404(user, other):
    t = mk(other, "x")
    with pytest.raises(ObjectNotFoundError):
        services.update_task(user, t.pk, title="hack")


def test_complete_simple(user):
    t = services.complete_task(user, mk(user, "x").pk)
    assert t.status == "done" and t.completed_at


def test_complete_twice_conflict(user):
    t = mk(user, "x")
    services.complete_task(user, t.pk)
    with pytest.raises(ConflictError):
        services.complete_task(user, t.pk)


def test_complete_expected_due_mismatch(user):
    t = mk(user, "x", due_date=TODAY)
    with pytest.raises(ConflictError):
        services.complete_task(user, t.pk, expected_due_date=TODAY - timedelta(days=1))
    assert services.complete_task(user, t.pk, expected_due_date=TODAY).status == "done"


def test_complete_recurring_advances_same_task(user):
    t = mk(user, "x", due_date=date(2026, 3, 2), recurrence={"freq": "weekly", "weekdays": [0]},
           my_day_date=TODAY, deadline=date(2026, 3, 5))
    services.add_checklist_item(user, t.pk, "a")
    item = t.checklist.first() or services.add_checklist_item(user, t.pk, "a")
    services.update_checklist_item(user, item.pk, done=True)
    done = services.complete_task(user, t.pk, today=date(2026, 3, 2))
    assert done.pk == t.pk and done.status == "todo" and done.completed_at is None
    assert done.due_date == date(2026, 3, 9)
    assert done.deadline == date(2026, 3, 12) and done.my_day_date is None
    assert not any(i.done for i in done.checklist.all())
    assert Task.objects.count() == 1


def test_complete_recurring_late_keeps_rhythm(user):
    t = mk(user, "x", due_date=date(2026, 3, 2), recurrence={"freq": "daily", "interval": 3})
    done = services.complete_task(user, t.pk, today=date(2026, 3, 9))
    assert done.due_date == date(2026, 3, 11)  # rhythm 2,5,8,11


def test_complete_recurring_double_click_conflict(user):
    t = mk(user, "x", due_date=date(2026, 3, 2), recurrence={"freq": "daily"})
    services.complete_task(user, t.pk, expected_due_date=date(2026, 3, 2), today=date(2026, 3, 2))
    with pytest.raises(ConflictError):
        services.complete_task(user, t.pk, expected_due_date=date(2026, 3, 2), today=date(2026, 3, 2))


def test_uncomplete(user):
    t = mk(user, "x")
    services.complete_task(user, t.pk)
    t = services.uncomplete_task(user, t.pk)
    assert t.status == "todo" and t.completed_at is None


def test_delete_restore_with_subtasks(user):
    p = mk(user, "p")
    c = mk(user, "c", parent_id=p.pk)
    services.delete_task(user, p.pk)
    assert not Task.objects.filter(pk__in=[p.pk, c.pk]).exists()
    assert selectors.trash(user).count() == 2
    services.restore_task(user, p.pk)
    assert Task.objects.filter(pk__in=[p.pk, c.pk]).count() == 2


def test_restore_other_user_404(user, other):
    t = mk(other, "x")
    services.delete_task(other, t.pk)
    with pytest.raises(ObjectNotFoundError):
        services.restore_task(user, t.pk)


def test_move_to_project_and_inbox(user):
    p = psrv.create_project(user, name="P")
    t = mk(user, "x")
    t = services.move_task(user, t.pk, project_id=p.pk)
    assert t.project_id == p.pk
    t = services.move_task(user, t.pk, project_id=services.INBOX)
    assert t.project_id is None


def test_move_to_section_and_order(user):
    p = psrv.create_project(user, name="P")
    s = psrv.create_section(user, p.pk, "S")
    t = services.move_task(user, mk(user, "x").pk, section_id=s.pk, order=99)
    assert t.section_id == s.pk and t.project_id == p.pk and t.order == 99


def test_move_project_clears_old_section(user):
    p1, p2 = psrv.create_project(user, name="A"), psrv.create_project(user, name="B")
    s = psrv.create_section(user, p1.pk, "S")
    t = mk(user, "x", section_id=s.pk)
    t = services.move_task(user, t.pk, project_id=p2.pk)
    assert t.section_id is None and t.project_id == p2.pk


def test_my_day(user):
    t = services.add_to_my_day(user, mk(user, "x").pk)
    assert t.my_day_date == timezone.localdate()


def test_quick_add_example(user):
    t, created = services.quick_add(user, "yarın 10:00 müşteriyi ara #satış !1 @ahmet")
    assert created and t.title == "müşteriyi ara" and t.priority == 1
    assert t.due_time == time(10, 0) and t.project.name == "Satış"
    assert [lab.name for lab in t.labels.all()] == ["ahmet"]
    assert t.due_date == timezone.localdate() + timedelta(days=1)


def test_quick_add_reuses_project_and_label_case_insensitive(user):
    services.quick_add(user, "a #Satış @Ahmet")
    t, _ = services.quick_add(user, "b #SATIŞ @ahmet")
    from apps.labels.models import Label
    from apps.projects.models import Project
    assert Project.objects.count() == 1 and Label.objects.count() == 1 and t.project


def test_quick_add_empty_title(user):
    with pytest.raises(ValidationFailedError):
        services.quick_add(user, "yarın !1")
    with pytest.raises(ValidationFailedError):
        services.quick_add(user, "")


def test_quick_add_idempotent_client_id(user):
    cid = uuid.uuid4()
    t1, c1 = services.quick_add(user, "x", client_id=cid)
    t2, c2 = services.quick_add(user, "x", client_id=cid)
    assert c1 and not c2 and t1.pk == t2.pk and Task.objects.count() == 1


def test_quick_add_client_id_older_than_24h_creates_new(user):
    cid = uuid.uuid4()
    t1, _ = services.quick_add(user, "x", client_id=cid)
    Task.objects.filter(pk=t1.pk).update(created_at=timezone.now() - timedelta(hours=25))
    _, created = services.quick_add(user, "x", client_id=cid)
    assert created


def test_quick_add_client_id_other_user_not_shared(user, other):
    cid = uuid.uuid4()
    services.quick_add(other, "x", client_id=cid)
    _, created = services.quick_add(user, "x", client_id=cid)
    assert created


def test_quick_add_recurring(user):
    t, _ = services.quick_add(user, "her pazartesi toplantı")
    assert t.recurrence["weekdays"] == [0] and t.due_date.weekday() == 0
    assert t.recurrence_text == "her pazartesi"


def test_bulk_complete_move_reschedule_label_delete(user, other):
    a, b = mk(user, "a"), mk(user, "b")
    foreign = mk(other, "f")
    ids = [a.pk, b.pk, foreign.pk]
    p = psrv.create_project(user, name="P")
    lab = lsrv.create_label(user, name="L")
    assert services.bulk_action(user, ids, "move", project_id=p.pk) == 2
    assert services.bulk_action(user, ids, "reschedule", to=TODAY) == 2
    assert services.bulk_action(user, ids, "label", add=[lab.pk]) == 2
    assert lab.tasks.count() == 2 and "l" in selectors.get_task(user, a.pk).search_text
    assert services.bulk_action(user, ids, "complete") == 2
    assert services.bulk_action(user, ids, "complete") == 0
    assert services.bulk_action(user, ids, "delete") == 2
    foreign.refresh_from_db()
    assert foreign.deleted_at is None and foreign.project_id is None


def test_bulk_unknown_action(user):
    with pytest.raises(ValidationFailedError):
        services.bulk_action(user, [1], "explode")


def test_checklist_crud_and_idor(user, other):
    t = mk(user, "x")
    it = services.add_checklist_item(user, t.pk, "a")
    services.update_checklist_item(user, it.pk, done=True)
    with pytest.raises(ObjectNotFoundError):
        services.update_checklist_item(other, it.pk, done=False)
    with pytest.raises(ObjectNotFoundError):
        services.add_checklist_item(other, t.pk, "b")
    services.delete_checklist_item(user, it.pk)
    assert t.checklist.count() == 0
