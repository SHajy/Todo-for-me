from django.core.management.base import BaseCommand, CommandError

from apps.ops import health


class Command(BaseCommand):
    help = "Sistem sağlık denetimi (çıkış kodu 1: kritik sorun)."

    def handle(self, *args, **opts):
        results = health.checks()
        for name, status, detail in results:
            style = {"ok": self.style.SUCCESS, "warn": self.style.WARNING}.get(status, self.style.ERROR)
            self.stdout.write(style(f"{status.upper():5} {name:11} {detail}"))
        if not health.healthy(results):
            raise CommandError("Sağlık denetimi başarısız")
