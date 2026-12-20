"""Turn action lines of the notes into tasks (deduped, linked back to the meeting)."""
import uuid

from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError
from apps.tasks import selectors as task_selectors
from apps.tasks import services as task_services

from . import actions, selectors
from .models import MeetingActionItem


def panel(user, meeting) -> list[dict]:
    """Action lines of the notes with their linked task (if any)."""
    linked = selectors.action_items(user, meeting.pk)
    return [{**a, "item": linked.get(a["key"])} for a in actions.extract(meeting.notes)]


def _make_task(user, meeting, line):
    ns = uuid.uuid5(meeting.uuid, line["key"])
    task, _created = task_services.quick_add(user, line["text"], client_id=ns)
    fields = {"description": _("Toplantı: %(t)s") % {"t": meeting.title}}
    if task.project_id is None and meeting.project_id:
        fields["project_id"] = meeting.project_id
    if task.description:
        fields.pop("description")
    return task_services.update_task(user, task.pk, **fields) if fields else task


def create_tasks_from_notes(user, meeting_id, keys=None) -> list:
    """Create tasks for new action lines (all, or only ``keys``). Existing links are skipped."""
    meeting = selectors.get_meeting(user, meeting_id)
    lines = actions.extract(meeting.notes)
    if keys is not None:
        lines = [a for a in lines if a["key"] in set(keys)]
        if not lines:
            raise ValidationFailedError(_("Satır bulunamadı"))
    linked = selectors.action_items(user, meeting.pk)
    created = []
    for line in lines:
        item = linked.get(line["key"])
        if item and item.task_id and not item.task.deleted_at:
            continue
        with transaction.atomic():
            task = _make_task(user, meeting, line)
            try:
                with transaction.atomic():
                    MeetingActionItem.objects.update_or_create(
                        user=user, meeting=meeting, key=line["key"],
                        defaults={"text": line["text"], "task": task})
            except IntegrityError:  # concurrent double click: the other request linked it
                continue
        created.append(task_selectors.get_task(user, task.pk))
    return created
