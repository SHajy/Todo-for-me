from __future__ import annotations

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped
from apps.core.text import fold

from .models import Decision, Note


def list_notes(user, *, archived=False, label_id=None, q=""):
    qs = scoped(Note.objects.filter(archived=archived), user).prefetch_related("labels")
    if label_id:
        qs = qs.filter(labels__pk=label_id)
    if q:
        qs = qs.filter(search_text__contains=fold(q))
    return qs


def get_note(user, note_id) -> Note:
    try:
        return scoped(Note.objects.prefetch_related("labels"), user).get(pk=note_id)
    except (Note.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Note not found") from None


def recent_notes(user, limit=5):
    return list(scoped(Note.objects.filter(archived=False), user)[:limit])


def list_decisions(user, *, status=None, q=""):
    qs = scoped(Decision.objects.all(), user)
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(search_text__contains=fold(q))
    return qs.select_related("superseded_by")


def get_decision(user, decision_id) -> Decision:
    try:
        return scoped(Decision.objects.select_related("superseded_by"), user).get(pk=decision_id)
    except (Decision.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Decision not found") from None


def search(user, q: str, limit=10) -> dict:
    q = fold(q.strip())
    if not q:
        return {"notes": [], "decisions": []}
    return {
        "notes": list(scoped(Note.objects.filter(search_text__contains=q), user)[:limit]),
        "decisions": list(scoped(Decision.objects.filter(search_text__contains=q), user)[:limit]),
    }


def search_items(user, q: str, limit=5) -> list[dict]:
    """Command-palette / search JSON items for notes and decisions."""
    res = search(user, q, limit)
    items = [{"id": f"n{n.pk}", "label": n.title or n.body[:60], "url": f"/notes/{n.pk}/", "kind": "note"}
             for n in res["notes"]]
    items += [{"id": f"d{d.pk}", "label": d.what[:80], "url": f"/notes/decisions/{d.pk}/", "kind": "decision"}
              for d in res["decisions"]]
    return items


