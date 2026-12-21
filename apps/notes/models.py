from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel, UserOwnedModel

NOTE_MAX = 20000
DECISION_MAX = 10000


class Note(SoftDeleteModel, SyncedModel, UserOwnedModel):
    title = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True, max_length=NOTE_MAX)       # markdown
    pinned = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)
    labels = models.ManyToManyField("labels.Label", blank=True, related_name="notes")
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    search_text = models.TextField(blank=True, editable=False)

    class Meta:
        ordering = ["-pinned", "-updated_at", "-id"]


class Decision(SoftDeleteModel, SyncedModel, UserOwnedModel):
    STATUS = [("proposed", "Önerildi"), ("accepted", "Kabul edildi"), ("rejected", "Reddedildi"),
              ("superseded", "Geçersiz kılındı")]

    what = models.TextField(max_length=DECISION_MAX)
    why = models.TextField(blank=True, max_length=DECISION_MAX)
    alternatives = models.TextField(blank=True, max_length=DECISION_MAX)
    decided_on = models.DateField(null=True, blank=True)
    decided_by = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="proposed", db_index=True)
    superseded_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="supersedes")
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    note = models.ForeignKey(Note, null=True, blank=True, on_delete=models.SET_NULL, related_name="decisions")
    search_text = models.TextField(blank=True, editable=False)

    class Meta:
        ordering = ["-decided_on", "-id"]
