from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel, UserOwnedModel


class Task(SoftDeleteModel, SyncedModel, UserOwnedModel):
    PRIORITY = [(1, "P1 Acil"), (2, "P2 Yüksek"), (3, "P3 Orta"), (4, "P4 Yok")]
    STATUS = [("todo", "Yapılacak"), ("doing", "Sürüyor"), ("waiting", "Bekliyor"), ("done", "Bitti")]

    title = models.CharField(max_length=500)
    description = models.TextField(blank=True, max_length=20000)
    project = models.ForeignKey("projects.Project", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="tasks")
    section = models.ForeignKey("projects.Section", null=True, blank=True,
                                on_delete=models.SET_NULL, related_name="tasks")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE,
                               related_name="subtasks")
    labels = models.ManyToManyField("labels.Label", blank=True, related_name="tasks")
    priority = models.PositiveSmallIntegerField(choices=PRIORITY, default=4)
    status = models.CharField(max_length=8, choices=STATUS, default="todo", db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    due_time = models.TimeField(null=True, blank=True)
    deadline = models.DateField(null=True, blank=True)
    estimate_min = models.PositiveIntegerField(null=True, blank=True)
    recurrence = models.JSONField(null=True, blank=True)
    recurrence_text = models.CharField(max_length=200, blank=True)
    my_day_date = models.DateField(null=True, blank=True)
    waiting_for = models.CharField(max_length=120, blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    focus_seconds = models.PositiveIntegerField(default=0)
    order = models.FloatField(default=0)
    client_id = models.UUIDField(null=True, blank=True, db_index=True)
    search_text = models.TextField(blank=True, editable=False)

    class Meta:
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["user", "status", "due_date"])]


class ChecklistItem(SyncedModel, UserOwnedModel):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="checklist")
    text = models.CharField(max_length=300)
    done = models.BooleanField(default=False)
    order = models.FloatField(default=0)


class Comment(SoftDeleteModel, SyncedModel, UserOwnedModel):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    body = models.TextField(max_length=10000)
