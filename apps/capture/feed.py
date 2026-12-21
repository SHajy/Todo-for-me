"""Builds the ICS document for a feed."""
import zlib
from datetime import datetime
from zoneinfo import ZoneInfo

from apps.accounts import selectors as account_selectors

from . import selectors
from .ics import Calendar


def build(feed) -> str:
    user = feed.user
    tz = account_selectors.zone_or_none(account_selectors.get_profile(user).timezone) or ZoneInfo("UTC")
    cal = Calendar(feed.name)
    for t in selectors.feed_tasks(user):
        uid = f"task-{t.pk}@todo.local"
        desc = (t.description or "")[:500]
        prio = {1: 1, 2: 3, 3: 5}.get(t.priority, 0)
        if t.due_time:
            start = datetime.combine(t.due_date, t.due_time, tzinfo=tz)
            cal.timed(uid, start, t.title, desc, stamp=t.updated_at, priority=prio)
        else:
            cal.all_day(uid, t.due_date, t.title, desc, stamp=t.updated_at, priority=prio)
    if feed.include_holidays:
        for day, name in selectors.feed_holidays(user):
            cal.all_day(f"holiday-{day.isoformat()}-{zlib.crc32(name.encode()):08x}@todo.local", day, name)
    return cal.render()
