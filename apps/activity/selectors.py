from apps.core.scoping import scoped

from .models import ActivityEvent
from .services import is_undoable


def recent(user, limit=100):
    return list(scoped(ActivityEvent.objects.all(), user)[:limit])


def latest(user, verb: str, target_id=None):
    qs = scoped(ActivityEvent.objects.filter(verb=verb), user)
    if target_id is not None:
        qs = qs.filter(target_id=target_id)
    return qs.first()


def can_undo(event) -> bool:
    return is_undoable(event)
