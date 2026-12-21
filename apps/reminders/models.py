from django.db import models

from apps.core.models import SyncedModel, UserOwnedModel


class Reminder(SyncedModel, UserOwnedModel):
    KINDS = [("relative", "Göreve göre"), ("absolute", "Belirli zaman")]

    task = models.ForeignKey("tasks.Task", on_delete=models.CASCADE, related_name="reminders")
    kind = models.CharField(max_length=8, choices=KINDS, default="relative")
    minutes_before = models.PositiveIntegerField(default=0)         # relative only
    remind_at = models.DateTimeField(null=True, blank=True, db_index=True)  # UTC; null = nothing to fire
    use_in_app = models.BooleanField(default=True)
    use_email = models.BooleanField(default=False)
    use_push = models.BooleanField(default=False)
    email_sent_at = models.DateTimeField(null=True, blank=True)
    push_sent_at = models.DateTimeField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)           # in-app channel acknowledged

    class Meta:
        ordering = ["remind_at", "id"]
        indexes = [models.Index(fields=["user", "remind_at"])]

    @property
    def channels(self) -> list[str]:
        return [c for c, on in (("in_app", self.use_in_app), ("email", self.use_email),
                                ("push", self.use_push)) if on]
