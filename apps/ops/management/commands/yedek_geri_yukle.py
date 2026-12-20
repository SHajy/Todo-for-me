from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.ops import backup


class Command(BaseCommand):
    help = "Yedeği doğrular (varsayılan: deneme, hiçbir şey değişmez). --uygula ile gerçekten geri yükler."

    def add_arguments(self, parser):
        parser.add_argument("dosya")
        parser.add_argument("--uygula", action="store_true",
                            help="Mevcut verinin ÜZERİNE yazar (önce güvenlik yedeği alınır)")

    def handle(self, *args, **opts):
        path = Path(opts["dosya"])
        if not path.is_file():
            alt = Path(backup.settings.BACKUP_DIR) / opts["dosya"]
            path = alt if alt.is_file() else path
        if not path.is_file():
            raise CommandError("Dosya bulunamadı")
        try:
            info = backup.summarize(path)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(f"Yedek tarihi: {info['manifest']['created_at']}  dosya: {info['files']}")
        for model, n in sorted(info["counts"].items()):
            self.stdout.write(f"  {model}: {n}")
        if not opts["uygula"]:
            self.stdout.write(self.style.WARNING("Deneme çalıştırması: hiçbir şey değişmedi. Uygulamak için --uygula."))  # noqa: E501
            return
        try:
            res = backup.restore(path)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(self.style.SUCCESS(f"Geri yüklendi. Önceki durum: {res['safety']}"))
