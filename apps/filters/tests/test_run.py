from datetime import date, timedelta

import pytest

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.filters import selectors, services
from apps.filters.query import FilterSyntaxError
from apps.labels import services as lsrv
from apps.projects import services as psrv
from apps.tasks import services as tsrv

TODAY = date(2026, 3, 4)
D = timedelta


def mk(user, title, **kw):
    return tsrv.create_task(user, title=title, **kw)


def run(user, q):
    return sorted(t.title for t in selectors.run_filter(user, q, TODAY))


@pytest.fixture
def data(user):
    work = lsrv.create_label(user, name="iş")
    someday = lsrv.create_label(user, name="bir_gün")
    parent = psrv.create_project(user, name="Ana Proje")
    child = psrv.create_project(user, name="Alt", parent_id=parent.pk)
    mk(user, "a", due_date=TODAY, priority=1, label_ids=[work.pk])
    mk(user, "b", due_date=TODAY, priority=2)
    mk(user, "c", due_date=TODAY - D(days=2))
    mk(user, "d", due_date=TODAY + D(days=3), label_ids=[someday.pk])
    mk(user, "e", due_date=TODAY + D(days=3))
    mk(user, "f", due_date=TODAY + D(days=1), project_id=parent.pk)
    mk(user, "g", project_id=child.pk, description="Rapor taslağı")
    done = mk(user, "h", due_date=TODAY)
    tsrv.complete_task(user, done.pk)
    return user


def test_today_p1_label(data):
    assert run(data, "bugün & p1 & @iş") == ["a"]
    assert run(data, "today & p1 & @IŞ") == ["a"]


def test_overdue_or_week_not_label(data):
    assert run(data, "gecikmiş | (7 gün & !@bir_gün)") == ["a", "b", "c", "e", "f"]


def test_done_excluded(data):
    assert "h" not in run(data, "bugün")


def test_tomorrow_and_nodate(data):
    assert run(data, "yarın") == ["f"]
    assert run(data, "tarihsiz") == ["g"]
    assert run(data, "no date") == ["g"]


def test_priority(data):
    assert run(data, "p2") == ["b"]


def test_project_vs_tree(data):
    assert run(data, '#"Ana Proje"') == ["f"]
    assert run(data, '##"Ana Proje"') == ["f", "g"]
    assert run(data, "#alt") == ["g"]
    assert run(data, "##ANA PROJE".replace(" ", "_")) == []


def test_search(data):
    assert run(data, "ara:rapor") == ["g"]
    assert run(data, "ara:RAPOR & tarihsiz") == ["g"]
    assert run(data, 'ara:"taslagi"') == ["g"]


def test_unknown_label_project_empty_not_error(data):
    assert run(data, "@yok") == []
    assert run(data, "#yok") == []
    assert run(data, "##yok") == []


def test_negated_unknown_matches_all(data):
    assert len(run(data, "!@yok")) == 7


def test_syntax_error_raised(data):
    with pytest.raises(FilterSyntaxError):
        run(data, "bugün &")


def test_isolated_between_users(data, other):
    assert run(other, "bugün | tarihsiz | gecikmiş") == []
    assert run(other, "@iş") == []


def test_no_duplicates_with_multi_labels(user):
    l1, l2 = lsrv.create_label(user, name="x"), lsrv.create_label(user, name="y")
    mk(user, "a", label_ids=[l1.pk, l2.pk])
    assert run(user, "@x | @y") == ["a"]


def test_saved_filter_crud(user, other):
    f = services.create_filter(user, name="Odak", query="bugün & p1")
    assert selectors.list_filters(user).count() == 1
    f = services.update_filter(user, f.pk, name="Odak 2", query="p2")
    assert (f.name, f.query) == ("Odak 2", "p2")
    with pytest.raises(ObjectNotFoundError):
        selectors.get_filter(other, f.pk)
    with pytest.raises(ObjectNotFoundError):
        services.delete_filter(other, f.pk)
    services.delete_filter(user, f.pk)
    assert not selectors.list_filters(user)


def test_saved_filter_invalid_query(user):
    with pytest.raises(ValidationFailedError):
        services.create_filter(user, name="x", query="bugün &")
    f = services.create_filter(user, name="x", query="p1")
    with pytest.raises(FilterSyntaxError):
        services.update_filter(user, f.pk, query="(")
