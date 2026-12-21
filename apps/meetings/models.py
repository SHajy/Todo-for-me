import secrets

from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel, UserOwnedModel

TEXT_MAX = 20000


class Meeting(SoftDeleteModel, SyncedModel, UserOwnedModel):
    STATUS = [("planned", "Planlandı"), ("done", "Tamamlandı")]

    title = models.CharField(max_length=200)
    starts_at = models.DateTimeField(null=True, blank=True, db_index=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=300, blank=True)           # place or meeting link
    participants = models.TextField(blank=True, max_length=2000)      # free text
    agenda = models.TextField(blank=True, max_length=TEXT_MAX)        # markdown
    notes = models.TextField(blank=True, max_length=TEXT_MAX)         # markdown
    status = models.CharField(max_length=8, choices=STATUS, default="planned", db_index=True)
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    reminder_task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+")
    client_id = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["-starts_at", "-id"]
        indexes = [models.Index(fields=["user", "starts_at"])]


def pending_name() -> str:
    """Placeholder for rows made by sync before the bytes arrive (unique, never matches storage.SAFE)."""
    return f"pending-{secrets.token_hex(16)}"


class MeetingAttachment(SoftDeleteModel, SyncedModel, UserOwnedModel):
    KINDS = [("image", "image"), ("file", "file"), ("audio", "audio")]
    SYNC_EXCLUDE = ("stored_name", "file_present")                    # local only; bytes = SyncBlob

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="attachments")
    original_name = models.CharField(max_length=200)                  # display only, sanitised
    stored_name = models.CharField(max_length=64, unique=True, default=pending_name)
    file_present = models.BooleanField(default=False)                 # local only
    kind = models.CharField(max_length=5, choices=KINDS)
    size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    client_id = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["id"]


class MeetingRecording(SoftDeleteModel, SyncedModel, UserOwnedModel):
    STATUS = [("none", "none"), ("queued", "queued"), ("processing", "processing"), ("done", "done"),
              ("failed", "failed"), ("unavailable", "unavailable")]

    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="recordings")
    attachment = models.OneToOneField(MeetingAttachment, on_delete=models.CASCADE, related_name="recording")
    duration = models.FloatField(null=True, blank=True)               # seconds
    status = models.CharField(max_length=12, choices=STATUS, default="none", db_index=True)
    transcript = models.TextField(blank=True)
    language = models.CharField(max_length=10, blank=True)
    segments = models.JSONField(default=list, blank=True)             # [{start, end, text}]
    error = models.CharField(max_length=300, blank=True)
    inserted_at = models.DateTimeField(null=True, blank=True)         # transcript copied into notes

    class Meta:
        ordering = ["id"]


class MeetingActionItem(SyncedModel, UserOwnedModel):
    """Link between one action line of the notes and the task made from it (dedupe key)."""
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name="action_items")
    key = models.CharField(max_length=40)                             # sha1 of the normalised line text
    text = models.CharField(max_length=500)
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["meeting", "key"], name="uniq_meeting_action_key")]
