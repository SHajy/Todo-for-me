from __future__ import annotations

import hashlib
import json
from datetime import UTC

from django.db import models

from apps.core.models import UserOwnedModel

from .errors import ImmutableRecordError

__all__ = ["ActivityEvent", "ImmutableRecordError", "compute_hash"]

_MUTABLE = {"undone_at", "updated_at"}


def compute_hash(prev_hash: str, *, user_id, verb, target_type, target_id, data, occurred_at) -> str:
    """SHA-256(prev_hash + canonical content). ``undone_at``/``updated_at`` are NOT part of it."""
    content = json.dumps(
        {"u": user_id, "v": verb, "tt": target_type, "ti": target_id, "d": data,
         "at": occurred_at.astimezone(UTC).isoformat()},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((prev_hash + content).encode("utf-8")).hexdigest()


class ActivityQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if set(kwargs) - _MUTABLE:
            raise ImmutableRecordError("Activity events are immutable")
        return super().update(**kwargs)

    def delete(self):
        raise ImmutableRecordError("Activity events cannot be deleted")

    def bulk_update(self, *a, **kw):
        raise ImmutableRecordError("Activity events are immutable")


class ActivityEvent(UserOwnedModel):
    verb = models.CharField(max_length=100, db_index=True)           # 'app.model.action'
    target_type = models.CharField(max_length=100, blank=True)       # 'app_label.model'
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    data = models.JSONField(default=dict, blank=True)                # never secrets
    occurred_at = models.DateTimeField()
    undone_at = models.DateTimeField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64, unique=True)

    objects = ActivityQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["user", "prev_hash"], name="uniq_activity_chain")]
        indexes = [models.Index(fields=["user", "target_type", "target_id"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableRecordError("Activity events are immutable")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableRecordError("Activity events cannot be deleted")

    def expected_hash(self) -> str:
        return compute_hash(self.prev_hash, user_id=self.user_id, verb=self.verb,
                            target_type=self.target_type, target_id=self.target_id,
                            data=self.data, occurred_at=self.occurred_at)
