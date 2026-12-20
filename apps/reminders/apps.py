from django.apps import AppConfig


class RemindersConfig(AppConfig):
    name = "apps.reminders"

    def ready(self):
        from apps.tasks import hooks

        from . import services
        hooks.subscribe(hooks.SCHEDULE_CHANGED, services.on_schedule_changed)
        hooks.subscribe(hooks.COMPLETED, services.on_completed)
