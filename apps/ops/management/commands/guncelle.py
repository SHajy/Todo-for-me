from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.ops import backup, services


class Command(BaseCommand):
    help = "Güvenli güncelleme: (anahtar varsa) yedek -> migrate -> collectstatic -> check. Kodu önce siz çekin."  # noqa: E501

    def add_arguments(self, parser):
        parser.add_argument("--yedeksiz", action="store_true", help="Yedek almadan ilerle")

    def handle(self, *args, **opts):
        if not opts["yedeksiz"]:
            if not backup.key_configured():
                raise CommandError("Yedek anahtarı yok: önce yedek_anahtar_uret ya da --yedeksiz kullanın")
            run = services.run_backup("manual")
            if not run.ok:
                raise CommandError(f"Yedek alınamadı, güncelleme durduruldu: {run.error}")
            self.stdout.write(f"Yedek: {run.filename}")
        call_command("migrate", interactive=False, verbosity=1)
        if not settings.DEBUG:
            call_command("collectstatic", interactive=False, verbosity=0)
        call_command("check")
        self.stdout.write(self.style.SUCCESS("Güncelleme tamam. Servisi yeniden başlatın."))
