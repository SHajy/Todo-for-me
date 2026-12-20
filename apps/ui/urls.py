from django.urls import path
from django.views.i18n import set_language

from apps.activity.views import undo_view
from apps.ui import views as v

app_name = "ui"

urlpatterns = [
    path("", v.home, name="home"),
    path("giris/", v.LoginView.as_view(), name="login"),
    path("cikis/", v.logout_view, name="logout"),
    path("dil/", set_language, name="set_language"),
    path("gelen-kutusu/", v.inbox, name="inbox"),
    path("bugun/", v.today, name="today"),
    path("yaklasan/", v.upcoming, name="upcoming"),
    path("matris/", v.matrix, name="matrix"),
    path("takvim/", v.calendar_view, name="calendar"),
    path("pano/", v.dashboard, name="dashboard"),
    path("odak/", v.focus, name="focus"),
    path("ara/", v.search, name="search"),
    path("cop/", v.trash, name="trash"),
    path("filtreler/", v.filters, name="filters"),
    path("filtreler/<int:filter_id>/", v.filter_run, name="filter_run"),
    path("filtreler/yeni/", v.filter_create, name="filter_create"),
    path("filtreler/<int:filter_id>/sil/", v.filter_delete, name="filter_delete"),
    path("projeler/yeni/", v.project_create, name="project_create"),
    path("projeler/<int:project_id>/", v.project, name="project"),
    path("projeler/<int:project_id>/gorunum/", v.project_view, name="project_view"),
    path("projeler/<int:project_id>/sil/", v.project_delete, name="project_delete"),
    path("etiketler/yeni/", v.label_create, name="label_create"),
    path("etiketler/<int:label_id>/", v.label, name="label"),
    path("gorev/<int:task_id>/", v.task_detail_page, name="task_page"),
    # HTMX / fetch endpoints
    path("ui/gorev/<int:task_id>/", v.task_detail, name="task_detail"),
    path("ui/gorev/<int:task_id>/kaydet/", v.task_save, name="task_save"),
    path("ui/gorev/<int:task_id>/<slug:action>/", v.task_action, name="task_action"),
    path("ui/hizli-ekle/", v.quick_add, name="quick_add"),
    path("ui/onizleme/", v.quick_preview, name="quick_preview"),
    path("geri-al/<int:event_id>/", undo_view, name="undo"),
    path("ui/sayaclar/", v.sidebar_counts, name="counts"),
    path("ui/ara.json", v.task_search_json, name="search_json"),
    # PWA
    path("sw.js", v.service_worker, name="sw"),
    path("manifest.webmanifest", v.web_manifest, name="manifest"),
    path("cevrimdisi/", v.offline, name="offline"),
]
