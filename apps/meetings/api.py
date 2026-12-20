"""REST endpoints under /api/v1/meetings/ (session auth; clients send X-CSRFToken)."""
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.base import CoreErrorMixin
from apps.core.errors import ValidationFailedError

from . import selectors, services, services_files


class MeetingIn(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)
    location = serializers.CharField(max_length=300, required=False, allow_blank=True)
    participants = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    agenda = serializers.CharField(max_length=20000, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=20000, required=False, allow_blank=True)
    status = serializers.ChoiceField(["planned", "done"], required=False)
    project_id = serializers.IntegerField(required=False, allow_null=True)
    client_id = serializers.UUIDField(required=False, allow_null=True)


def meeting_json(m) -> dict:
    return {"id": m.pk, "uuid": str(m.uuid), "title": m.title, "starts_at": m.starts_at,
            "ends_at": m.ends_at, "location": m.location, "participants": m.participants,
            "agenda": m.agenda, "notes": m.notes, "status": m.status, "project_id": m.project_id,
            "client_id": m.client_id, "updated_at": m.updated_at}


def attachment_json(a) -> dict:
    rec = getattr(a, "recording", None) if a.kind == "audio" else None
    return {"id": a.pk, "uuid": str(a.uuid), "name": a.original_name, "kind": a.kind, "size": a.size,
            "sha256": a.sha256, "client_id": a.client_id,
            "recording": {"id": rec.pk, "status": rec.status} if rec else None}


class MeetingList(CoreErrorMixin, APIView):
    def get(self, request):
        return Response([meeting_json(m) for m in selectors.list_meetings(request.user)[:500]])

    def post(self, request):
        s = MeetingIn(data=request.data)
        s.is_valid(raise_exception=True)
        data = dict(s.validated_data)
        before = selectors.find_by_client_id(request.user, data.get("client_id"))
        m = services.create_meeting(request.user, **data)
        return Response(meeting_json(m), status=status.HTTP_200_OK if before else status.HTTP_201_CREATED)


class MeetingDetail(CoreErrorMixin, APIView):
    def get(self, request, pk):
        return Response(meeting_json(selectors.get_meeting(request.user, pk)))

    def patch(self, request, pk):
        s = MeetingIn(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        data = {k: v for k, v in s.validated_data.items() if k != "client_id"}
        return Response(meeting_json(services.update_meeting(request.user, pk, **data)))

    def delete(self, request, pk):
        services.delete_meeting(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AttachmentList(CoreErrorMixin, APIView):
    """POST multipart: file (one or more), optional client_id (idempotent) and transcribe=0."""
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        selectors.get_meeting(request.user, pk)
        return Response([attachment_json(a) for a in selectors.list_attachments(request.user, pk)])

    def post(self, request, pk):
        selectors.get_meeting(request.user, pk)
        files = request.FILES.getlist("file")
        if not files:
            raise ValidationFailedError("file is required")
        cid = serializers.UUIDField(required=False, allow_null=True).run_validation(
            request.data.get("client_id") or None) if len(files) == 1 else None
        transcribe = str(request.data.get("transcribe", "1")) != "0"
        out, created_any = [], False
        for f in files[:20]:
            att, created = services_files.add_upload(request.user, pk, f, client_id=cid, transcribe=transcribe)  # noqa: E501
            created_any = created_any or created
            out.append(attachment_json(att))
        body = out[0] if len(out) == 1 else out
        return Response(body, status=status.HTTP_201_CREATED if created_any else status.HTTP_200_OK)
