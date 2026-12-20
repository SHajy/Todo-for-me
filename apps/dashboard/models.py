from django.db import models

from apps.core.models import UserOwnedModel


class DashboardLayout(UserOwnedModel):
    """A saved dashboard view: ordered ``[{"key": ..., "size": "s|m|l"}]``."""
    name = models.CharField(max_length=60)
    is_default = models.BooleanField(default=False)
    layout = models.JSONField(default=list)

    class Meta:
        ordering = ["name", "id"]
        constraints = [models.UniqueConstraint(fields=["user", "name"], name="uniq_dashboard_name")]
