from datetime import date, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.core.errors import ObjectNotFoundError
from apps.labels import services as lsrv
from apps.projects import services as psrv
from apps.tasks import selectors, services

TODAY = date(2026, 3, 4)
D = timedelta


def mk(user, title="t", **kw):
    return services.create_task(user, title=title, **kw)


def titles(qs):
    return [t.title for t in qs]


def test_views(user):
    mk(user, "inbox")
    mk(user, "late", due_date=TODAY - D(days=1))
    mk(user, "today", due_date=TODAY)
    mk(user, "soon", due_date=TODAY + D(days=3))
    mk(user, "far", due_date=TODAY + D(days=30))
    p = psrv.create_project(user, name="P")
    mk(user, "proj", project_id=p.pk)
    done = mk(user, "done", due_date=TODAY)
    services.complete_task(user, done.pk)
    assert set(titles(selectors.inbox(user))) == {"inbox", "late", "today", "soon", "far"}
    assert titles(selectors.today(user, TODAY)) == ["today"]
    assert titles(selectors.overdue(user, TODAY)) == ["late"]
    assert titles(selectors.upcoming(user, TODAY)) == ["soon"]
    assert titles(selectors.by_project(user, p.pk)) == ["proj"]
    assert selectors.counts(user, TODAY) == {"inbox": 5, "today": 1, "overdue": 1, "upcoming": 1}


def test_today_includes_my_day(user):
    t = mk(user, "md")
    services.add_to_my_day(user, t.pk)
    from django.utils import timezone
    assert titles(selectors.today(user, timezone.localdate())) == ["md"]


def test_upcoming_days_param(user):
    mk(user, "x", due_date=TODAY + D(days=10))
    assert not selectors.upcoming(user, TODAY)
    assert selectors.upcoming(user, TODAY, days=14).count() == 1


def test_by_label(user):
    lab = lsrv.create_label(user, name="L")
    mk(user, "a", label_ids=[lab.pk])
    mk(user, "b")
    assert titles(selectors.by_label(user, lab.pk)) == ["a"]


def test_search_turkish_insensitive(user):
    mk(user, "Çay İçmeyi Unutma")
    mk(user, "başka")
    assert titles(selectors.search(user, "cay icmeyi")) == ["Çay İçmeyi Unutma"]
    assert titles(selectors.search(user, "ÇAY")) == ["Çay İçmeyi Unutma"]
    assert not selectors.search(user, "")


def test_search_finds_description_and_label(user):
    lab = lsrv.create_label(user, name="Acil")
    mk(user, "a", description="Fatura detayı", label_ids=[lab.pk])
    assert selectors.search(user, "fatura").count() == 1
    assert selectors.search(user, "acil").count() == 1


def test_counts_annotations(user):
    t = mk(user, "p")
    c = mk(user, "c", parent_id=t.pk)
    mk(user, "c2", parent_id=t.pk)
    services.complete_task(user, c.pk)
    it = services.add_checklist_item(user, t.pk, "x")
    services.add_checklist_item(user, t.pk, "y")
    services.update_checklist_item(user, it.pk, done=True)
    got = selectors.get_task(user, t.pk)
    assert (got.subtask_count, got.subtask_done_count) == (2, 1)
    assert (got.checklist_count, got.checklist_done_count) == (2, 1)


def test_get_task_idor_and_bad_id(user, other):
    t = mk(other, "x")
    with pytest.raises(ObjectNotFoundError):
        selectors.get_task(user, t.pk)
    with pytest.raises(ObjectNotFoundError):
        selectors.get_task(user, "abc")


def test_lists_isolated(user, other):
    mk(other, "secret", due_date=TODAY)
    assert not selectors.inbox(user) and not selectors.today(user, TODAY)
    assert not selectors.search(user, "secret")


def test_no_n_plus_one(user):
    labs = [lsrv.create_label(user, name=f"l{i}") for i in range(3)]
    p = psrv.create_project(user, name="P")
    for i in range(15):
        t = mk(user, f"t{i}", label_ids=[lab.pk for lab in labs], project_id=p.pk, due_date=TODAY)
        services.add_checklist_item(user, t.pk, "c")
    with CaptureQueriesContext(connection) as ctx:
        rows = list(selectors.today(user, TODAY))
        for r in rows:
            _ = [lab.name for lab in r.labels.all()], r.project.name, r.subtask_count, r.checklist_count
    assert len(rows) == 15 and len(ctx) <= 3
