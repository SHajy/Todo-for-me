import pytest

from apps.core.errors import ConflictError, ObjectNotFoundError, ValidationFailedError
from apps.labels import selectors, services
from apps.tasks import selectors as tsel
from apps.tasks import services as tsrv


def test_create_strips_at_and_unique_ci(user):
    lab = services.create_label(user, name="@İş")
    assert lab.name == "İş"
    with pytest.raises(ConflictError):
        services.create_label(user, name="iş")


def test_same_name_other_user_ok(user, other):
    services.create_label(user, name="x")
    services.create_label(other, name="x")


def test_get_or_create(user):
    a = services.get_or_create_label(user, "Acil")
    assert services.get_or_create_label(user, "ACİL").pk == a.pk


def test_invalid_names_and_color(user):
    with pytest.raises(ValidationFailedError):
        services.create_label(user, name="")
    with pytest.raises(ValidationFailedError):
        services.create_label(user, name="x", color="red")


def test_rename_refreshes_task_search(user):
    lab = services.create_label(user, name="eski")
    tsrv.create_task(user, title="t", label_ids=[lab.pk])
    services.update_label(user, lab.pk, name="yeniad")
    assert tsel.search(user, "yeniad").count() == 1
    assert tsel.search(user, "eski").count() == 0


def test_delete_refreshes_and_removes(user):
    lab = services.create_label(user, name="gecici")
    tsrv.create_task(user, title="t", label_ids=[lab.pk])
    services.delete_label(user, lab.pk)
    assert tsel.search(user, "gecici").count() == 0


def test_idor(user, other):
    lab = services.create_label(other, name="x")
    with pytest.raises(ObjectNotFoundError):
        services.update_label(user, lab.pk, name="y")
    with pytest.raises(ObjectNotFoundError):
        services.delete_label(user, lab.pk)


def test_open_count(user):
    lab = services.create_label(user, name="x")
    t = tsrv.create_task(user, title="a", label_ids=[lab.pk])
    tsrv.create_task(user, title="b", label_ids=[lab.pk])
    tsrv.complete_task(user, t.pk)
    assert selectors.list_labels(user).get(pk=lab.pk).open_count == 1
