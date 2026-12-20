"""Merge a received batch into the local database (idempotent, transactional, order independent)."""
from __future__ import annotations

import uuid as uuidlib

from django.db import IntegrityError, transaction

from . import clock, hooks, merge, registry, tracking
from .models import Device, SyncAlias, SyncMeta, SyncPending
from .wire import VERSION

APPLIED, NOOP, DEFER = "applied", "noop", "defer"


class BatchError(ValueError):
    pass


class Reject(Exception):  # noqa: N818
    pass


def _uuid(value) -> uuidlib.UUID:
    try:
        return value if isinstance(value, uuidlib.UUID) else uuidlib.UUID(str(value))
    except ValueError as exc:
        raise Reject("bad uuid") from exc


def _canon(label: str, u: uuidlib.UUID) -> uuidlib.UUID:
    a = SyncAlias.objects.filter(model=label, alias=u).values_list("uuid", flat=True).first()
    return a or u


def _resolve(user, label: str, raw):
    """uuid string -> pk. Returns (pk|None, missing: bool)."""
    u = _canon(label, _uuid(raw))
    tspec = registry.get(label)
    pk = tspec.manager.filter(user=user, uuid=u).values_list("pk", flat=True).first()
    if pk is not None:
        return pk, False
    if SyncMeta.objects.filter(model=label, uuid=u, user=user).exclude(tombstone_at="").exists():
        return None, False   # target was hard-deleted: reference becomes empty
    return None, True


def _find_natural(spec, user, vals: dict):
    if not spec.natural or any(n not in vals for n in spec.natural):
        return None
    flt = {n: registry.from_wire(spec.scalars[n], vals[n]) for n in spec.natural}
    return spec.manager.filter(user=user, **flt).first()


def _stamp(times: dict) -> object:
    top = merge.newest_time(times)
    return clock.parse_ts(top) if top else clock.now()


def _store_pending(user, rec: dict) -> None:
    key = {"model": rec["model"], "uuid": _uuid(rec["uuid"])}
    cur = SyncPending.objects.filter(**key).first()
    if cur is None or rec.get("deleted"):
        SyncPending.objects.update_or_create(**key, defaults={"user": user, "payload": rec})
        return
    old = cur.payload
    v, t, o, _ = merge.merge_fields(old.get("fields", {}), old.get("updated_at", {}), old.get("origins", {}),
                                    rec["fields"], rec["updated_at"], rec.get("origins", {}))
    cur.payload = {**rec, "fields": v, "updated_at": t, "origins": o}
    cur.save()


def _apply_tombstone(user, spec, u, rec, remote) -> str:
    ts, origin = rec.get("deleted_ts") or "", rec.get("origin", "")
    if not ts:
        raise Reject("tombstone without deleted_ts")
    row = spec.manager.filter(uuid=u).first()
    if row is not None and row.user_id != user.id:
        raise Reject("foreign owner")
    meta = SyncMeta.objects.filter(model=spec.label, uuid=u).first()
    if row is not None and meta is None:
        meta = tracking.touch(row)
    if meta is not None and meta.user_id != user.id:
        raise Reject("foreign owner")
    if meta is not None and meta.tombstone_at and (ts, origin) <= (meta.tombstone_at, meta.tombstone_origin):
        return NOOP
    if row is not None:
        if merge.newest_time(meta.field_times) > ts:
            return NOOP     # edited after the deletion: the edit wins and travels back
        spec.manager.filter(pk=row.pk).delete()
    meta = meta or SyncMeta(model=spec.label, uuid=u, user=user)
    meta.tombstone_at, meta.tombstone_origin, meta.source = ts, origin, remote
    meta.sync_version = Device.next_version()
    meta.save()
    return APPLIED


