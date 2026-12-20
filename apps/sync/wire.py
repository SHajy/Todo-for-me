"""Wire format v1: export of changed records (the GET /sync/v1/changes body)."""
from __future__ import annotations

from . import tracking
from .models import Device, SyncMeta

VERSION = 1
DEFAULT_LIMIT = 500
MAX_LIMIT = 2000


def record_of(meta: SyncMeta) -> dict:
    if meta.tombstone_at:
        return {"model": meta.model, "uuid": str(meta.uuid), "deleted": True, "version": meta.sync_version,
                "deleted_ts": meta.tombstone_at, "origin": meta.tombstone_origin}
    newest = max(meta.field_times, key=lambda n: (meta.field_times[n], meta.origins.get(n, "")),
                 default=None)
    return {"model": meta.model, "uuid": str(meta.uuid), "deleted": False, "version": meta.sync_version,
            "origin": meta.origins.get(newest, "") if newest else "",
            "fields": meta.snapshot, "updated_at": meta.field_times, "origins": meta.origins}


def export_changes(user, since: int = 0, limit: int = DEFAULT_LIMIT, *, exclude_source: str = "",
                   reconcile: bool = True) -> dict:
    limit = max(1, min(int(limit), MAX_LIMIT))
    if reconcile:
        tracking.reconcile(user)
    qs = SyncMeta.objects.filter(user=user, sync_version__gt=since).order_by("sync_version")
    if exclude_source:
        qs = qs.exclude(source=exclude_source)
    rows = list(qs[:limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    cursor = rows[-1].sync_version if rows else since
    if not more and exclude_source:   # skipped echo rows still advance the cursor
        cursor = max(cursor, SyncMeta.objects.filter(user=user).order_by("-sync_version")
                     .values_list("sync_version", flat=True).first() or 0)
    return {"v": VERSION, "device_id": str(Device.get().device_id), "cursor": cursor, "has_more": more,
            "records": [record_of(m) for m in rows]}
