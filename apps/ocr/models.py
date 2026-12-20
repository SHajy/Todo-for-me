from django.db import models

from apps.core.models import UserOwnedModel


class OcrDocument(UserOwnedModel):
    STATUS = [("new", "new"), ("processed", "processed"), ("failed", "failed"), ("saving", "saving"),
              ("saved", "saved")]

    original_name = models.CharField(max_length=200)
    stored_name = models.CharField(max_length=64, unique=True)   # random; never user controlled
    kind = models.CharField(max_length=5)                        # pdf | image
    size = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATUS, default="new", db_index=True)
    text = models.TextField(blank=True)
    source = models.CharField(max_length=10, blank=True)         # text | ocr | mixed | none
    suggestions = models.JSONField(default=dict, blank=True)     # {title, date, amount}
    note = models.CharField(max_length=200, blank=True)          # processing message (no secrets)
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")

    class Meta:
        ordering = ["-id"]
