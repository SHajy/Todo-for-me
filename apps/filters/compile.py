"""AST -> Django Q."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Protocol

from django.db.models import Q

from apps.core.text import fold

from .query import And, Not, Or, Term

_NONE = Q(pk__in=[])


class Resolver(Protocol):
    def label_task_ids(self, name: str): ...
    def project_ids(self, name: str, tree: bool) -> list[int]: ...


def compile_ast(node, today: date, resolver: Resolver) -> Q:
    if isinstance(node, Or):
        return compile_ast(node.left, today, resolver) | compile_ast(node.right, today, resolver)
    if isinstance(node, And):
        return compile_ast(node.left, today, resolver) & compile_ast(node.right, today, resolver)
    if isinstance(node, Not):
        return ~compile_ast(node.node, today, resolver)
    return _term(node, today, resolver)


def _term(t: Term, today: date, r: Resolver) -> Q:
    k = t.kind
    if k == "today":
        return Q(due_date=today)
    if k == "tomorrow":
        return Q(due_date=today + timedelta(days=1))
    if k == "overdue":
        return Q(due_date__lt=today)
    if k == "days":
        return Q(due_date__gte=today, due_date__lte=today + timedelta(days=t.value))
    if k == "nodate":
        return Q(due_date__isnull=True)
    if k == "priority":
        return Q(priority=t.value)
    if k == "label":
        ids = r.label_task_ids(t.value)
        return Q(pk__in=ids) if ids is not None else _NONE
    if k in ("project", "project_tree"):
        ids = r.project_ids(t.value, k == "project_tree")
        return Q(project_id__in=ids) if ids else _NONE
    if k == "search":
        q = Q()
        for w in fold(t.value).split():
            q &= Q(search_text__contains=w)
        return q
    raise ValueError(k)
