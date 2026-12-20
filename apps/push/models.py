from django.db import models

from apps.core.models import UserOwnedModel


class PushSubscription(UserOwnedModel):
    """One browser/device. Same user can have many (multi-device)."""
    endpoint = models.TextField(unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(default=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=120, blank=True)  # masked: status text only

    class Meta:
        ordering = ["-id"]
