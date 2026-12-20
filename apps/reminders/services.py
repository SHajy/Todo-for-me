from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

from apps.core.errors import ValidationFailedError
from apps.core.scoping import scoped
from apps.tasks.selectors import get_task

from . import selectors
from .models import Reminder
from .tz import user_tz

CHANNELS = {"in_app": "use_in_app", "email": "use_email", "push": "use_push"}
MAX_PER_TASK = 10


def compute_remind_at(user, task, minutes_before: int):
    """Relative reminders use the user's local time; no due date -> None (nothing to fire)."""
    if not task.due_date:
        return None
    hour = getattr(settings, "REMINDER_DEFAULT_HOUR", 9)
    local = datetime.combine(task.due_date, task.due_time or time(hour, 0), tzinfo=user_tz(user))
    return (local - timedelta(minutes=minutes_before)).astimezone(UTC)


def _flags(channels) -> dict:
    channels = set(channels or ["in_app"])
    if channels - CHANNELS.keys() or not channels:
        raise ValidationFailedError("invalid channels")
    return {flag: ch in channels for ch, flag in CHANNELS.items()}


def create_reminder(user, task_id, *, kind="relative", minutes_before=0, remind_at=None,
                    channels=("in_app",)) -> Reminder:
    task = get_task(user, task_id)
    if kind not in ("relative", "absolute"):
        raise ValidationFailedError("invalid kind")
    if selectors.for_task(user, task.pk).count() >= MAX_PER_TASK:
        raise ValidationFailedError("too many reminders")
    if kind == "relative":
        if not isinstance(minutes_before, int) or not 0 <= minutes_before <= 60 * 24 * 365:
            raise ValidationFailedError("minutes_before out of range")
        at = compute_remind_at(user, task, minutes_before)
    else:
        if not isinstance(remind_at, datetime) or timezone.is_naive(remind_at):
            raise ValidationFailedError("remind_at must be an aware datetime")
        at, minutes_before = remind_at.astimezone(UTC), 0
    return Reminder.objects.create(user=user, task=task, kind=kind, minutes_before=minutes_before,
                                   remind_at=at, **_flags(channels))


def delete_reminder(user, reminder_id) -> None:
    selectors.get_reminder(user, reminder_id).delete()


def mark_seen(user, reminder_id) -> None:
    rem = selectors.get_reminder(user, reminder_id)
    Reminder.objects.filter(pk=rem.pk, seen_at__isnull=True).update(seen_at=timezone.now())


def snooze(user, reminder_id, minutes: int) -> Reminder:
    if not isinstance(minutes, int) or not 1 <= minutes <= 60 * 24 * 7:
        raise ValidationFailedError("minutes out of range")
    rem = selectors.get_reminder(user, reminder_id)
    Reminder.objects.filter(pk=rem.pk).update(
        remind_at=timezone.now() + timedelta(minutes=minutes), seen_at=None,
        email_sent_at=None, push_sent_at=None)
    return selectors.get_reminder(user, reminder_id)


def claim(reminder_id, channel: str) -> bool:
    """Conditional update: True for exactly one caller per reminder and channel (email/push)."""
    return bool(Reminder.objects.filter(
        pk=reminder_id, **{f"{channel}_sent_at__isnull": True}).update(
        **{f"{channel}_sent_at": timezone.now()}))


def release(reminder_id, channel: str) -> None:
    Reminder.objects.filter(pk=reminder_id).update(**{f"{channel}_sent_at": None})


# ------------------------------------------------------------ task hooks
def on_schedule_changed(user, task, **_kw) -> None:
    """Recompute relative reminders after a due date/time change; moved ones fire again."""
    for rem in scoped(Reminder.objects.filter(task=task, kind="relative"), user):
        at = compute_remind_at(user, task, rem.minutes_before)
        if at != rem.remind_at:
            Reminder.objects.filter(pk=rem.pk).update(
                remind_at=at, seen_at=None, email_sent_at=None, push_sent_at=None)


def on_completed(user, task, recurring=False, **_kw) -> None:
    if not recurring:  # finished task: nothing left to pop up
        scoped(Reminder.objects.filter(task=task, seen_at__isnull=True), user).update(
            seen_at=timezone.now())
