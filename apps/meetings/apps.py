from django.apps import AppConfig


class MeetingsConfig(AppConfig):
    name = "apps.meetings"

    def ready(self):
        from apps.sync import blobs

        from . import services_files
        if services_files.materialize not in blobs.on_arrival:
            blobs.on_arrival.append(services_files.materialize)
