"""Download the faster-whisper model once (needs internet). Transcription itself is fully offline."""
from django.core.management.base import BaseCommand, CommandError

from apps.meetings import conf


class Command(BaseCommand):
    help = "Whisper modelini indirir (WHISPER_MODEL, varsayılan small). Yalnızca bu komut internet kullanır."

    def add_arguments(self, parser):
        parser.add_argument("--model", default=conf.whisper_model())

    def handle(self, *args, model, **opts):
        try:
            from faster_whisper.utils import download_model
        except ImportError:
            raise CommandError("faster-whisper kurulu değil (pip install -r requirements.txt)") from None
        target = conf.whisper_dir()
        target.mkdir(parents=True, exist_ok=True)
        try:
            path = download_model(model, cache_dir=str(target))
        except Exception as exc:
            raise CommandError(f"Model indirilemedi ({type(exc).__name__}). İnternet bağlantısını kontrol "
                               "edin ya da modeli elle kopyalayıp WHISPER_MODEL_PATH ile gösterin.") from None
        self.stdout.write(self.style.SUCCESS(f"Model hazır: {path}"))
