from datetime import timedelta

from django.utils import timezone

from .models import BackupRun


def last_backup() -> BackupRun | None:
    return BackupRun.objects.filter(ok=True).exclude(kind="safety").first()


def recent_runs(n=10):
    return BackupRun.objects.all()[:n]


def has_successful_backup_today() -> bool:
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return BackupRun.objects.filter(ok=True, kind__in=["auto", "manual"], started_at__gte=start).exists()


def backup_age() -> timedelta | None:
    last = last_backup()
    return timezone.now() - last.finished_at if last and last.finished_at else None


def schedules():
    from django_q.models import Schedule
    return Schedule.objects.filter(name__regex=r"^(capture|ocr|ops|reminders|calendars|activity)").order_by("name")  # noqa: E501


def recent_job_results(n=10):
    from django_q.models import Failure, Success
    return {"success": list(Success.objects.all()[:n]), "failure": list(Failure.objects.all()[:n])}


def cluster_alive() -> bool:
    try:
        from django_q.monitor import Stat
        return any(s.status in ("Idle", "Working") for s in Stat.get_all())
    except Exception:
        return False
