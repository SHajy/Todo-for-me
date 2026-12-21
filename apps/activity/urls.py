from django.urls import path

from . import views

app_name = "activity"
urlpatterns = [
    path("undo/<int:event_id>/", views.undo_view, name="undo"),
]
