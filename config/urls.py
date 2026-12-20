from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.api.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("notes/", include("apps.notes.urls")),
    path("reminders/", include("apps.reminders.urls")),
    path("calendars/", include("apps.calendars.urls")),
    path("capture/", include("apps.capture.urls")),
    path("push/", include("apps.push.urls")),
    path("ocr/", include("apps.ocr.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("ops/", include("apps.ops.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("activity/", include("apps.activity.urls")),
    path("", include("apps.ui.urls")),
]
