"""Local change tracking: bumps ``sync_version`` and keeps per-field clocks in SyncMeta.

Signals cover normal saves/deletes; ``reconcile`` is the safety net for ``QuerySet.update()`` and
``bulk_create`` (which skip signals) and runs before every export.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager

from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

from . import clock, registry
from .models import Device, SyncMeta

_applying = contextvars.ContextVar("sync_applying", default=False)


@contextmanager
def applying():
    """Inside: signals do nothing (remote changes are booked by the apply engine itself)."""
    token = _applying.set(True)
    try:
        yield
    finally:
        _applying.reset(token)


# ---- serialisation to wire values ---------------------------------------------------------
def m2m_map(spec: registry.Spec, name: str, pks=None) -> dict[int, list[str]]:
    f = spec.model._meta.get_field(name)
    through = f.remote_field.through
    src, dst = f.m2m_field_name(), f.m2m_reverse_field_name()
    qs = through._base_manager.all()
    if pks is not None:
        qs = qs.filter(**{f"{src}__in": pks})
    out: dict[int, list[str]] = {}
    for pk, u in qs.values_list(f"{src}_id", f"{dst}__uuid"):
        out.setdefault(pk, []).append(str(u))
    return {k: sorted(v) for k, v in out.items()}


def serialize_many(spec: registry.Spec, objs: list) -> list[dict]:
    """Wire ``fields`` dict per object (FKs/M2M as uuids)."""
    fk_uuid: dict[str, dict[int, str]] = {}
    for name, target in spec.fks.items():
        ids = {getattr(o, f"{name}_id") for o in objs} - {None}
        tspec = registry.get(target)
        fk_uuid[name] = {pk: str(u) for pk, u in tspec.manager.filter(pk__in=ids).values_list("pk", "uuid")}
    pks = [o.pk for o in objs]
    m2m = {name: m2m_map(spec, name, pks) for name in spec.m2ms}
    out = []
    for o in objs:
        d = {n: registry.to_wire(f, getattr(o, n)) for n, f in spec.scalars.items()}
        for n in spec.fks:
            fid = getattr(o, f"{n}_id")
            d[n] = fk_uuid[n].get(fid) if fid is not None else None
        for n in spec.m2ms:
            d[n] = m2m[n].get(o.pk, [])
        out.append(d)
    return out


def _times_for(values: dict, old: dict, times: dict, origins: dict, device: str, now: str) -> bool:
    diff = [n for n, v in values.items() if n not in times or old.get(n) != v]
    if not diff:
        return False
    deleted = values.get("deleted_at")
    # a soft-delete stamps everything written with it at the deletion time, so it never looks "edited later"
    stamp = min(deleted, now) if deleted and ("deleted_at" in diff or not times) else now
    for n in diff:
        times[n], origins[n] = (min(values[n], now) if n == "deleted_at" and values[n] else stamp), device
    return True


def touch(obj, *, bump: bool = True, values: dict | None = None) -> SyncMeta | None:
    """Record the current state of ``obj`` as a local change (no-op when nothing differs)."""
    spec = registry.spec_for(obj)
    if spec is None:
        return None
    vals = values if values is not None else serialize_many(spec, [obj])[0]
    dev = str(Device.get().device_id)
    meta, created = SyncMeta.objects.get_or_create(
        model=spec.label, uuid=obj.uuid, defaults={"user_id": obj.user_id})
    times, origins = dict(meta.field_times), dict(meta.origins)
    changed = _times_for(vals, meta.snapshot, times, origins, dev, clock.now_ts())
    if meta.tombstone_at:
        changed, meta.tombstone_at, meta.tombstone_origin = True, "", ""
    if not (changed or created):
        return meta
    meta.field_times, meta.origins, meta.snapshot, meta.source = times, origins, vals, ""
    meta.sync_version = obj.sync_version if (obj.sync_version and not bump) else Device.next_version()
    meta.save()
    if obj.sync_version != meta.sync_version:
        spec.manager.filter(pk=obj.pk).update(sync_version=meta.sync_version)
        obj.sync_version = meta.sync_version
    return meta


def tombstone(spec: registry.Spec, user_id: int, uuid) -> None:
    dev = str(Device.get().device_id)
    meta, _ = SyncMeta.objects.get_or_create(model=spec.label, uuid=uuid, defaults={"user_id": user_id})
    if meta.tombstone_at:
        return
    meta.tombstone_at, meta.tombstone_origin, meta.source = clock.now_ts(), dev, ""
    meta.sync_version = Device.next_version()
    meta.save()


# ---- signals -----------------------------------------------------------------------------
def _on_pre_save(sender, instance, raw=False, **kw):
    if raw or _applying.get() or registry.spec_for(instance) is None:
        return
    instance.sync_version = Device.next_version()


def _on_post_save(sender, instance, raw=False, **kw):
    if raw or _applying.get() or registry.spec_for(instance) is None:
        return
    touch(instance, bump=False)


def _on_m2m(sender, instance, action, reverse=False, **kw):
    if action not in ("post_add", "post_remove", "post_clear") or _applying.get() or reverse:
        return
    if registry.spec_for(instance) is not None and instance.pk:
        touch(instance)


def _on_delete(sender, instance, **kw):
    spec = registry.spec_for(instance)
    if spec is None or _applying.get():
        return
    tombstone(spec, instance.user_id, instance.uuid)


def connect() -> None:
    pre_save.connect(_on_pre_save, dispatch_uid="sync-pre-save")
    post_save.connect(_on_post_save, dispatch_uid="sync-post-save")
    m2m_changed.connect(_on_m2m, dispatch_uid="sync-m2m")
    post_delete.connect(_on_delete, dispatch_uid="sync-post-delete")


# ---- reconcile ---------------------------------------------------------------------------
def reconcile(user=None) -> int:
    """Book changes that bypassed signals. Returns how many records were (re)versioned."""
    n = 0
    with transaction.atomic():
        for spec in registry.specs().values():
            qs = spec.manager.all()
            if user is not None:
                qs = qs.filter(user=user)
            metas = {m.uuid: m for m in SyncMeta.objects.filter(
                model=spec.label, **({"user": user} if user is not None else {}))}
            objs = list(qs)
            seen = set()
            for i in range(0, len(objs), 500):
                chunk = objs[i:i + 500]
                for obj, vals in zip(chunk, serialize_many(spec, chunk), strict=True):
                    seen.add(obj.uuid)
                    m = metas.get(obj.uuid)
                    if m is None or m.snapshot != vals or m.tombstone_at:
                        before = m.sync_version if m else None
                        meta = touch(obj, values=vals)
                        n += 1 if (meta and meta.sync_version != before) else 0
            for u, m in metas.items():
                if u not in seen and not m.tombstone_at:
                    tombstone(spec, m.user_id, u)
                    n += 1
    return n
