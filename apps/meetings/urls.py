from django.urls import path

from . import views as v
from . import views_files as f

app_name = "meetings"
urlpatterns = [
    path("", v.index, name="index"),
    path("yeni/", v.create, name="create"),
    path("onizleme/", v.preview, name="preview"),
    path("<int:meeting_id>/", v.detail, name="detail"),
    path("<int:meeting_id>/kaydet/", v.save, name="save"),
    path("<int:meeting_id>/sil/", v.delete, name="delete"),
    path("<int:meeting_id>/gorevler/", v.make_tasks, name="make_tasks"),
    path("<int:meeting_id>/hatirlatici/", v.remind, name="remind"),
    path("<int:meeting_id>/dosya/", f.upload, name="upload"),
    path("<int:meeting_id>/dosya/<int:att_id>/", f.download, name="download"),
    path("<int:meeting_id>/dosya/<int:att_id>/kucuk/", f.thumb, name="thumb"),
    path("<int:meeting_id>/dosya/<int:att_id>/sil/", f.delete, name="file_delete"),
    path("<int:meeting_id>/kayit/parca/", f.chunk, name="chunk"),
    path("<int:meeting_id>/kayit/bitir/", f.finish, name="finish"),
    path("<int:meeting_id>/kayit/panel/", f.panel, name="panel"),
    path("<int:meeting_id>/kayit/<int:rec_id>/yaziya-cevir/", f.transcribe, name="transcribe"),
    path("<int:meeting_id>/kayit/<int:rec_id>/notlara-ekle/", f.insert, name="insert"),
]
