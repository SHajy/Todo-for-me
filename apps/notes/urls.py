from django.urls import path

from . import views
from . import views_decisions as d

app_name = "notes"
urlpatterns = [
    path("", views.note_list, name="list"),
    path("yeni/", views.note_edit, name="create"),
    path("<int:note_id>/", views.note_detail, name="detail"),
    path("<int:note_id>/duzenle/", views.note_edit, name="edit"),
    path("<int:note_id>/<slug:action>/", views.note_action, name="action"),
    path("decisions/", d.decision_list, name="decisions"),
    path("decisions/new/", d.decision_edit, name="decision_create"),
    path("decisions/export.csv", d.decision_export, name="decision_export"),
    path("decisions/<int:decision_id>/", d.decision_detail, name="decision_detail"),
    path("decisions/<int:decision_id>/edit/", d.decision_edit, name="decision_edit"),
    path("decisions/<int:decision_id>/<slug:action>/", d.decision_action, name="decision_action"),
]
