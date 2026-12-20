from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import ValidationFailedError
from apps.tasks import selectors, services

from .base import CoreErrorMixin
from .serializers import (
    BulkSerializer,
    ChecklistSerializer,
    QuickAddSerializer,
    TaskListSerializer,
    TaskSerializer,
    TaskWriteSerializer,
)

MAX_LIST = 500


def _page(request, qs):
    try:
        limit = min(int(request.query_params.get("limit", MAX_LIST)), MAX_LIST)
        offset = max(int(request.query_params.get("offset", 0)), 0)
    except ValueError:
        raise ValidationFailedError("limit/offset must be integers") from None
    return TaskListSerializer(qs[offset:offset + limit], many=True).data


def _write(request, partial=True):
    s = TaskWriteSerializer(data=request.data, partial=partial)
    s.is_valid(raise_exception=True)
    return dict(s.validated_data)


def _int(request, name):
    v = request.query_params.get(name)
    if v is None:
        return None
    try:
        return int(v)
    except ValueError:
        raise ValidationFailedError(f"{name} must be an integer") from None


class TaskViewSet(CoreErrorMixin, viewsets.ViewSet):
    lookup_value_regex = "[0-9]+"

    def list(self, request):
        """?view=inbox|today|upcoming|overdue|project|label|completed|all  (+project_id,label_id,days)"""
        user, today = request.user, timezone.localdate()
        view = request.query_params.get("view", "inbox")
        if view == "inbox":
            qs = selectors.inbox(user)
        elif view == "today":
            qs = selectors.today(user, today)
        elif view == "upcoming":
            qs = selectors.upcoming(user, today, days=_int(request, "days") or 7)
        elif view == "overdue":
            qs = selectors.overdue(user, today)
        elif view == "project":
            qs = selectors.by_project(user, _int(request, "project_id"))
        elif view == "label":
            qs = selectors.by_label(user, _int(request, "label_id"))
        elif view == "completed":
            qs = selectors.completed(user)
        elif view == "all":
            qs = selectors.open_tasks(user)
        else:
            raise ValidationFailedError("Unknown view")
        return Response(_page(request, qs))

    def create(self, request):
        data = _write(request, partial=False)
        task = services.create_task(request.user, title=data.pop("title", ""), **data)
        return Response(TaskSerializer(task).data, status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        return Response(TaskSerializer(selectors.get_task(request.user, pk)).data)

    def partial_update(self, request, pk=None):
        task = services.update_task(request.user, pk, **_write(request))
        return Response(TaskSerializer(task).data)

    update = partial_update

    def destroy(self, request, pk=None):
        services.delete_task(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _one(self, task):
        return Response(TaskSerializer(task).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        exp = request.data.get("expected_due_date")
        if exp:
            from rest_framework import serializers
            exp = serializers.DateField().to_internal_value(exp)
        return self._one(services.complete_task(request.user, pk, expected_due_date=exp or None))

    @action(detail=True, methods=["post"])
    def uncomplete(self, request, pk=None):
        return self._one(services.uncomplete_task(request.user, pk))

    @action(detail=True, methods=["post"])
    def snooze(self, request, pk=None):
        from rest_framework import serializers
        to = serializers.DateField().run_validation(request.data.get("to"))
        return self._one(services.snooze_task(request.user, pk, to))

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        d = request.data
        return self._one(services.move_task(
            request.user, pk, project_id=d.get("project_id"), section_id=d.get("section_id"),
            order=d.get("order")))

    @action(detail=True, methods=["post"], url_path="my-day")
    def my_day(self, request, pk=None):
        return self._one(services.add_to_my_day(request.user, pk))

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        return self._one(services.restore_task(request.user, pk))

    @action(detail=True, methods=["post"])
    def checklist(self, request, pk=None):
        item = services.add_checklist_item(request.user, pk, request.data.get("text"))
        return Response(ChecklistSerializer(item).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def bulk(self, request):
        s = BulkSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        ids, act = d.pop("ids"), d.pop("action")
        return Response({"affected": services.bulk_action(request.user, ids, act, **d)})


class ChecklistItemView(CoreErrorMixin, APIView):
    def patch(self, request, pk):
        item = services.update_checklist_item(request.user, pk, **request.data)
        return Response(ChecklistSerializer(item).data)

    def delete(self, request, pk):
        services.delete_checklist_item(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class QuickAddView(CoreErrorMixin, APIView):
    def post(self, request):
        s = QuickAddSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        task, created = services.quick_add(
            request.user, s.validated_data["text"], s.validated_data.get("client_id"))
        return Response(TaskSerializer(task).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class SearchView(CoreErrorMixin, APIView):
    def get(self, request):
        return Response(_page(request, selectors.search(request.user, request.query_params.get("q", ""))))


class CountsView(CoreErrorMixin, APIView):
    def get(self, request):
        return Response(selectors.counts(request.user, timezone.localdate()))


class TrashView(CoreErrorMixin, APIView):
    def get(self, request):
        return Response(_page(request, selectors.trash(request.user)))
