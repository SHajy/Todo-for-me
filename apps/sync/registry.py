"""Which models sync and which of their fields go on the wire (derived from the models themselves).

Any concrete ``SyncedModel`` subclass with a ``user`` FK is picked up automatically (so other apps, e.g.
meetings, need no registration). Optional class attribute ``SYNC_EXCLUDE = ("field", ...)`` drops fields.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from django.apps import apps
from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel

SKIP = {"id", "uuid", "sync_version", "user", "updated_at"}
_cache: dict[str, Spec] = {}


@dataclass
class Spec:
    label: str
    model: type
    scalars: dict = field(default_factory=dict)   # name -> Field
    fks: dict = field(default_factory=dict)       # name -> target label
    m2ms: dict = field(default_factory=dict)      # name -> target label
    soft: bool = False
    natural: tuple = ()                            # unique-with-user field names (excluding user)

    @property
    def manager(self):
        return self.model._base_manager


def label_of(model) -> str:
    return model._meta.label_lower


def _is_synced(model) -> bool:
    return (issubclass(model, SyncedModel) and not model._meta.abstract
            and any(f.name == "user" for f in model._meta.get_fields()))


def _build() -> None:
    models_ = [m for m in apps.get_models() if _is_synced(m)]
    for m in models_:
        _cache[label_of(m)] = Spec(label_of(m), m, soft=issubclass(m, SoftDeleteModel))
    for spec in _cache.values():
        excl = set(getattr(spec.model, "SYNC_EXCLUDE", ()))
        for f in spec.model._meta.concrete_fields:
            if f.name in SKIP or f.name in excl or f.primary_key:
                continue
            if f.is_relation:
                if (f.many_to_one or f.one_to_one) and label_of(f.related_model) in _cache:
                    spec.fks[f.name] = label_of(f.related_model)
            elif f.editable or f.name == "created_at":
                spec.scalars[f.name] = f
        for f in spec.model._meta.many_to_many:
            if f.name not in excl and label_of(f.related_model) in _cache:
                spec.m2ms[f.name] = label_of(f.related_model)
        for c in spec.model._meta.constraints:
            names = getattr(c, "fields", ())
            if names and "user" in names and not getattr(c, "condition", None):
                rest = tuple(n for n in names if n != "user")
                if rest and all(n in spec.scalars for n in rest):
                    spec.natural = rest
                    break


def specs() -> dict[str, Spec]:
    if not _cache:
        _build()
    return _cache


def get(label: str) -> Spec | None:
    return specs().get(label)


def spec_for(instance_or_model) -> Spec | None:
    model = instance_or_model if isinstance(instance_or_model, type) else type(instance_or_model)
    return specs().get(label_of(model))


def reset() -> None:
    _cache.clear()


# ---- value <-> JSON ----------------------------------------------------------------------
def to_wire(f: models.Field, value):
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        from .clock import to_ts
        return to_ts(value)
    if isinstance(value, dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, dict | list | bool | int | float | str):
        return value
    return str(value)  # UUID, Decimal


def from_wire(f: models.Field, value):
    if value is None:
        return None
    value = f.to_python(value)
    if isinstance(value, dt.datetime) and value.tzinfo is None:
        value = value.replace(tzinfo=dt.UTC)
    return value
