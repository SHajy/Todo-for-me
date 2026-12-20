from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel, UserOwnedModel


class Project(SoftDeleteModel, SyncedModel, UserOwnedModel):
    VIEW = [("list", "Liste"), ("board", "Pano")]
    name = models.CharField(max_length=120)
    color = models.CharField(max_length=9, default="#6366f1")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="children")
    is_favorite = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)
    view = models.CharField(max_length=8, choices=VIEW, default="list")
    order = models.FloatField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Section(SoftDeleteModel, SyncedModel, UserOwnedModel):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="sections")
    name = models.CharField(max_length=120)
    order = models.FloatField(default=0)

    class Meta:
        ordering = ["order", "id"]