def _apply_record(user, spec, rec: dict, remote: str) -> str:  # noqa: C901
    u = _canon(spec.label, _uuid(rec.get("uuid")))
    if rec.get("deleted"):
        return _apply_tombstone(user, spec, u, rec, remote)
    known = set(spec.scalars) | set(spec.fks) | set(spec.m2ms)
    inc_t = {n: t for n, t in (rec.get("updated_at") or {}).items() if n in known}
    inc_v = {n: v for n, v in (rec.get("fields") or {}).items() if n in inc_t}
    inc_o = {n: (rec.get("origins") or {}).get(n, "") for n in inc_t}
    if not inc_v:
        raise Reject("no fields")
    row = spec.manager.filter(uuid=u).first()
    aliased = False
    if row is None:
        other = _find_natural(spec, user, inc_v)
        if other is not None:                     # same natural key created on two devices -> one record
            SyncAlias.objects.get_or_create(model=spec.label, alias=u, defaults={"uuid": other.uuid})
            row, u = other, other.uuid
            aliased = True  # peer must learn our uuid: keep source empty so the record is re-sent
    if row is not None and row.user_id != user.id:
        raise Reject("foreign owner")
    meta = SyncMeta.objects.filter(model=spec.label, uuid=u).first()
    if meta is not None and meta.user_id != user.id:
        raise Reject("foreign owner")
    if row is not None and meta is None:
        meta = tracking.touch(row)
    if meta is not None and meta.tombstone_at and row is None:
        if merge.newest_time(inc_t) <= meta.tombstone_at:
            return NOOP
    base = (meta.snapshot, meta.field_times, meta.origins) if row is not None else ({}, {}, {})
    vals, times, origins, changed = merge.merge_fields(*base, inc_v, inc_t, inc_o)
    if merge.revive_if_edited(vals, times, origins, spec.soft):
        changed.add(merge.DELETED)
    clocks_moved = row is None or times != base[1] or origins != base[2]
    if not changed and not clocks_moved:
        return NOOP
    pks: dict[str, object] = {}
    for n in changed & set(spec.fks):
        if vals[n] is None:
            pks[n] = None
            continue
        pk, missing = _resolve(user, spec.fks[n], vals[n])
        if missing:
            return DEFER
        if pk is None and not spec.model._meta.get_field(n).null:
            return NOOP
        pks[n] = pk
    sets: dict[str, list] = {}
    for n in changed & set(spec.m2ms):
        ids = []
        for raw in vals[n] or []:
            pk, missing = _resolve(user, spec.m2ms[n], raw)
            if missing:
                return DEFER
            if pk is not None:
                ids.append(pk)
        sets[n] = ids
    obj = row or spec.model(uuid=u, user=user)
    for n in changed & set(spec.scalars):
        setattr(obj, n, registry.from_wire(spec.scalars[n], vals[n]))
    for n, pk in pks.items():
        setattr(obj, f"{n}_id", pk)
    obj.save()
    for n, ids in sets.items():
        getattr(obj, n).set(ids)
    version = Device.next_version()
    stamp = _stamp(times)
    extra = {}
    if "created_at" in changed or row is None:
        created = vals.get("created_at")
        if created:
            extra["created_at"] = registry.from_wire(spec.scalars["created_at"], created)
    spec.manager.filter(pk=obj.pk).update(sync_version=version, updated_at=stamp, **extra)
    obj.sync_version = version
    snap = tracking.serialize_many(spec, [spec.manager.get(pk=obj.pk)])[0]
    hooks.after_apply(spec.label, spec.manager.get(pk=obj.pk))
    same = set(inc_t) == set(times) and all(times[n] == inc_t[n] and origins[n] == inc_o[n] for n in inc_t)
    meta = meta or SyncMeta(model=spec.label, uuid=u, user=user)
    meta.field_times, meta.origins, meta.snapshot = times, origins, snap
    meta.tombstone_at, meta.tombstone_origin = "", ""
    meta.source, meta.sync_version = (remote if same and not aliased else ""), version
    meta.save()
    return APPLIED


def apply_one(user, rec: dict, remote: str) -> str:
    spec = registry.get(rec.get("model"))
    if spec is None:
        raise Reject("unknown model")
    try:
        with transaction.atomic():
            return _apply_record(user, spec, rec, remote)
    except (IntegrityError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise Reject(f"{type(exc).__name__}: {exc}"[:200]) from exc


def apply_batch(user, payload: dict, remote_device: str) -> dict:
    if not isinstance(payload, dict) or payload.get("v") != VERSION:
        raise BatchError("unsupported protocol version")
    incoming = payload.get("records")
    if not isinstance(incoming, list):
        raise BatchError("records must be a list")
    result = {"applied": 0, "noop": 0, "pending": 0, "rejected": []}
    with transaction.atomic(), tracking.applying():
        pending = list(SyncPending.objects.filter(user=user).order_by("pk"))
        queue = [p.payload for p in pending] + [r for r in incoming if isinstance(r, dict)]
        SyncPending.objects.filter(pk__in=[p.pk for p in pending]).delete()
        while queue:
            deferred, progress = [], False
            for rec in queue:
                try:
                    status = apply_one(user, rec, remote_device)
                except Reject as exc:
                    result["rejected"].append({"model": rec.get("model"), "uuid": rec.get("uuid"),
                                               "reason": str(exc)})
                    progress = True
                    continue
                if status == DEFER:
                    deferred.append(rec)
                else:
                    result[status] += 1
                    progress = True
            if not progress:
                break
            queue = deferred
        for rec in queue:
            _store_pending(user, rec)
        result["pending"] = len(queue)
    return result
