from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.views import set_language
from apps.capture.views import ics_feed

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/meetings/", include("apps.meetings.api_urls")),
    path("api/v1/", include("apps.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("ics/<str:token>.ics", ics_feed, name="ics_feed"),
    path("notes/", include("apps.notes.urls")),
    path("meetings/", include("apps.meetings.urls")),
    path("reminders/", include("apps.reminders.urls")),
    path("calendars/", include("apps.calendars.urls")),
    path("capture/", include("apps.capture.urls")),
    path("push/", include("apps.push.urls")),
    path("sync/", include("apps.sync.urls")),
    path("ocr/", include("apps.ocr.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("ops/", include("apps.ops.urls")),
    path("sistem/", include("apps.ops.system_urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("activity/", include("apps.activity.urls")),
    path("dil/", set_language),  # same URL as ui:set_language, but also saves the profile
    path("", include("apps.ui.urls")),
]
