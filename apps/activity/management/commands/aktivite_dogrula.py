from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.activity.services import verify_chain


class Command(BaseCommand):
    help = "Verify the activity log hash chain of every user (non-zero exit when tampered)."

    def handle(self, *args, **opts):
        broken = 0
        for user in get_user_model().objects.all():
            bad = verify_chain(user)
            if bad:
                broken += 1
                self.stderr.write(f"user {user.pk}: broken events {bad}")
        if broken:
            raise CommandError(f"Activity chain broken for {broken} user(s)")
        self.stdout.write(self.style.SUCCESS("Activity chain OK"))
