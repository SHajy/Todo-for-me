import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.push import vapid


class Command(BaseCommand):
    help = "Web push için VAPID anahtar çifti üretir (özel anahtar dosyaya yazılır)."

    def add_arguments(self, parser):
        parser.add_argument("--dosya", default=str(Path(settings.DATA_DIR) / "vapid_private.pem"))
        parser.add_argument("--zorla", action="store_true", help="Var olan dosyanın üzerine yaz")

    def handle(self, *args, **opts):
        target = Path(opts["dosya"])
        if target.exists() and not opts["zorla"]:
            raise CommandError(f"{target} zaten var; --zorla ile değiştirin (mevcut abonelikler geçersiz olur)")  # noqa: E501
        pem, public = vapid.generate()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(pem, encoding="utf-8")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        self.stdout.write("Ortam değişkenlerine ekleyin (.env):")
        self.stdout.write(f"VAPID_PRIVATE_KEY={target}")
        self.stdout.write(f"VAPID_PUBLIC_KEY={public}")
