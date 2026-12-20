"""Notes pages (thin: parse request -> service/selector -> template)."""
from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.errors import CoreError, ObjectNotFoundError
from apps.labels import selectors as label_sel
from apps.ui.shell import page

from . import selectors, services
from .forms import int_list, to_int
from .markdown import render


def _or_404(fn, *a):
    try:
        return fn(*a)
    except ObjectNotFoundError:
        raise Http404 from None


def _fields(request) -> dict:
    P = request.POST
    f = {"title": P.get("title", ""), "body": P.get("body", ""), "pinned": "pinned" in P,
         "label_ids": int_list(P.getlist("labels")), "task_id": to_int(P.get("task_id")),
         "project_id": to_int(P.get("project_id"))}
    return f


@login_required
def note_list(request):
    archived = request.GET.get("arsiv") == "1"
    q = request.GET.get("q", "").strip()
    label_id = to_int(request.GET.get("etiket"))
    notes = list(selectors.list_notes(request.user, archived=archived, label_id=label_id, q=q))
    return page(request, "notes/list.html", "notes", title=_("Notlar"), notes=notes, archived=archived,
                nq=q, labels=list(label_sel.list_labels(request.user)), label_id=label_id)


@login_required
def note_detail(request, note_id):
    note = _or_404(selectors.get_note, request.user, note_id)
    return page(request, "notes/detail.html", "notes", title=note.title or _("Not"), note=note,
                html=render(note.body))


def _form_page(request, note, error=""):
    return page(request, "notes/edit.html", "notes", title=_("Not düzenle") if note else _("Yeni not"),
                note=note, error=error, labels=list(label_sel.list_labels(request.user)),
                note_label_ids={lab.id for lab in note.labels.all()} if note else set())


@login_required
def note_edit(request, note_id=None):
    note = _or_404(selectors.get_note, request.user, note_id) if note_id else None
    if request.method != "POST":
        return _form_page(request, note)
    try:
        if note:
            note = services.update_note(request.user, note.pk, **_fields(request))
        else:
            note = services.create_note(request.user, **_fields(request))
    except ObjectNotFoundError:
        raise Http404 from None
    except CoreError as exc:
        return _form_page(request, note, str(exc))
    return redirect("notes:detail", note.pk)


@login_required
@require_POST
def note_action(request, note_id, action):
    note = _or_404(selectors.get_note, request.user, note_id)
    if action == "pin":
        services.update_note(request.user, note.pk, pinned=not note.pinned)
    elif action == "archive":
        services.update_note(request.user, note.pk, archived=not note.archived)
    elif action == "delete":
        services.delete_note(request.user, note.pk)
        return HttpResponseRedirect(reverse("notes:list"))
    else:
        raise Http404
    return redirect("notes:detail", note.pk)
