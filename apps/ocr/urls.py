from django.urls import path

from . import views as v

app_name = "ocr"
urlpatterns = [
    path("", v.index, name="index"),
    path("yukle/", v.upload, name="upload"),
    path("<int:doc_id>/", v.detail, name="detail"),
    path("<int:doc_id>/kaydet/", v.save, name="save"),
    path("<int:doc_id>/sil/", v.delete, name="delete"),
    path("<int:doc_id>/onizleme/", v.preview, name="preview"),
    path("<int:doc_id>/dosya/", v.download, name="download"),
]
