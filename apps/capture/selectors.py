import hashlib

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped

from .models import CalendarFeed, MailPollState, ProcessedMail


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def list_feeds(user):
    return scoped(CalendarFeed.objects.all(), user)


def get_feed(user, feed_id) -> CalendarFeed:
    try:
        return scoped(CalendarFeed.objects.all(), user).get(pk=feed_id)
    except (CalendarFeed.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Feed not found") from None


def feed_by_token(token: str) -> CalendarFeed | None:
    if not token or len(token) > 100:
        return None
    return CalendarFeed.objects.filter(token_hash=hash_token(token), revoked_at__isnull=True).first()


def feed_tasks(user):
    """Open tasks with a due date, newest due first is irrelevant for ICS: chronological."""
    from apps.tasks.models import Task
    return scoped(Task.objects.exclude(status="done").filter(due_date__isnull=False), user).order_by("due_date", "id")  # noqa: E501


def feed_holidays(user):
    """[(date, name)] — only when apps.calendars exists (built by another team)."""
    try:
        from apps.calendars import selectors as cal
        return sorted((d, n) for d, n in cal.holiday_keys(user))
    except Exception:
        return []


def mail_state() -> MailPollState:
    return MailPollState.get()


def mail_processed_count() -> int:
    return ProcessedMail.objects.count()
