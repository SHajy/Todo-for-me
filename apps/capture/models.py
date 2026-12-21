from django.db import models

from apps.core.models import UserOwnedModel


class CalendarFeed(UserOwnedModel):
    """Read-only ICS subscription. Only the SHA-256 of the token is stored."""
    name = models.CharField(max_length=80)
    token_hash = models.CharField(max_length=64, unique=True)
    token_hint = models.CharField(max_length=8)      # first chars, to tell feeds apart in the UI
    include_holidays = models.BooleanField(default=False)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]


class ProcessedMail(models.Model):
    """Each message is handled once (hash of Message-ID + sender, or of the raw bytes)."""
    message_hash = models.CharField(max_length=64, unique=True)
    outcome = models.CharField(max_length=20)         # created | rejected_sender | rejected_auth | ...
    processed_at = models.DateTimeField(auto_now_add=True)


class MailPollState(models.Model):
    """Single row."""
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=40, blank=True)   # ok | disabled | error
    last_error = models.CharField(max_length=120, blank=True)   # exception class name only
    created_total = models.PositiveIntegerField(default=0)
    rejected_total = models.PositiveIntegerField(default=0)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]
