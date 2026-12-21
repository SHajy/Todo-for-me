"""Thin serializers: output shaping + input type validation only (rules live in services)."""
from rest_framework import serializers

from apps.filters.models import SavedFilter
from apps.labels.models import Label
from apps.projects.models import Project, Section
from apps.tasks.models import ChecklistItem, Task


class LabelSerializer(serializers.ModelSerializer):
    open_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Label
        fields = ["id", "name", "color", "is_favorite", "open_count"]
        read_only_fields = ["id"]


class LabelBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Label
        fields = ["id", "name", "color"]


class ProjectSerializer(serializers.ModelSerializer):
    parent_id = serializers.IntegerField(allow_null=True, required=False)
    open_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Project
        fields = ["id", "name", "color", "parent_id", "is_favorite", "is_archived", "view", "order",
                  "open_count"]
        read_only_fields = ["id", "is_archived", "order"]


class SectionSerializer(serializers.ModelSerializer):
    project_id = serializers.IntegerField()

    class Meta:
        model = Section
        fields = ["id", "project_id", "name", "order"]
        read_only_fields = ["id"]


class FilterSerializer(serializers.ModelSerializer):
    class Meta:
        model = SavedFilter
        fields = ["id", "name", "query", "color", "is_favorite"]
        read_only_fields = ["id"]


class ChecklistSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ["id", "text", "done", "order"]
        read_only_fields = ["id"]


class TaskSerializer(serializers.ModelSerializer):
    labels = LabelBriefSerializer(many=True, read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True, default=None)
    subtask_count = serializers.IntegerField(read_only=True, default=0)
    subtask_done_count = serializers.IntegerField(read_only=True, default=0)
    checklist_count = serializers.IntegerField(read_only=True, default=0)
    checklist_done_count = serializers.IntegerField(read_only=True, default=0)
    checklist = ChecklistSerializer(many=True, read_only=True)

    class Meta:
        model = Task
        fields = ["id", "title", "description", "project_id", "project_name", "section_id",
                  "parent_id", "labels", "priority", "status", "due_date", "due_time", "deadline",
                  "estimate_min", "recurrence", "recurrence_text", "my_day_date", "waiting_for",
                  "follow_up_date", "completed_at", "focus_seconds", "order", "created_at",
                  "updated_at", "deleted_at", "subtask_count", "subtask_done_count",
                  "checklist_count", "checklist_done_count", "checklist"]


class TaskListSerializer(TaskSerializer):
    """List items omit the (not prefetched) checklist body."""

    class Meta(TaskSerializer.Meta):
        fields = [f for f in TaskSerializer.Meta.fields if f != "checklist"]


class TaskWriteSerializer(serializers.Serializer):
    title = serializers.CharField(allow_blank=True, required=False)
    description = serializers.CharField(allow_blank=True, required=False)
    project_id = serializers.IntegerField(allow_null=True, required=False)
    section_id = serializers.IntegerField(allow_null=True, required=False)
    parent_id = serializers.IntegerField(allow_null=True, required=False)
    label_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    priority = serializers.IntegerField(required=False)
    status = serializers.CharField(required=False)
    due_date = serializers.DateField(allow_null=True, required=False)
    due_time = serializers.TimeField(allow_null=True, required=False)
    deadline = serializers.DateField(allow_null=True, required=False)
    estimate_min = serializers.IntegerField(allow_null=True, required=False, min_value=0)
    recurrence = serializers.DictField(allow_null=True, required=False)
    recurrence_text = serializers.CharField(allow_blank=True, required=False)
    waiting_for = serializers.CharField(allow_blank=True, required=False)
    follow_up_date = serializers.DateField(allow_null=True, required=False)
    order = serializers.FloatField(required=False)
    my_day_date = serializers.DateField(allow_null=True, required=False)


class QuickAddSerializer(serializers.Serializer):
    text = serializers.CharField(allow_blank=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)


class BulkSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=500)
    action = serializers.CharField()
    project_id = serializers.IntegerField(required=False, allow_null=True)
    section_id = serializers.IntegerField(required=False, allow_null=True)
    to = serializers.DateField(required=False)
    add = serializers.ListField(child=serializers.IntegerField(), required=False)
    remove = serializers.ListField(child=serializers.IntegerField(), required=False)
