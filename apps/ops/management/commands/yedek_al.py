from django.core.management.base import BaseCommand, CommandError

from apps.ops import services


class Command(BaseCommand):
    help = "Şifreli tam yedek (.todobak) alır."

    def handle(self, *args, **opts):
        run = services.run_backup("manual")
        if not run.ok:
            raise CommandError(f"Yedek alınamadı: {run.error}")
        self.stdout.write(self.style.SUCCESS(f"{run.filename} ({run.size} bayt)"))
