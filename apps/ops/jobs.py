"""django-q2 entry points (schedules created by migration 0002)."""
import logging

from . import selectors, services

log = logging.getLogger(__name__)


def daily_backup() -> str:
    if selectors.has_successful_backup_today():
        return "skipped"
    run = services.run_backup("auto")
    return "ok" if run.ok else "failed"


def retention() -> dict:
    return services.apply_retention()
