from django.db import models

from apps.core.models import SyncedModel, UserOwnedModel


class SavedFilter(SyncedModel, UserOwnedModel):
    name = models.CharField(max_length=80)
    query = models.CharField(max_length=500)
    color = models.CharField(max_length=9, default="#f59e0b")
    is_favorite = models.BooleanField(default=False)
