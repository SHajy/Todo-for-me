"""User time zone helper (apps.accounts may provide ``user.profile.timezone`` later)."""
from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings


def user_tz(user=None) -> ZoneInfo:
    name = getattr(getattr(user, "profile", None), "timezone", None) or settings.TIME_ZONE
    try:
        return ZoneInfo(str(name))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")
