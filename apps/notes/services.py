from __future__ import annotations

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.activity import services as activity
from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped
from apps.core.text import fold
from apps.labels.selectors import get_label
from apps.projects.selectors import get_project
from apps.tasks.selectors import get_task

from . import selectors
from .models import DECISION_MAX, NOTE_MAX, Decision, Note


def _text(value, limit, name, required=False) -> str:
    value = (value or "").strip()
    if required and not value:
        raise ValidationFailedError(f"{name} is required")
    if len(value) > limit:
        raise ValidationFailedError(f"{name} too long (max {limit})")
    return value


def _links(user, f: dict) -> dict:
    out = {}
    if "task_id" in f:
        out["task"] = get_task(user, f["task_id"]) if f["task_id"] else None
    if "project_id" in f:
        out["project"] = get_project(user, f["project_id"]) if f["project_id"] else None
    return out


# ------------------------------------------------------------ notes
def _note_search(note: Note, labels) -> str:
    return fold(" ".join([note.title, note.body, *[lab.name for lab in labels]]))


_NOTE_FIELDS = {"title", "body", "pinned", "archived", "label_ids", "task_id", "project_id"}


@transaction.atomic
def create_note(user, **f) -> Note:
    if set(f) - _NOTE_FIELDS:
        raise ValidationFailedError("unknown fields")
    note = Note(user=user, title=_text(f.get("title"), 200, "title"),
                body=_text(f.get("body"), NOTE_MAX, "body"),
                pinned=bool(f.get("pinned")), archived=bool(f.get("archived")), **_links(user, f))
    if not note.title and not note.body:
        raise ValidationFailedError("A note needs a title or a body")
    labels = [get_label(user, i) for i in dict.fromkeys(f.get("label_ids") or [])]
    note.search_text = _note_search(note, labels)
    note.save()
    note.labels.set(labels)
    return selectors.get_note(user, note.pk)


@transaction.atomic
def update_note(user, note_id, **f) -> Note:
    if set(f) - _NOTE_FIELDS:
        raise ValidationFailedError("unknown fields")
    note = selectors.get_note(user, note_id)
    if "title" in f:
        note.title = _text(f["title"], 200, "title")
    if "body" in f:
        note.body = _text(f["body"], NOTE_MAX, "body")
    for k in ("pinned", "archived"):
        if k in f:
            setattr(note, k, bool(f[k]))
    for k, v in _links(user, f).items():
        setattr(note, k, v)
    labels = ([get_label(user, i) for i in dict.fromkeys(f["label_ids"] or [])]
              if "label_ids" in f else list(note.labels.all()))
    note.search_text = _note_search(note, labels)
    note.save()
    if "label_ids" in f:
        note.labels.set(labels)
    return selectors.get_note(user, note.pk)


def delete_note(user, note_id) -> None:
    note = selectors.get_note(user, note_id)
    note.delete()
    activity.log_event(user, "notes.note.delete", note, {"title": note.title})


def restore_note(user, note_id) -> Note:
    try:
        note = scoped(Note.all_objects.filter(deleted_at__isnull=False), user).get(pk=note_id)
    except Note.DoesNotExist:
        raise ObjectNotFoundError("Note not found") from None
    note.restore()
    return selectors.get_note(user, note.pk)


# ------------------------------------------------------------ decisions
_DEC_FIELDS = {"what", "why", "alternatives", "decided_on", "decided_by", "status",
               "task_id", "project_id", "note_id"}
_CORRECTION_FIELDS = ("what", "why", "alternatives", "decided_on", "decided_by")


def _dec_search(d: Decision) -> str:
    return fold(" ".join([d.what, d.why, d.alternatives, d.decided_by]))


def _apply_decision(user, d: Decision, f: dict) -> None:
    for k, limit in (("what", DECISION_MAX), ("why", DECISION_MAX), ("alternatives", DECISION_MAX)):
        if k in f:
            setattr(d, k, _text(f[k], limit, k, required=(k == "what")))
    if "decided_by" in f:
        d.decided_by = _text(f["decided_by"], 120, "decided_by")
    if "decided_on" in f:
        if f["decided_on"] is not None and not isinstance(f["decided_on"], date):
            raise ValidationFailedError("decided_on must be a date")
        d.decided_on = f["decided_on"]
    if "status" in f:
        if f["status"] not in {s for s, _ in Decision.STATUS} - {"superseded"}:
            raise ValidationFailedError("invalid status (use supersede_decision)")
        d.status = f["status"]
    for k, v in _links(user, f).items():
        setattr(d, k, v)
    if "note_id" in f:
        d.note = selectors.get_note(user, f["note_id"]) if f["note_id"] else None


def create_decision(user, **f) -> Decision:
    if set(f) - _DEC_FIELDS:
        raise ValidationFailedError("unknown fields")
    d = Decision(user=user, decided_on=timezone.localdate())
    _apply_decision(user, d, {"what": "", **f})
    d.search_text = _dec_search(d)
    d.save()
    return d


@transaction.atomic
def update_decision(user, decision_id, **f) -> Decision:
    if set(f) - _DEC_FIELDS:
        raise ValidationFailedError("unknown fields")
    d = selectors.get_decision(user, decision_id)
    was_accepted = d.status == "accepted"
    before = {k: str(getattr(d, k) or "") for k in _CORRECTION_FIELDS}
    _apply_decision(user, d, f)
    d.search_text = _dec_search(d)
    d.save()
    after = {k: str(getattr(d, k) or "") for k in _CORRECTION_FIELDS}
    changed = {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]}
    if was_accepted and changed:  # correcting an accepted decision must leave a trace
        activity.log_event(user, "notes.decision.correct", d, {"changes": changed})
    return d


@transaction.atomic
def supersede_decision(user, decision_id, by_id) -> Decision:
    old = selectors.get_decision(user, decision_id)
    new = selectors.get_decision(user, by_id)
    if old.pk == new.pk:
        raise ValidationFailedError("A decision cannot supersede itself")
    old.status, old.superseded_by = "superseded", new
    old.save()
    activity.log_event(user, "notes.decision.supersede", old, {"by": new.pk})
    return old


def delete_decision(user, decision_id) -> None:
    selectors.get_decision(user, decision_id).delete()


# ------------------------------------------------------------ export
def _cell(value) -> str:
    """Neutralise spreadsheet formula injection."""
    s = "" if value is None else str(value)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def export_decisions_csv(user, fileobj) -> None:
    import csv
    w = csv.writer(fileobj, delimiter=";", lineterminator="\n")
    w.writerow(["id", "decided_on", "status", "what", "why", "alternatives", "decided_by"])
    for d in selectors.list_decisions(user).order_by("decided_on", "id"):
        w.writerow([d.pk, d.decided_on or "", d.status, _cell(d.what), _cell(d.why),
                    _cell(d.alternatives), _cell(d.decided_by)])


@activity.register_undo("notes.note.delete")
def _undo_delete_note(user, event) -> None:
    restore_note(user, event.target_id)
