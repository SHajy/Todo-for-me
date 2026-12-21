from django.apps import AppConfig


class OpsConfig(AppConfig):
    name = "apps.ops"

    def ready(self):
        try:  # activity log is optional: register the undo handler for imports when it exists
            from apps.activity import services as activity

            from . import services
            activity.register_undo("ops.import")(services.undo_import)
        except Exception:
            pass
