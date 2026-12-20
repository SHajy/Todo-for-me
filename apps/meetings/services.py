import logging
from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.errors import ValidationFailedError
from apps.projects import selectors as project_selectors
from apps.tasks import services as task_services
from apps.tasks.parsing import parse

from . import selectors
from .models import TEXT_MAX, Meeting

log = logging.getLogger(__name__)
EDITABLE = {"title", "starts_at", "ends_at", "location", "participants", "agenda", "notes", "status",
            "project_id"}
LIMITS = {"title": 200, "location": 300, "participants": 2000, "agenda": TEXT_MAX, "notes": TEXT_MAX}
DEFAULT_HOUR = 9


def user_tz(user):
    try:
        from apps.reminders.tz import user_tz as tz
        return tz(user)
    except ImportError:  # reminders is optional here
        return timezone.get_current_timezone()


def _clean(user, fields: dict) -> dict:
    unknown = set(fields) - EDITABLE
    if unknown:
        raise ValidationFailedError(f"Unknown fields: {sorted(unknown)}")
    out = dict(fields)
    for name, limit in LIMITS.items():
        if name in out:
            out[name] = (out[name] or "").replace("\r\n", "\n")
            if len(out[name]) > limit:
                raise ValidationFailedError(_("Metin çok uzun (en fazla %(n)d karakter)") % {"n": limit})
    if "title" in out:
        out["title"] = out["title"].strip()
        if not out["title"]:
            raise ValidationFailedError(_("Başlık boş olamaz"))
    if "status" in out and out["status"] not in ("planned", "done"):
        raise ValidationFailedError(_("Durum geçersiz"))
    if "project_id" in out:
        pid = out["project_id"]
        out["project_id"] = project_selectors.get_project(user, pid).pk if pid else None
    return out


def _check_times(starts, ends):
    if starts and ends and ends < starts:
        raise ValidationFailedError(_("Bitiş, başlangıçtan önce olamaz"))


def create_meeting(user, *, title, client_id=None, **fields) -> Meeting:
    if client_id:
        existing = selectors.find_by_client_id(user, client_id)
        if existing:
            return existing
    data = _clean(user, {"title": title, **fields})
    _check_times(data.get("starts_at"), data.get("ends_at"))
    return Meeting.objects.create(user=user, client_id=client_id, **data)


def quick_create(user, text: str, client_id=None) -> Meeting:
    """'Haftalık toplantı yarın 14:00 #proje' -> meeting; reuses the task quick-add parser."""
    parsed = parse(text or "", timezone.localdate())
    if not parsed.title:
        raise ValidationFailedError(_("Başlık boş olamaz"))
    starts = None
    if parsed.due_date:
        starts = datetime.combine(parsed.due_date, parsed.due_time or time(DEFAULT_HOUR, 0),
                                  tzinfo=user_tz(user))
    project = project_selectors.find_by_name(user, parsed.project) if parsed.project else None
    return create_meeting(user, title=parsed.title, starts_at=starts, client_id=client_id,
                          **({"project_id": project.pk} if project else {}))


@transaction.atomic
def update_meeting(user, meeting_id, **fields) -> Meeting:
    meeting = selectors.get_meeting(user, meeting_id)
    data = _clean(user, fields)
    _check_times(data.get("starts_at", meeting.starts_at), data.get("ends_at", meeting.ends_at))
    for name, value in data.items():
        setattr(meeting, name, value)
    meeting.save()
    return meeting


@transaction.atomic
def delete_meeting(user, meeting_id) -> None:
    meeting = selectors.get_meeting(user, meeting_id)
    meeting.attachments.all().delete()
    meeting.recordings.all().delete()
    meeting.delete()


def create_reminder(user, meeting_id, minutes_before: int = 30):
    """'30 dk önce' reminder: a small task due at the start time carrying a relative reminder."""
    meeting = selectors.get_meeting(user, meeting_id)
    if not meeting.starts_at:
        raise ValidationFailedError(_("Hatırlatıcı için başlangıç zamanı gerekli"))
    try:
        from apps.reminders import services as reminder_services
    except ImportError:
        raise ValidationFailedError(_("Hatırlatıcılar kullanılamıyor")) from None
    if not 0 <= minutes_before <= 7 * 24 * 60:
        raise ValidationFailedError(_("Süre geçersiz"))
    local = meeting.starts_at.astimezone(user_tz(user))
    with transaction.atomic():
        task = None
        if meeting.reminder_task_id:
            try:
                task = task_services.update_task(user, meeting.reminder_task_id, due_date=local.date(),
                                                 due_time=local.time().replace(second=0, microsecond=0))
            except Exception:  # task was deleted meanwhile
                task = None
        if task is None:
            task = task_services.create_task(
                user, title=_("Toplantı: %(t)s") % {"t": meeting.title[:450]}, due_date=local.date(),
                due_time=local.time().replace(second=0, microsecond=0), project_id=meeting.project_id)
            meeting.reminder_task = task
            meeting.save(update_fields=["reminder_task", "updated_at"])
        for old in list(task.reminders.all()):
            old.delete()
        reminder_services.create_reminder(user, task.pk, kind="relative", minutes_before=minutes_before)
    return task


def default_end(meeting: Meeting):
    return meeting.ends_at or (meeting.starts_at + timedelta(hours=1) if meeting.starts_at else None)
