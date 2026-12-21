"""Write side of the activity log: append events, mark them undone, run undo handlers."""
from __future__ import annotations

import contextlib
import contextvars
import json
import re
from collections.abc import Callable

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import ConflictError, ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped

from .models import ActivityEvent, compute_hash

_SECRET = re.compile(r"pass|token|secret|key|auth|cookie|session|otp|credential", re.I)
_UNDO: dict[str, Callable] = {}
_suppressed: contextvars.ContextVar[bool] = contextvars.ContextVar("activity_suppressed", default=False)


def _clean(value, depth=0):
    """JSON-normalise ``value`` and redact anything that looks like a secret."""
    if isinstance(value, dict):
        return {str(k): ("[redacted]" if _SECRET.search(str(k)) else _clean(v, depth + 1))
                for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_clean(v, depth + 1) for v in value]
    return json.loads(json.dumps(value, default=str))


@contextlib.contextmanager
def suppress():
    """Nested service calls (bulk, undo) must not log their own events."""
    token = _suppressed.set(True)
    try:
        yield
    finally:
        _suppressed.reset(token)


def _target(target) -> tuple[str, int | None]:
    if target is None:
        return "", None
    if isinstance(target, tuple):
        return str(target[0]), target[1]
    meta = target._meta
    return f"{meta.app_label}.{meta.model_name}", target.pk


def log_event(user, verb: str, target=None, data: dict | None = None) -> ActivityEvent | None:
    """Append an event to the user's hash chain. Returns None while suppressed."""
    if _suppressed.get():
        return None
    ttype, tid = _target(target)
    payload = _clean(data or {})
    for _attempt in range(3):
        try:
            with transaction.atomic():
                last = ActivityEvent.objects.filter(user=user).order_by("-id").first()
                prev = last.hash if last else ""
                at = timezone.now()
                digest = compute_hash(prev, user_id=user.pk, verb=verb, target_type=ttype,
                                      target_id=tid, data=payload, occurred_at=at)
                return ActivityEvent.objects.create(
                    user=user, verb=verb, target_type=ttype, target_id=tid, data=payload,
                    occurred_at=at, prev_hash=prev, hash=digest)
        except IntegrityError:  # concurrent writer took the same chain slot: retry
            continue
    raise ConflictError("Could not append activity event")


def register_undo(verb: str):
    """Register ``fn(user, event) -> None`` that reverses an event of ``verb``."""
    def deco(fn):
        _UNDO[verb] = fn
        return fn
    return deco


def is_undoable(event: ActivityEvent) -> bool:
    return event.verb in _UNDO and event.undone_at is None


def undo(user, event_id) -> ActivityEvent:
    try:
        event = scoped(ActivityEvent.objects.all(), user).get(pk=event_id)
    except (ActivityEvent.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Event not found") from None
    handler = _UNDO.get(event.verb)
    if handler is None:
        raise ValidationFailedError(_("Bu işlem geri alınamaz"))
    with transaction.atomic():
        # conditional update = exactly one winner for double clicks
        if not ActivityEvent.objects.filter(pk=event.pk, undone_at__isnull=True).update(
                undone_at=timezone.now()):
            raise ConflictError(_("Bu işlem zaten geri alındı"))
        with suppress():
            handler(user, event)
    log_event(user, "activity.event.undo", event, {"verb": event.verb})
    event.refresh_from_db()
    return event


def verify_chain(user) -> list[int]:
    """Return ids of events whose hash or link is broken (empty list = intact)."""
    bad, prev = [], ""
    for ev in ActivityEvent.objects.filter(user=user).order_by("id").iterator():
        if ev.prev_hash != prev or ev.expected_hash() != ev.hash:
            bad.append(ev.pk)
        prev = ev.hash
    return bad
