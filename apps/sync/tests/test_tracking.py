import pytest

from apps.labels.models import Label
from apps.projects.models import Project
from apps.sync import registry, tracking
from apps.sync.models import Device, SyncMeta
from apps.tasks import services as tsvc
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def test_registry_covers_user_models():
    labels = set(registry.specs())
    assert {"projects.project", "projects.section", "labels.label", "tasks.task", "tasks.checklistitem",
            "tasks.comment", "filters.savedfilter", "notes.note", "notes.decision", "calendars.holiday",
            "calendars.deadlinerule", "reminders.reminder", "sync.syncblob"} <= labels
    spec = registry.get("tasks.task")
    assert "labels" in spec.m2ms and spec.fks["project"] == "projects.project"
    assert "search_text" not in spec.scalars and "updated_at" not in spec.scalars


def test_versions_increase_on_every_save(user, clk):
    t = tsvc.create_task(user, title="a")
    v1 = Task.objects.get(pk=t.pk).sync_version
    tsvc.update_task(user, t.pk, title="b")
    v2 = Task.objects.get(pk=t.pk).sync_version
    assert 0 < v1 < v2
    meta = SyncMeta.objects.get(model="tasks.task", uuid=t.uuid)
    assert meta.sync_version == v2 and meta.snapshot["title"] == "b"
    assert meta.field_times["title"] > meta.field_times["priority"]   # only the edited field moved


def test_soft_delete_is_a_tombstone_with_deleted_at(user, clk):
    t = tsvc.create_task(user, title="a")
    tsvc.delete_task(user, t.pk)          # services use QuerySet.update(): booked by reconcile
    tracking.reconcile(user)
    meta = SyncMeta.objects.get(model="tasks.task", uuid=t.uuid)
    assert meta.snapshot["deleted_at"] and not meta.tombstone_at


def test_hard_delete_creates_tombstone(user, clk):
    lab = Label.objects.create(user=user, name="x")
    lab.delete()
    meta = SyncMeta.objects.get(model="labels.label", uuid=lab.uuid)
    assert meta.tombstone_at


def test_reconcile_books_queryset_update(user, clk):
    p = Project.objects.create(user=user, name="p")
    before = SyncMeta.objects.get(uuid=p.uuid).sync_version
    Project.objects.filter(pk=p.pk).update(name="renamed")        # bypasses signals
    assert tracking.reconcile(user) == 1
    meta = SyncMeta.objects.get(uuid=p.uuid)
    assert meta.snapshot["name"] == "renamed" and meta.sync_version > before
    assert Project.objects.get(pk=p.pk).sync_version == meta.sync_version
    assert tracking.reconcile(user) == 0


def test_m2m_label_change_is_tracked(user, clk):
    lab = Label.objects.create(user=user, name="x")
    t = tsvc.create_task(user, title="a")
    tsvc.update_task(user, t.pk, label_ids=[lab.pk])
    assert SyncMeta.objects.get(uuid=t.uuid).snapshot["labels"] == [str(lab.uuid)]


def test_counter_is_monotonic_and_device_single_row(user, clk):
    a, b = Device.next_version(), Device.next_version()
    assert b == a + 1 and Device.objects.count() == 1


def test_existing_rows_get_versions_via_reconcile(user, clk):
    p = Project.objects.create(user=user, name="p")
    SyncMeta.objects.all().delete()
    Project.objects.filter(pk=p.pk).update(sync_version=0)
    tracking.reconcile(user)
    assert Project.objects.get(pk=p.pk).sync_version > 0
