from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("haftalik/", views.weekly_review, name="review"),
    path("layout/", views.save, name="save"),
    path("layout/<int:layout_id>/default/", views.make_default, name="default"),
    path("layout/<int:layout_id>/delete/", views.remove, name="delete"),
]
