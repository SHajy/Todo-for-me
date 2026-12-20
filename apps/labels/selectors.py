from django.db.models import Count, Q

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.core.text import fold

from .models import Label


def list_labels(user):
    """Labels with ``open_count`` (not-done, not-deleted tasks)."""
    return scoped(Label.objects.all(), user).annotate(
        open_count=Count("tasks", filter=~Q(tasks__status="done") & Q(tasks__deleted_at__isnull=True)
                         & Q(tasks__isnull=False)))


def get_label(user, label_id) -> Label:
    try:
        return scoped(Label.objects.all(), user).get(pk=label_id)
    except (Label.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Label not found") from None


def find_by_name(user, name: str) -> Label | None:
    """Case/Turkish-char insensitive lookup."""
    f = fold(name)
    for lab in scoped(Label.objects.all(), user):
        if fold(lab.name) == f:
            return lab
    return None
