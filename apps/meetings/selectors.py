from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped

from .models import Meeting, MeetingActionItem, MeetingAttachment, MeetingRecording


def _get(model, user, pk, what, **extra):
    try:
        return scoped(model.objects.filter(**extra), user).get(pk=pk)
    except (model.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError(f"{what} not found") from None


def get_meeting(user, meeting_id) -> Meeting:
    return _get(Meeting, user, meeting_id, "Meeting")


def list_meetings(user):
    return scoped(Meeting.objects.select_related("project"), user)


def upcoming(user, now=None):
    now = now or timezone.now()
    cut = now - timedelta(hours=1)
    return list_meetings(user).filter(Q(starts_at__gte=cut) | Q(starts_at__isnull=True),
                                      status="planned").order_by("starts_at", "id")


def past(user, now=None):
    now = now or timezone.now()
    cut = now - timedelta(hours=1)
    return list_meetings(user).filter(Q(starts_at__lt=cut) | Q(status="done")).exclude(
        Q(status="planned", starts_at__isnull=True)).order_by("-starts_at", "-id")


def between(user, start_dt, end_dt):
    """Meetings that start in [start_dt, end_dt) (calendar view, Today strip)."""
    return list_meetings(user).filter(starts_at__gte=start_dt, starts_at__lt=end_dt).order_by("starts_at")


def find_by_client_id(user, client_id):
    return scoped(Meeting.objects.filter(client_id=client_id), user).first() if client_id else None


def list_attachments(user, meeting_id):
    return scoped(MeetingAttachment.objects.filter(meeting_id=meeting_id), user)


def get_attachment(user, meeting_id, attachment_id) -> MeetingAttachment:
    return _get(MeetingAttachment, user, attachment_id, "Attachment", meeting_id=meeting_id)


def find_attachment_by_client_id(user, meeting_id, client_id):
    if not client_id:
        return None
    return scoped(MeetingAttachment.objects.filter(meeting_id=meeting_id, client_id=client_id), user).first()


def list_recordings(user, meeting_id):
    return scoped(MeetingRecording.objects.filter(meeting_id=meeting_id).select_related("attachment"), user)


def get_recording(user, meeting_id, recording_id) -> MeetingRecording:
    return _get(MeetingRecording, user, recording_id,
                "Recording", meeting_id=meeting_id)


def action_items(user, meeting_id) -> dict:
    return {i.key: i for i in scoped(MeetingActionItem.objects.filter(meeting_id=meeting_id), user)
            .select_related("task")}
