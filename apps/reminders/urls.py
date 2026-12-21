from django.urls import path

from . import views

app_name = "reminders"
urlpatterns = [
    path("due/", views.due, name="due"),
    path("<int:reminder_id>/seen/", views.seen, name="seen"),
    path("<int:reminder_id>/snooze/", views.snooze, name="snooze"),
    path("task/<int:task_id>/", views.task_section, name="task_section"),
    path("task/<int:task_id>/add/", views.task_add, name="task_add"),
    path("task/<int:task_id>/<int:reminder_id>/delete/", views.task_remove, name="task_remove"),
]
