import logging
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model

from . import backup
from .models import BackupRun

log = logging.getLogger(__name__)


def run_backup(kind: str = "manual") -> BackupRun:
    run = backup.write_backup(kind)
    if not run.ok:
        log.warning("backup failed: %s", run.error)
    return run


def _log_activity(verb: str, data: dict) -> None:
    """Write to the activity log when apps.activity exists (built by another team)."""
    try:
        from apps.activity import services as activity
    except Exception:
        return
    for user in get_user_model().objects.filter(is_staff=True, is_active=True):
        activity.log_event(user, verb, None, data)


def apply_retention() -> dict:
    """Keep the newest BACKUP_KEEP regular backups; safety backups are kept for 5."""
    removed = []
    for prefix_safety, keep in ((False, settings.BACKUP_KEEP), (True, 5)):
        files = [p for p in backup.list_backups() if p.name.endswith("-safety.todobak") == prefix_safety]
        for old in files[keep:]:
            try:
                Path(old).unlink()
                removed.append(old.name)
            except OSError:
                pass
    BackupRun.objects.filter(filename__in=removed).update(filename="")
    if removed:
        _log_activity("ops.backup.retention", {"removed": len(removed)})
    return {"removed": len(removed)}


def verify_activity_chain(user):
    """None when apps.activity is absent, else the list of broken event ids."""
    try:
        from apps.activity import services as activity
    except Exception:
        return None
    return activity.verify_chain(user)


# ---- import / export -------------------------------------------------------------------
def import_rows(user, rows: list[dict], *, fmt: str, project_name: str = "") -> list[int]:
    """Apply a previewed import. Logged as ONE activity event so the whole import can be undone."""
    from . import dataimport
    ids = dataimport.apply(user, rows, project_name)
    if ids:
        try:
            from apps.activity import services as activity
            activity.log_event(user, "ops.import", None, {"format": fmt, "task_ids": ids, "count": len(ids)})
        except Exception:
            log.warning("import not logged to activity")
    return ids


def undo_import(user, event) -> None:
    from apps.core.errors import CoreError
    from apps.tasks import services as tasks
    for task_id in (event.data or {}).get("task_ids", []):
        try:
            tasks.delete_task(user, task_id)
        except CoreError:
            pass
