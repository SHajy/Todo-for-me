"""Tiny signal-like registry so other apps can react to task changes without tasks importing them.

Receivers never break the write: exceptions are logged and swallowed.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

logger = logging.getLogger(__name__)

SCHEDULE_CHANGED = "schedule_changed"  # kwargs: user, task (due date/time/recurrence moved)
COMPLETED = "completed"                # kwargs: user, task, recurring (bool)

_receivers: dict[str, list[Callable]] = {SCHEDULE_CHANGED: [], COMPLETED: []}
_calendar_provider: Callable | None = None


def subscribe(signal: str, fn: Callable) -> Callable:
    if fn not in _receivers[signal]:
        _receivers[signal].append(fn)
    return fn


def unsubscribe(signal: str, fn: Callable) -> None:
    if fn in _receivers[signal]:
        _receivers[signal].remove(fn)


def fire(signal: str, **kwargs) -> None:
    for fn in list(_receivers[signal]):
        try:
            fn(**kwargs)
        except Exception:  # noqa: BLE001 - a receiver must never break a task write
            logger.exception("task hook %s failed in %r", signal, fn)


def set_calendar_provider(fn: Callable | None) -> None:
    """``fn(user) -> object with is_holiday(date)`` (registered by apps.calendars)."""
    global _calendar_provider
    _calendar_provider = fn


def get_calendar(user):
    return _calendar_provider(user) if _calendar_provider else None
