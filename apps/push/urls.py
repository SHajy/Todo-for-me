from django.urls import path

from . import views as v

app_name = "push"
urlpatterns = [
    path("", v.devices, name="devices"),
    path("abone/", v.subscribe, name="subscribe"),
    path("iptal/", v.unsubscribe, name="unsubscribe"),
    path("cihaz/<int:sub_id>/sil/", v.remove, name="remove"),
    path("test/", v.test, name="test"),
]
