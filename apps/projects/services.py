from django.db import transaction
from django.utils import timezone

from apps.core.errors import ValidationFailedError

from . import selectors
from .models import Project, Section

_PROJECT_FIELDS = {"name", "color", "is_favorite", "view", "order", "parent_id"}


def _name(name) -> str:
    name = (name or "").strip()
    if not name or len(name) > 120:
        raise ValidationFailedError("Name must be 1-120 characters")
    return name


def _next_order(qs) -> float:
    last = qs.order_by("-order").values_list("order", flat=True).first()
    return (last or 0) + 1


def _check_parent(user, project, parent_id):
    if parent_id is None:
        return None
    parent = selectors.get_project(user, parent_id)
    if project is not None and parent.pk in selectors.descendant_ids(user, project.pk):
        raise ValidationFailedError("A project cannot be its own ancestor")
    return parent


def create_project(user, *, name, color="#6366f1", parent_id=None, is_favorite=False,
                   view="list") -> Project:
    parent = _check_parent(user, None, parent_id)
    if view not in ("list", "board"):
        raise ValidationFailedError("view must be list or board")
    base = selectors.list_projects(user, include_archived=True)
    return Project.objects.create(user=user, name=_name(name), color=color, parent=parent,
                                  is_favorite=is_favorite, view=view, order=_next_order(base))


def update_project(user, project_id, **fields) -> Project:
    project = selectors.get_project(user, project_id)
    unknown = set(fields) - _PROJECT_FIELDS
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    if "parent_id" in fields:
        project.parent = _check_parent(user, project, fields.pop("parent_id"))
    if "name" in fields:
        project.name = _name(fields.pop("name"))
    if "view" in fields and fields["view"] not in ("list", "board"):
        raise ValidationFailedError("view must be list or board")
    for k, v in fields.items():
        setattr(project, k, v)
    project.save()
    return project



def archive_project(user, project_id, archived: bool = True) -> Project:
    project = selectors.get_project(user, project_id)
    project.is_archived = archived
    project.save(update_fields=["is_archived", "updated_at"])
    return project


@transaction.atomic
def delete_project(user, project_id) -> None:
    """Soft-delete the project, its sub-projects, sections and tasks."""
    from apps.tasks.models import Task
    selectors.get_project(user, project_id)
    ids = selectors.descendant_ids(user, project_id)
    ts = timezone.now()
    Task.objects.filter(user=user, project_id__in=ids).update(deleted_at=ts)
    Section.objects.filter(user=user, project_id__in=ids).update(deleted_at=ts)
    Project.objects.filter(user=user, pk__in=ids).update(deleted_at=ts)


def create_section(user, project_id, name) -> Section:
    project = selectors.get_project(user, project_id)
    return Section.objects.create(
        user=user, project=project, name=_name(name),
        order=_next_order(Section.objects.filter(user=user, project=project)))


def update_section(user, section_id, **fields) -> Section:
    section = selectors.get_section(user, section_id)
    unknown = set(fields) - {"name", "order"}
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    if "name" in fields:
        section.name = _name(fields["name"])
    if "order" in fields:
        section.order = fields["order"]
    section.save()
    return section


def delete_section(user, section_id) -> None:
    from apps.tasks.models import Task
    section = selectors.get_section(user, section_id)
    Task.objects.filter(user=user, section=section).update(section=None)
    section.delete()
