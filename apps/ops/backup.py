"""Encrypted full backup (.todobak) = magic + Fernet(zip(manifest.json, data.json, files/...))."""
import io
import json
import re
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone

MAGIC = b"TODOBAK1\n"
SCHEMA = 1
NAME_RE = re.compile(r"^todo-\d{8}-\d{6}(-[a-z]+)?\.todobak$")
# not restored: derived, volatile or installation plumbing
EXCLUDE = ["contenttypes", "auth.permission", "sessions", "admin.logentry", "axes", "django_q", "ops",
           "capture.processedmail", "capture.mailpollstate"]


class BackupError(Exception):
    """User-facing message."""


def new_key() -> str:
    return Fernet.generate_key().decode()


def _key() -> bytes:
    raw = (settings.BACKUP_KEY or "").strip()
    if not raw and settings.BACKUP_KEY_FILE:
        try:
            raw = Path(settings.BACKUP_KEY_FILE).read_text(encoding="utf-8").strip()
        except OSError:
            raise BackupError("Yedek anahtar dosyası okunamadı") from None
    if not raw:
        raise BackupError("Yedek anahtarı tanımlı değil (yedek_anahtar_uret komutu, TODO_BACKUP_KEY)")
    return raw.encode()


def fernet() -> Fernet:
    try:
        return Fernet(_key())
    except (ValueError, TypeError):
        raise BackupError("Yedek anahtarı geçersiz") from None


def key_configured() -> bool:
    try:
        fernet()
        return True
    except BackupError:
        return False


def _ocr_dir() -> Path:
    return Path(settings.DATA_DIR) / "ocr"


# Extension point: extra file folders under DATA_DIR that travel with the backup -> (folder, name regex)
FILE_DIRS = {
    "meetings": r"[0-9a-f]{32}\.(jpg|png|webp|gif|heic|webm|ogg|wav|mp3|m4a|flac|aac|bin)",
}


def build_payload() -> bytes:
    out = io.StringIO()
    call_command("dumpdata", exclude=EXCLUDE, use_base_manager=True, indent=None, stdout=out,
                 natural_foreign=True)
    manifest = {"schema": SCHEMA, "created_at": timezone.now().isoformat(),
                "apps": sorted(a.label for a in apps.get_app_configs()
                               if a.name.startswith("apps."))}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest))
        z.writestr("data.json", out.getvalue())
        ocr = _ocr_dir()
        if ocr.is_dir():
            for f in ocr.iterdir():
                if f.is_file():
                    z.write(f, f"files/ocr/{f.name}")
        for folder in FILE_DIRS:
            src = Path(settings.DATA_DIR) / folder
            if src.is_dir():
                for f in src.iterdir():
                    if f.is_file():
                        z.write(f, f"files/{folder}/{f.name}")
    return buf.getvalue()


def encrypt(payload: bytes) -> bytes:
    return MAGIC + fernet().encrypt(payload)


def decrypt(blob: bytes) -> bytes:
    if not blob.startswith(MAGIC):
        raise BackupError("Bu bir .todobak dosyası değil")
    try:
        return fernet().decrypt(blob[len(MAGIC):])
    except InvalidToken:
        raise BackupError("Anahtar yanlış ya da dosya bozuk") from None


def write_backup(kind: str = "manual"):
    """Create a backup file + BackupRun row. Never raises: failures are recorded (class name only)."""
    from .models import BackupRun
    run = BackupRun.objects.create(kind=kind)
    try:
        blob = encrypt(build_payload())
        name = f"todo-{timezone.now():%Y%m%d-%H%M%S}" + ("" if kind != "safety" else "-safety") + ".todobak"
        target_dir = Path(settings.BACKUP_DIR)
        target_dir.mkdir(parents=True, exist_ok=True)
        tmp = target_dir / (name + ".part")
        tmp.write_bytes(blob)
        tmp.replace(target_dir / name)
        run.ok, run.filename, run.size = True, name, len(blob)
    except BackupError as exc:
        run.error = str(exc)[:120]
    except Exception as exc:
        run.error = type(exc).__name__
    run.finished_at = timezone.now()
    run.save()
    return run


def open_payload(path: Path) -> tuple[dict, zipfile.ZipFile]:
    z = zipfile.ZipFile(io.BytesIO(decrypt(path.read_bytes())))
    manifest = json.loads(z.read("manifest.json"))
    if manifest.get("schema") != SCHEMA:
        raise BackupError("Desteklenmeyen yedek sürümü")
    return manifest, z


def summarize(path: Path) -> dict:
    """Dry run: decrypt + parse, count rows per model, change nothing."""
    manifest, z = open_payload(path)
    counts: dict[str, int] = {}
    for obj in json.loads(z.read("data.json")):
        counts[obj["model"]] = counts.get(obj["model"], 0) + 1
    files = [n for n in z.namelist() if n.startswith("files/")]
    return {"manifest": manifest, "counts": counts, "files": len(files)}


def _restorable_models():
    skip = {e.lower() for e in EXCLUDE}
    for m in apps.get_models():
        label = m._meta.label_lower
        if m._meta.app_label in skip or label in skip or m._meta.auto_created:
            continue
        yield m


def restore(path: Path) -> dict:
    """Replace all restorable data with the backup (one transaction; a safety backup is taken first)."""
    summarize(path)  # validates before touching anything
    safety = write_backup("safety")
    if not safety.ok:
        raise BackupError("Geri yüklemeden önce güvenlik yedeği alınamadı: " + safety.error)
    manifest, z = open_payload(path)
    tmp = Path(settings.DATA_DIR) / "restore-data.json"
    tmp.write_bytes(z.read("data.json"))
    try:
        with transaction.atomic():
            with connection.constraint_checks_disabled():
                for model in reversed(list(_restorable_models())):
                    model._base_manager.all()._raw_delete(using="default")
                call_command("loaddata", str(tmp), verbosity=0)
            connection.check_constraints()
    finally:
        tmp.unlink(missing_ok=True)
    ocr = _ocr_dir()
    for name in z.namelist():
        if name.startswith("files/ocr/") and re.fullmatch(r"files/ocr/[0-9a-f]{32}\.(pdf|jpg|png|webp|heic)", name):  # noqa: E501
            ocr.mkdir(parents=True, exist_ok=True)
            (ocr / name.rsplit("/", 1)[1]).write_bytes(z.read(name))
    for folder, pattern in FILE_DIRS.items():
        dest = Path(settings.DATA_DIR) / folder
        for name in z.namelist():
            if re.fullmatch(rf"files/{folder}/{pattern}", name):
                dest.mkdir(parents=True, exist_ok=True)
                (dest / name.rsplit("/", 1)[1]).write_bytes(z.read(name))
    return {"safety": safety.filename}


def list_backups() -> list[Path]:
    d = Path(settings.BACKUP_DIR)
    return sorted((p for p in d.glob("*.todobak") if NAME_RE.match(p.name)), reverse=True) if d.is_dir() else []  # noqa: E501
