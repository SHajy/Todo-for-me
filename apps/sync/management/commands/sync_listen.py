from django.core.management.base import BaseCommand

from apps.sync import discovery
from apps.sync.models import Device


class Command(BaseCommand):
    help = "Answer LAN discovery broadcasts so other devices can suggest this one when pairing."

    def add_arguments(self, parser):
        parser.add_argument("--http-port", type=int, default=8000)

    def handle(self, *args, **opts):
        dev = Device.get()
        url = discovery.own_url(opts["http_port"])
        self.stdout.write(f"listening on UDP {discovery.PORT} as {dev.name} {url}")
        try:
            discovery.serve(str(dev.device_id), dev.name, url)
        except KeyboardInterrupt:
            pass
