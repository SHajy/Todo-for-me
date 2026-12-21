from datetime import date

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.core.text import fold

from .compile import compile_ast
from .models import SavedFilter
from .query import parse


class _Resolver:
    """Resolves label/project names (accent-insensitive) for one user."""

    def __init__(self, user):
        self.user = user

    def label_task_ids(self, name: str):
        from apps.labels.selectors import find_by_name
        from apps.tasks.models import Task
        label = find_by_name(self.user, name)
        if label is None:
            return None
        return Task.labels.through.objects.filter(label_id=label.pk).values("task_id")

    def project_ids(self, name: str, tree: bool) -> list[int]:
        from apps.projects import selectors as psel
        found = [p for p in psel.list_projects(self.user, include_archived=True)
                 if fold(p.name) == fold(name)]
        ids: list[int] = []
        for p in found:
            ids += psel.descendant_ids(self.user, p.pk) if tree else [p.pk]
        return ids


def run_filter(user, query: str, today: date):
    """Open tasks of ``user`` matching ``query`` (raises FilterSyntaxError)."""
    from apps.tasks.selectors import DATE_ORDER, open_tasks
    q = compile_ast(parse(query), today, _Resolver(user))
    return open_tasks(user).filter(q).order_by(*DATE_ORDER)


def list_filters(user):
    return scoped(SavedFilter.objects.all(), user).order_by("name")


def get_filter(user, filter_id) -> SavedFilter:
    try:
        return scoped(SavedFilter.objects.all(), user).get(pk=filter_id)
    except (SavedFilter.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Filter not found") from None
