import secrets

from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError

from . import selectors
from .models import CalendarFeed


def create_feed(user, *, name: str, include_holidays: bool = False) -> tuple[CalendarFeed, str]:
    """Returns (feed, raw_token). The raw token is shown once and never stored."""
    name = (name or "").strip()
    if not name or len(name) > 80:
        raise ValidationFailedError(_("Ad 1-80 karakter olmalı"))
    if selectors.list_feeds(user).filter(revoked_at__isnull=True).count() >= 10:
        raise ValidationFailedError(_("En fazla 10 etkin takvim bağlantısı"))
    token = secrets.token_urlsafe(32)
    feed = CalendarFeed.objects.create(user=user, name=name, include_holidays=include_holidays,
                                       token_hash=selectors.hash_token(token), token_hint=token[:6])
    return feed, token


def revoke_feed(user, feed_id) -> CalendarFeed:
    feed = selectors.get_feed(user, feed_id)
    if feed.revoked_at is None:
        feed.revoked_at = timezone.now()
        feed.save(update_fields=["revoked_at", "updated_at"])
    return feed


def delete_feed(user, feed_id) -> None:
    selectors.get_feed(user, feed_id).delete()


def touch_feed(feed: CalendarFeed) -> None:
    now = timezone.now()
    if feed.last_used_at is None or (now - feed.last_used_at).total_seconds() > 60:
        CalendarFeed.objects.filter(pk=feed.pk).update(last_used_at=now)
