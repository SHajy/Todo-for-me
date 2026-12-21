from django.apps import AppConfig


class NotesConfig(AppConfig):
    name = "apps.notes"

    def ready(self):
        from . import services  # noqa: F401  (registers undo handlers)
