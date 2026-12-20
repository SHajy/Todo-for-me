import datetime

from django.conf import settings
from django.db import models


class Profile(models.Model):
    LANGUAGES = [("tr", "Türkçe"), ("en", "English"), ("ru", "Русский")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    language = models.CharField(max_length=5, choices=LANGUAGES, default="tr")
    timezone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    default_reminder_time = models.TimeField(default=datetime.time(9, 0))
    channel_inapp = models.BooleanField(default=True)
    channel_push = models.BooleanField(default=False)
    channel_email = models.BooleanField(default=False)

    def __str__(self):
        return f"Profile({self.user_id})"
