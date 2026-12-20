from rest_framework.response import Response
from rest_framework.views import APIView

from .views import due_payload


class DueRemindersView(APIView):
    """GET /api/v1/reminders/due/ - polled by the open page and by the Android poller."""

    def get(self, request):
        return Response(due_payload(request.user))
