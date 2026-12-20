from datetime import timedelta

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped

from .models import Reminder

IN_APP_WINDOW = timedelta(days=1)  # older reminders are stale, not popped up


def _live(qs):
    return qs.filter(task__deleted_at__isnull=True).exclude(task__status="done")


def for_task(user, task_id):
    return scoped(Reminder.objects.filter(task_id=task_id), user)


def get_reminder(user, reminder_id) -> Reminder:
    try:
        return scoped(Reminder.objects.select_related("task"), user).get(pk=reminder_id)
    except (Reminder.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Reminder not found") from None


def due_in_app(user, now):
    qs = scoped(Reminder.objects.filter(use_in_app=True, seen_at__isnull=True, remind_at__lte=now,
                                        remind_at__gte=now - IN_APP_WINDOW), user)
    return list(_live(qs).select_related("task").order_by("remind_at"))


def due_for_channel(channel: str, now):
    """Unsent reminders of every user for ``email`` / ``push`` (used by the jobs)."""
    flag = {"email": "use_email", "push": "use_push"}[channel]
    qs = Reminder.objects.filter(**{flag: True, f"{channel}_sent_at__isnull": True},
                                 remind_at__lte=now, remind_at__gte=now - IN_APP_WINDOW * 2)
    return list(_live(qs).select_related("task", "user").order_by("remind_at"))
