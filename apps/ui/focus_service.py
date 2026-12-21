"""Save Pomodoro time on a task.

The contract has no dedicated service for this. Prefer `tasks.services.add_focus_time` when the
backend provides it; until then fall back to an atomic, ownership-checked counter update here.
"""
from django.db.models import F

from apps.core.scoping import scoped
from apps.tasks import selectors, services
from apps.tasks.models import Task


def add_focus_time(user, task_id, seconds: int) -> None:
    fn = getattr(services, "add_focus_time", None)
    if fn:
        fn(user, task_id, seconds)
        return
    selectors.get_task(user, task_id)  # ObjectNotFoundError for foreign/missing tasks
    scoped(Task.objects.filter(pk=task_id), user).update(focus_seconds=F("focus_seconds") + seconds)
