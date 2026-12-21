from django.core.management.base import BaseCommand

from apps.sync import services
from apps.sync.models import Peer


class Command(BaseCommand):
    help = "Sync with every paired device that has an address (or only --peer NAME)."

    def add_arguments(self, parser):
        parser.add_argument("--peer", default="")

    def handle(self, *args, **opts):
        peers = Peer.objects.exclude(base_url="")
        if opts["peer"]:
            peers = peers.filter(name=opts["peer"])
        for peer in peers:
            r = services.sync_with_peer(peer)
            state = "ok" if r["ok"] else f"skipped ({r['error']})"
            self.stdout.write(f"{peer.name}: {state} pulled={r['pulled']} pushed={r['pushed']}")
