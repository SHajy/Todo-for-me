from django.db import models

from apps.core.models import UserOwnedModel


class Label(UserOwnedModel):
    name = models.CharField(max_length=60)
    color = models.CharField(max_length=9, default="#14b8a6")
    is_favorite = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["user", "name"], name="uniq_label_user_name")]
