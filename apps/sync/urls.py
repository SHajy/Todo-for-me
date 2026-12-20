from django.urls import path

from . import views, views_api

app_name = "sync"
urlpatterns = [
    path("", views.index, name="index"),
    path("pair/new/", views.pair_new, name="pair_new"),
    path("pair/join/", views.pair_join, name="pair_join"),
    path("now/", views.sync_now, name="now"),
    path("peer/<int:peer_id>/remove/", views.peer_remove, name="peer_remove"),
    path("v1/hello", views_api.hello, name="hello"),
    path("v1/pair", views_api.pair, name="pair"),
    path("v1/changes", views_api.changes, name="changes"),
    path("v1/apply", views_api.apply, name="apply"),
    path("v1/blobs/missing", views_api.blobs_missing, name="blobs_missing"),
    path("v1/blob/<str:sha>", views_api.blob, name="blob"),
]
