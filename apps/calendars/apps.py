from django.apps import AppConfig


class CalendarsConfig(AppConfig):
    name = "apps.calendars"

    def ready(self):
        from apps.tasks import hooks

        from .selectors import get_calendar
        hooks.set_calendar_provider(get_calendar)
