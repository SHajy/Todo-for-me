from django.apps import AppConfig


class DashboardConfig(AppConfig):
    name = "apps.dashboard"

    def ready(self):
        from . import widgets  # noqa: F401  (registers the built-in widgets)
