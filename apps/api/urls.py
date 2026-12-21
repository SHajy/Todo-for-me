from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.reminders.api import DueRemindersView

from . import views_misc as m
from . import views_tasks as t

router = DefaultRouter(trailing_slash=True)
router.register("tasks", t.TaskViewSet, basename="task")
router.register("projects", m.ProjectViewSet, basename="project")
router.register("sections", m.SectionViewSet, basename="section")
router.register("labels", m.LabelViewSet, basename="label")
router.register("filters", m.FilterViewSet, basename="filter")

app_name = "api"
urlpatterns = [
    path("quick-add/", t.QuickAddView.as_view(), name="quick-add"),
    path("search/", t.SearchView.as_view(), name="search"),
    path("counts/", t.CountsView.as_view(), name="counts"),
    path("reminders/due/", DueRemindersView.as_view(), name="reminders-due"),
    path("trash/", t.TrashView.as_view(), name="trash"),
    path("checklist/<int:pk>/", t.ChecklistItemView.as_view(), name="checklist-item"),
    *router.urls,
]
