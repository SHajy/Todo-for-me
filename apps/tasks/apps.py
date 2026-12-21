from django.apps import AppConfig


class TasksConfig(AppConfig):
    name = "apps.tasks"

    def ready(self):
        from . import undo  # noqa: F401  (registers undo handlers)
