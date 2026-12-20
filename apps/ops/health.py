"""Health report used by `saglik` and /sistem/. Each check -> (name, status, detail); status ok|warn|fail."""
import shutil
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from . import backup, selectors


def checks() -> list[tuple[str, str, str]]:
    out = []
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        out.append(("db", "ok", connection.vendor))
    except Exception as exc:
        out.append(("db", "fail", type(exc).__name__))
    try:
        ex = MigrationExecutor(connection)
        pending = len(ex.migration_plan(ex.loader.graph.leaf_nodes()))
        out.append(("migrations", "ok" if not pending else "fail", f"pending={pending}"))
    except Exception as exc:
        out.append(("migrations", "fail", type(exc).__name__))
    usage = shutil.disk_usage(settings.DATA_DIR if settings.DATA_DIR.exists() else settings.BASE_DIR)
    free_mb = usage.free // (1024 * 1024)
    out.append(("disk", "ok" if free_mb > 500 else "warn" if free_mb > 100 else "fail", f"free={free_mb}MB"))
    if not backup.key_configured():
        out.append(("backup", "warn", "key missing"))
    else:
        age = selectors.backup_age()
        status = "ok" if age is not None and age < timedelta(hours=36) else "warn"
        out.append(("backup", status, "never" if age is None else f"age={int(age.total_seconds() // 3600)}h"))
    out.append(("queue", "ok" if selectors.cluster_alive() else "warn", "qcluster running" if selectors.cluster_alive()  # noqa: E501
                else "qcluster not running"))
    from apps.ocr import engine
    out.append(("ocr", "ok" if engine.tesseract_path() else "warn", "tesseract" if engine.tesseract_path() else "missing"))  # noqa: E501
    return out


def healthy(results=None) -> bool:
    return all(s != "fail" for _n, s, _d in (results or checks()))
