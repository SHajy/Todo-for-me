from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.errors import ValidationFailedError
from apps.filters import selectors as fsel
from apps.filters import services as fsrv
from apps.labels import selectors as lsel
from apps.labels import services as lsrv
from apps.projects import selectors as psel
from apps.projects import services as psrv

from .base import CoreErrorMixin
from .serializers import (
    FilterSerializer,
    LabelSerializer,
    ProjectSerializer,
    SectionSerializer,
    TaskListSerializer,
)


class _CrudViewSet(CoreErrorMixin, viewsets.ViewSet):
    lookup_value_regex = "[0-9]+"
    serializer_class = None
    writable: tuple[str, ...] = ()

    def _data(self, request, partial):
        s = self.serializer_class(data=request.data, partial=partial)
        s.is_valid(raise_exception=True)
        return {k: v for k, v in s.validated_data.items() if k in self.writable}

    def _out(self, obj, many=False):
        return Response(self.serializer_class(obj, many=many).data)

    def partial_update(self, request, pk=None):
        return self._out(self.do_update(request.user, pk, **self._data(request, True)))

    update = partial_update

    def destroy(self, request, pk=None):
        self.do_delete(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _created(self, obj):
        return Response(self.serializer_class(obj).data, status=status.HTTP_201_CREATED)


class ProjectViewSet(_CrudViewSet):
    serializer_class = ProjectSerializer
    writable = ("name", "color", "parent_id", "is_favorite", "view")
    do_update = staticmethod(psrv.update_project)
    do_delete = staticmethod(psrv.delete_project)

    def list(self, request):
        archived = request.query_params.get("archived") in ("1", "true")
        return self._out(psel.list_projects(request.user, include_archived=archived), many=True)

    def create(self, request):
        return self._created(psrv.create_project(request.user, **self._data(request, False)))

    def retrieve(self, request, pk=None):
        return self._out(psel.list_projects(request.user, include_archived=True)
                         .filter(pk=psel.get_project(request.user, pk).pk).get())

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        return self._out(psrv.archive_project(request.user, pk, bool(request.data.get("archived", True))))


class SectionViewSet(_CrudViewSet):
    serializer_class = SectionSerializer
    writable = ("name",)
    do_update = staticmethod(psrv.update_section)
    do_delete = staticmethod(psrv.delete_section)

    def list(self, request):
        try:
            pid = int(request.query_params.get("project_id", ""))
        except ValueError:
            raise ValidationFailedError("project_id is required") from None
        return self._out(psel.list_sections(request.user, pid), many=True)

    def create(self, request):
        s = SectionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self._created(psrv.create_section(
            request.user, s.validated_data["project_id"], s.validated_data["name"]))

    def retrieve(self, request, pk=None):
        return self._out(psel.get_section(request.user, pk))

    def partial_update(self, request, pk=None):
        d = self._data(request, True)
        if "order" in request.data:
            d["order"] = float(request.data["order"])
        return self._out(psrv.update_section(request.user, pk, **d))

    update = partial_update


class LabelViewSet(_CrudViewSet):
    serializer_class = LabelSerializer
    writable = ("name", "color", "is_favorite")
    do_update = staticmethod(lsrv.update_label)
    do_delete = staticmethod(lsrv.delete_label)

    def list(self, request):
        return self._out(lsel.list_labels(request.user), many=True)

    def create(self, request):
        return self._created(lsrv.create_label(request.user, **self._data(request, False)))

    def retrieve(self, request, pk=None):
        return self._out(lsel.list_labels(request.user).get(pk=lsel.get_label(request.user, pk).pk))


class FilterViewSet(_CrudViewSet):
    serializer_class = FilterSerializer
    writable = ("name", "query", "color", "is_favorite")
    do_update = staticmethod(fsrv.update_filter)
    do_delete = staticmethod(fsrv.delete_filter)

    def list(self, request):
        return self._out(fsel.list_filters(request.user), many=True)

    def create(self, request):
        return self._created(fsrv.create_filter(request.user, **self._data(request, False)))

    def retrieve(self, request, pk=None):
        return self._out(fsel.get_filter(request.user, pk))

    @action(detail=True, methods=["get"])
    def run(self, request, pk=None):
        f = fsel.get_filter(request.user, pk)
        qs = fsel.run_filter(request.user, f.query, timezone.localdate())
        return Response(TaskListSerializer(qs[:500], many=True).data)

    @action(detail=False, methods=["get"], url_path="run")
    def run_adhoc(self, request):
        """GET /filters/run/?query=bugün & p1  (unsaved query)."""
        qs = fsel.run_filter(request.user, request.query_params.get("query", ""), timezone.localdate())
        return Response(TaskListSerializer(qs[:500], many=True).data)
