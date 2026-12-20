import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.ops import backup


class Command(BaseCommand):
    help = "Yedek şifreleme anahtarı (Fernet) üretir. Anahtarı kaybederseniz yedekler açılamaz."

    def add_arguments(self, parser):
        parser.add_argument("--dosya", help="Anahtarı bu dosyaya yaz (var olanı ezmez)")

    def handle(self, *args, **opts):
        key = backup.new_key()
        if opts["dosya"]:
            target = Path(opts["dosya"])
            if target.exists():
                raise CommandError(f"{target} zaten var; ezilmez")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(key, encoding="utf-8")
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
            self.stdout.write(f"Yazıldı: {target}\nTODO_BACKUP_KEY_FILE={target}")
        else:
            self.stdout.write(f"TODO_BACKUP_KEY={key}")
        self.stdout.write("Anahtarı yedeklerden AYRI bir yerde saklayın.")
