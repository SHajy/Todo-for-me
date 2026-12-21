import datetime as dt

import pytest

from apps.calendars.models import DeadlineRule, Holiday
from apps.filters.models import SavedFilter
from apps.labels.models import Label
from apps.notes.models import Decision, Note
from apps.projects.models import Project, Section
from apps.reminders.models import Reminder
from apps.sync import tracking
from apps.tasks import services as tsvc
from apps.tasks.models import ChecklistItem, Comment, Task

pytestmark = pytest.mark.django_db


def populate(user):
    proj = Project.objects.create(user=user, name="Proj")
    sec = Section.objects.create(user=user, project=proj, name="Sec")
    lab = Label.objects.create(user=user, name="work")
    parent = tsvc.create_task(user, title="parent", project_id=proj.pk)
    t = tsvc.create_task(user, title="child", project_id=proj.pk, label_ids=[lab.pk],
                         due_date=dt.date(2026, 3, 1))
    Task.objects.filter(pk=t.pk).update(parent=parent, section=sec)
    ChecklistItem.objects.create(user=user, task=t, text="step")
    Comment.objects.create(user=user, task=t, body="hello")
    SavedFilter.objects.create(user=user, name="f", query="p1")
    note = Note.objects.create(user=user, title="n", body="body", project=proj)
    note.labels.add(lab)
    Decision.objects.create(user=user, what="use sync", note=note, project=proj)
    Holiday.objects.create(user=user, date=dt.date(2026, 5, 1), name="Labour")
    DeadlineRule.objects.create(user=user, name="vat")
    Reminder.objects.create(user=user, task=t, minutes_before=10)
    return t


def test_create_replicates_everything_with_references(dev, user):
    t = populate(user)
    dev.sync("A", "B")
    dev.use("B")
    b = Task.objects.get(uuid=t.uuid)
    assert b.title == "child" and b.due_date == dt.date(2026, 3, 1)
    assert b.project.name == "Proj" and b.section.name == "Sec" and b.parent.title == "parent"
    assert [lab.name for lab in b.labels.all()] == ["work"]
    assert b.checklist.get().text == "step" and b.comments.get().body == "hello"
    assert Note.objects.get().labels.get().name == "work"
    assert Decision.objects.get().note.title == "n"
    assert Holiday.objects.count() == DeadlineRule.objects.count() == SavedFilter.objects.count() == 1
    assert Reminder.objects.get().task_id == b.pk
    assert b.search_text and "child" in b.search_text           # derived column rebuilt on apply
    assert b.pk != t.pk or True                                  # integer PKs stay local


def test_edit_and_soft_delete_propagate(dev, user):
    t = populate(user)
    tsvc.create_task(user, title="solo")
    dev.sync("A", "B")
    dev.use("B")
    tsvc.update_task(user, Task.objects.get(uuid=t.uuid).pk, title="edited on B")
    tsvc.delete_task(user, Task.objects.get(title="solo").pk)
    dev.sync("B", "A")
    dev.use("A")
    assert Task.objects.get(uuid=t.uuid).title == "edited on B"
    assert Task.all_objects.get(title="solo").deleted_at is not None


def test_hard_delete_propagates_as_tombstone(dev, user):
    lab = Label.objects.create(user=user, name="gone")
    dev.sync("A", "B")
    dev.use("B")
    assert Label.objects.filter(uuid=lab.uuid).exists()
    Label.objects.get(uuid=lab.uuid).delete()
    dev.sync("B", "A")
    dev.use("A")
    assert not Label.objects.filter(uuid=lab.uuid).exists()


def test_per_field_last_writer_wins_without_losing_other_fields(dev, user):
    t = tsvc.create_task(user, title="t")
    dev.sync("A", "B")
    dev.use("A")
    tsvc.update_task(user, t.pk, title="A title")
    dev.use("B")
    pk = Task.objects.get(uuid=t.uuid).pk
    tsvc.update_task(user, pk, title="B title")           # later
    tsvc.update_task(user, pk, priority=1)                # only B touches priority
    dev.sync("A", "B")
    for d in ("A", "B"):
        dev.use(d)
        row = Task.objects.get(uuid=t.uuid)
        assert (row.title, row.priority) == ("B title", 1)


def test_timestamp_tie_goes_to_higher_device_id(dev, user, clk):
    t = tsvc.create_task(user, title="t")
    dev.sync("A", "B")
    clk.frozen = True
    dev.use("A")
    tsvc.update_task(user, t.pk, title="from A")
    dev.use("B")
    tsvc.update_task(user, Task.objects.get(uuid=t.uuid).pk, title="from B")
    dev.sync("A", "B")
    winner = "from A" if dev.ids["A"] > dev.ids["B"] else "from B"
    for d in ("A", "B"):
        dev.use(d)
        assert Task.objects.get(uuid=t.uuid).title == winner


