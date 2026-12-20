import pytest

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.projects import selectors, services
from apps.tasks import services as tsrv


def test_create_and_order(user):
    a, b = services.create_project(user, name="A"), services.create_project(user, name="B")
    assert b.order > a.order


def test_empty_name(user):
    with pytest.raises(ValidationFailedError):
        services.create_project(user, name=" ")


def test_update_and_unknown_field(user):
    p = services.create_project(user, name="A")
    p = services.update_project(user, p.pk, name="B", view="board", is_favorite=True)
    assert (p.name, p.view, p.is_favorite) == ("B", "board", True)
    with pytest.raises(ValidationFailedError):
        services.update_project(user, p.pk, user_id=3)
    with pytest.raises(ValidationFailedError):
        services.update_project(user, p.pk, view="x")


def test_parent_cycle_rejected(user):
    a = services.create_project(user, name="A")
    b = services.create_project(user, name="B", parent_id=a.pk)
    with pytest.raises(ValidationFailedError):
        services.update_project(user, a.pk, parent_id=b.pk)
    with pytest.raises(ValidationFailedError):
        services.update_project(user, a.pk, parent_id=a.pk)


def test_parent_of_other_user_404(user, other):
    p = services.create_project(other, name="x")
    with pytest.raises(ObjectNotFoundError):
        services.create_project(user, name="y", parent_id=p.pk)


def test_archive(user):
    p = services.create_project(user, name="A")
    services.archive_project(user, p.pk)
    assert not selectors.list_projects(user)
    assert selectors.list_projects(user, include_archived=True).count() == 1
    services.archive_project(user, p.pk, archived=False)
    assert selectors.list_projects(user).count() == 1


def test_delete_cascades_soft(user):
    a = services.create_project(user, name="A")
    b = services.create_project(user, name="B", parent_id=a.pk)
    services.create_section(user, a.pk, "S")
    t = tsrv.create_task(user, title="x", project_id=b.pk)
    services.delete_project(user, a.pk)
    assert not selectors.list_projects(user, include_archived=True)
    with pytest.raises(ObjectNotFoundError):
        tsrv.update_task(user, t.pk, title="y")


def test_open_count_annotation(user):
    p = services.create_project(user, name="A")
    t = tsrv.create_task(user, title="x", project_id=p.pk)
    tsrv.create_task(user, title="y", project_id=p.pk)
    tsrv.complete_task(user, t.pk)
    assert selectors.list_projects(user).get(pk=p.pk).open_count == 1


def test_sections_crud_and_delete_unsets_tasks(user, other):
    p = services.create_project(user, name="A")
    s = services.create_section(user, p.pk, "S")
    services.update_section(user, s.pk, name="S2")
    t = tsrv.create_task(user, title="x", section_id=s.pk)
    services.delete_section(user, s.pk)
    assert tsrv.update_task(user, t.pk, title="x").section_id is None
    with pytest.raises(ObjectNotFoundError):
        services.create_section(other, p.pk, "z")
    with pytest.raises(ObjectNotFoundError):
        selectors.get_section(other, s.pk)


def test_find_by_name_turkish(user):
    services.create_project(user, name="Işık")
    assert selectors.find_by_name(user, "ISIK")
