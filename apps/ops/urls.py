from django.urls import path

from . import views as v

app_name = "ops"
urlpatterns = [
    path("data/", v.data_page, name="data"),
    path("data/csv/", v.export_csv, name="export_csv"),
    path("data/json/", v.export_json, name="export_json"),
    path("data/ice-aktar/", v.import_preview, name="import_preview"),
    path("data/ice-aktar/uygula/", v.import_confirm, name="import_confirm"),
]
