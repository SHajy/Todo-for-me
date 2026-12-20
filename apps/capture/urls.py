from django.urls import path

from . import views as v

app_name = "capture"
urlpatterns = [
    path("", v.index, name="index"),
    path("takvim/yeni/", v.feed_create, name="feed_create"),
    path("takvim/<int:feed_id>/iptal/", v.feed_revoke, name="feed_revoke"),
    path("takvim/<int:feed_id>/sil/", v.feed_delete, name="feed_delete"),
]
