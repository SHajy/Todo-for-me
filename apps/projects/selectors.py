from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.core.text import fold

from .models import Project, Section


def list_projects(user, include_archived: bool = False):
    """Projects (ordered) with ``open_count`` (not-done top-level+sub tasks)."""
    from apps.tasks.models import Task
    sub = (Task.objects.filter(project=OuterRef("pk")).exclude(status="done")
           .values("project").annotate(c=Count("pk")).values("c"))
    qs = scoped(Project.objects.all(), user).annotate(
        open_count=Coalesce(Subquery(sub, output_field=IntegerField()), 0))
    return qs if include_archived else qs.filter(is_archived=False)


def get_project(user, project_id) -> Project:
    try:
        return scoped(Project.objects.all(), user).get(pk=project_id)
    except (Project.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Project not found") from None


def find_by_name(user, name: str) -> Project | None:
    f = fold(name)
    for p in scoped(Project.objects.filter(is_archived=False), user):
        if fold(p.name) == f:
            return p
    return None


def descendant_ids(user, project_id: int) -> list[int]:
    """The project id plus ids of all sub-projects."""
    rows = list(scoped(Project.objects.all(), user).values_list("pk", "parent_id"))
    kids: dict[int, list[int]] = {}
    for pk, parent in rows:
        kids.setdefault(parent, []).append(pk)
    out, stack = [], [project_id]
    while stack:
        cur = stack.pop()
        if cur in out:
            continue
        out.append(cur)
        stack.extend(kids.get(cur, []))
    return out


def list_sections(user, project_id):
    get_project(user, project_id)
    return scoped(Section.objects.filter(project_id=project_id), user)


def get_section(user, section_id) -> Section:
    try:
        return scoped(Section.objects.all(), user).get(pk=section_id)
    except (Section.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Section not found") from None



