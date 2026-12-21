from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.activity import services as act
from apps.activity.models import ActivityEvent, ImmutableRecordError
from apps.core.errors import ConflictError, ObjectNotFoundError, ValidationFailedError
from apps.tasks import hooks, services
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("a", password="x")


@pytest.fixture
def other():
    return get_user_model().objects.create_user("b", password="x")


def test_chain_links_and_verifies(user):
    e1 = act.log_event(user, "x.y.a", ("x.y", 1), {"n": 1})
    e2 = act.log_event(user, "x.y.b", None, {"n": 2})
    assert e1.prev_hash == "" and e2.prev_hash == e1.hash and len(e1.hash) == 64
    assert act.verify_chain(user) == []
    call_command("aktivite_dogrula")


def test_secrets_are_redacted(user):
    e = act.log_event(user, "a.b.c", None, {"password": "p", "nested": {"api_token": "t"}, "ok": 1})
    assert e.data == {"password": "[redacted]", "nested": {"api_token": "[redacted]"}, "ok": 1}


def test_immutable(user):
    e = act.log_event(user, "a.b.c")
    e.verb = "z"
    with pytest.raises(ImmutableRecordError):
        e.save()
    with pytest.raises(ImmutableRecordError):
        e.delete()
    with pytest.raises(ImmutableRecordError):
        ActivityEvent.objects.filter(pk=e.pk).update(verb="z")
    with pytest.raises(ImmutableRecordError):
        ActivityEvent.objects.filter(pk=e.pk).delete()
    ActivityEvent.objects.filter(pk=e.pk).update(undone_at=timezone.now())  # allowed


def test_tamper_detected(user):
    e = act.log_event(user, "a.b.c", None, {"v": 1})
    act.log_event(user, "a.b.d")
    # bypass the guard the way a DB admin would
    from django.db import connection
    with connection.cursor() as cur:
        cur.execute("UPDATE activity_activityevent SET data = %s WHERE id = %s", ['{"v": 2}', e.pk])
    assert act.verify_chain(user) == [e.pk]
    with pytest.raises(CommandError):
        call_command("aktivite_dogrula")


def test_undone_at_not_part_of_hash(user):
    e = act.log_event(user, "tasks.task.complete", None)
    ActivityEvent.objects.filter(pk=e.pk).update(undone_at=timezone.now())
    assert act.verify_chain(user) == []


def test_chains_are_per_user(user, other):
    act.log_event(user, "a.b.c")
    assert act.log_event(other, "a.b.c").prev_hash == ""


def test_undo_other_users_event_is_404(user, other):
    e = act.log_event(user, "tasks.task.delete", None)
    with pytest.raises(ObjectNotFoundError):
        act.undo(other, e.pk)


def test_undo_unknown_verb(user):
    e = act.log_event(user, "nope.nope.nope")
    with pytest.raises(ValidationFailedError):
        act.undo(user, e.pk)


def test_complete_undo_roundtrip_and_double(user):
    t = services.create_task(user, title="A", due_date=date(2030, 1, 1))
    services.complete_task(user, t.pk)
    ev = ActivityEvent.objects.get(verb="tasks.task.complete")
    act.undo(user, ev.pk)
    t = Task.objects.get(pk=t.pk)
    assert t.status == "todo" and t.completed_at is None
    with pytest.raises(ConflictError):
        act.undo(user, ev.pk)
    assert act.verify_chain(user) == []
    assert ActivityEvent.objects.filter(verb="activity.event.undo").count() == 1


def test_recurring_complete_undo_restores_date_and_checklist(user):
    t = services.create_task(user, title="R", due_date=timezone.localdate(),
                             recurrence={"freq": "daily", "interval": 1})
    services.add_checklist_item(user, t.pk, "x")
    from apps.tasks.models import ChecklistItem
    ChecklistItem.objects.update(done=True)
    services.complete_task(user, t.pk)
    assert Task.objects.get(pk=t.pk).due_date > timezone.localdate()
    act.undo(user, ActivityEvent.objects.get(verb="tasks.task.complete").pk)
    assert Task.objects.get(pk=t.pk).due_date == timezone.localdate()
    assert ChecklistItem.objects.get().done is True


def test_delete_snooze_move_undo(user):
    t = services.create_task(user, title="A", due_date=date(2030, 1, 1))
    services.snooze_task(user, t.pk, date(2030, 2, 2))
    act.undo(user, ActivityEvent.objects.get(verb="tasks.task.snooze").pk)
    assert Task.objects.get(pk=t.pk).due_date == date(2030, 1, 1)
    services.delete_task(user, t.pk)
    act.undo(user, ActivityEvent.objects.get(verb="tasks.task.delete").pk)
    assert Task.objects.filter(pk=t.pk).exists()
    from apps.projects.services import create_project
    p = create_project(user, name="P")
    services.move_task(user, t.pk, project_id=p.pk)
    act.undo(user, ActivityEvent.objects.get(verb="tasks.task.move").pk)
    assert Task.objects.get(pk=t.pk).project_id is None


def test_bulk_single_event_and_undo(user):
    ts = [services.create_task(user, title=f"T{i}", due_date=date(2030, 1, 1)) for i in range(3)]
    ids = [t.pk for t in ts]
    assert services.bulk_action(user, ids, "reschedule", to=date(2030, 5, 5)) == 3
    assert ActivityEvent.objects.filter(verb="tasks.task.bulk").count() == 1
    assert not ActivityEvent.objects.filter(verb="tasks.task.snooze").exists()
    act.undo(user, ActivityEvent.objects.get(verb="tasks.task.bulk").pk)
    assert set(Task.objects.values_list("due_date", flat=True)) == {date(2030, 1, 1)}
    services.bulk_action(user, ids, "delete")
    act.undo(user, ActivityEvent.objects.filter(verb="tasks.task.bulk").first().pk)
    assert Task.objects.count() == 3
    services.bulk_action(user, ids, "label", add=[], remove=[])
    with pytest.raises(ValidationFailedError):
        act.undo(user, ActivityEvent.objects.filter(verb="tasks.task.bulk").first().pk)


def test_undo_http_and_ui_toast_url(client, user, other):
    client.force_login(user)
    t = services.create_task(user, title="A", due_date=timezone.localdate())
    r = client.post(f"/ui/gorev/{t.pk}/complete/").json()
    assert r["undo"]["action"] == "uncomplete" and r["undo"]["url"].startswith("/geri-al/")
    assert client.post(r["undo"]["url"]).json()["ok"]
    assert Task.objects.get(pk=t.pk).status == "todo"
    assert client.post(r["undo"]["url"]).status_code == 409
    assert client.get(r["undo"]["url"]).status_code == 405
    client.force_login(other)
    ev = ActivityEvent.objects.filter(user=user).first()
    assert client.post(f"/geri-al/{ev.pk}/").status_code == 404


def test_hooks_fire_and_are_isolated(user):
    seen = []
    boom = lambda **kw: 1 / 0  # noqa: E731
    ok = lambda **kw: seen.append(kw["task"].pk)  # noqa: E731
    hooks.subscribe(hooks.SCHEDULE_CHANGED, boom)
    hooks.subscribe(hooks.SCHEDULE_CHANGED, ok)
    try:
        t = services.create_task(user, title="A", due_date=date.today() + timedelta(days=1))
        services.snooze_task(user, t.pk, date.today() + timedelta(days=3))
    finally:
        hooks.unsubscribe(hooks.SCHEDULE_CHANGED, boom)
        hooks.unsubscribe(hooks.SCHEDULE_CHANGED, ok)
    assert seen == [t.pk, t.pk]