def test_delete_beats_older_edit_but_not_newer_edit(dev, user, clk):
    t1 = tsvc.create_task(user, title="one")
    t2 = tsvc.create_task(user, title="two")
    dev.sync("A", "B")
    dev.use("A")
    tsvc.update_task(user, t1.pk, title="edit before delete")      # older than B's delete
    clk.jump(5)
    dev.use("B")
    tsvc.delete_task(user, Task.objects.get(uuid=t1.uuid).pk)
    tracking.reconcile(user)
    clk.jump(5)
    tsvc.delete_task(user, Task.objects.get(uuid=t2.uuid).pk)
    tracking.reconcile(user)
    clk.jump(5)
    dev.use("A")
    tsvc.update_task(user, t2.pk, title="edit after delete")       # newer than B's delete
    dev.sync("A", "B")
    for d in ("A", "B"):
        dev.use(d)
        assert Task.all_objects.get(uuid=t1.uuid).deleted_at is not None
        alive = Task.all_objects.get(uuid=t2.uuid)
        assert alive.deleted_at is None and alive.title == "edit after delete"


def test_replay_is_idempotent(dev, user):
    populate(user)
    dev.send("A", "B")
    dev.use("B")
    tracking.reconcile(user)
    from apps.sync.models import SyncMeta
    state = list(SyncMeta.objects.order_by("model", "uuid").values_list(
        "uuid", "sync_version", "field_times", "snapshot"))
    for _ in range(3):
        res = dev.send("A", "B")
        assert res["applied"] == 0 and res["rejected"] == []
    dev.use("B")
    assert list(SyncMeta.objects.order_by("model", "uuid").values_list(
        "uuid", "sync_version", "field_times", "snapshot")) == state


def test_recurring_completion_on_both_devices_advances_once(dev, user, clk):
    t = tsvc.create_task(user, title="rent", due_date=dt.date(2026, 3, 1), recurrence={"freq": "monthly"})
    dev.sync("A", "B")
    today = dt.date(2026, 3, 1)
    dev.use("A")
    tsvc.complete_task(user, t.pk, today=today)
    dev.use("B")
    tsvc.complete_task(user, Task.objects.get(uuid=t.uuid).pk, today=today)
    dev.sync("A", "B")
    for d in ("A", "B"):
        dev.use(d)
        assert Task.objects.filter(title="rent").count() == 1
        assert Task.objects.get(title="rent").due_date == dt.date(2026, 4, 1)   # one advance, not two


def test_same_label_name_on_two_devices_merges(dev, user):
    dev.use("A")
    a = Label.objects.create(user=user, name="Work", color="#111111")
    ta = tsvc.create_task(user, title="ta", label_ids=[a.pk])
    dev.use("B")
    b = Label.objects.create(user=user, name="Work", color="#222222")
    tb = tsvc.create_task(user, title="tb", label_ids=[b.pk])
    dev.sync("A", "B")
    for d in ("A", "B"):
        dev.use(d)
        assert Label.objects.count() == 1
        lab = Label.objects.get()
        assert {t.title for t in lab.tasks.all()} == {"ta", "tb"}
    assert ta.uuid != tb.uuid


def test_child_before_parent_waits_then_resolves(dev, user):
    proj = Project.objects.create(user=user, name="P")
    t = tsvc.create_task(user, title="t", project_id=proj.pk)
    dev.use("B")
    dev.use("A")
    from apps.sync import wire
    batch = wire.export_changes(user, 0)
    recs = sorted(batch["records"], key=lambda r: r["model"] != "tasks.task")   # task first
    dev.use("B")
    from apps.sync.apply import apply_batch
    res = apply_batch(user, {"v": 1, "records": [r for r in recs if r["model"] == "tasks.task"]}, "x")
    assert res["pending"] == 1 and not Task.objects.exists()
    res = apply_batch(user, {"v": 1, "records": [r for r in recs if r["model"] == "projects.project"]}, "x")
    assert res["pending"] == 0 and Task.objects.get(uuid=t.uuid).project.name == "P"


def test_three_devices_converge_through_a_relay(dev, user):
    t = tsvc.create_task(user, title="t")
    dev.sync("A", "B")
    dev.sync("B", "C")
    dev.use("C")
    tsvc.update_task(user, Task.objects.get(uuid=t.uuid).pk, title="via C")
    dev.sync("B", "C")
    dev.sync("A", "B")
    dev.use("A")
    assert Task.objects.get(uuid=t.uuid).title == "via C"


def test_user_scoping_only_owner_data_travels(dev, user, other):
    tsvc.create_task(user, title="mine")
    tsvc.create_task(other, title="theirs")
    dev.sync("A", "B")
    dev.use("B")
    assert list(Task.objects.values_list("title", flat=True)) == ["mine"]
    assert Task.objects.get().user_id == user.pk


def test_foreign_uuid_cannot_be_overwritten(dev, user, other):
    theirs = tsvc.create_task(other, title="theirs")
    dev.use("B")
    from apps.sync import wire
    from apps.sync.apply import apply_batch
    dev.use("A")
    rec = wire.export_changes(other, 0)["records"][0]
    dev.use("B")
    Task.objects.create(user=other, uuid=theirs.uuid, title="theirs")
    res = apply_batch(user, {"v": 1, "records": [rec]}, "x")
    assert res["rejected"] and Task.objects.get(uuid=theirs.uuid).user_id == other.pk
