from django.urls import path

from . import api

app_name = "meetings_api"
urlpatterns = [
    path("", api.MeetingList.as_view(), name="list"),
    path("<int:pk>/", api.MeetingDetail.as_view(), name="detail"),
    path("<int:pk>/attachments/", api.AttachmentList.as_view(), name="attachments"),
]
