"""Derived (non-synced) columns that must be rebuilt after a remote record is applied."""
from __future__ import annotations


def after_apply(label: str, obj) -> None:
    if label == "tasks.task":
        from apps.tasks.services import refresh_search_text
        refresh_search_text([obj.pk])
    elif label == "notes.note":
        from apps.notes.services import _note_search
        text = _note_search(obj, list(obj.labels.all()))
        type(obj)._base_manager.filter(pk=obj.pk).update(search_text=text)
    elif label == "notes.decision":
        from apps.notes.services import _dec_search
        type(obj)._base_manager.filter(pk=obj.pk).update(search_text=_dec_search(obj))
