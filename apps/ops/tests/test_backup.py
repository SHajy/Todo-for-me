import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.ops import backup, health, jobs, selectors, services
from apps.ops.models import BackupRun
from apps.projects import services as projects
from apps.tasks import services as tasks
from apps.tasks.models import Task

pytestmark = pytest.mark.django_db


def test_key_command_prints_and_writes_file(tmp_path, capsys):
    call_command("yedek_anahtar_uret")
    assert "TODO_BACKUP_KEY=" in capsys.readouterr().out
    f = tmp_path / "k.key"
    call_command("yedek_anahtar_uret", "--dosya", str(f))
    assert len(f.read_text()) == 44
    with pytest.raises(CommandError):
        call_command("yedek_anahtar_uret", "--dosya", str(f))   # never overwrite a key


def test_backup_without_key_fails_cleanly(settings, tmp_path):
    settings.BACKUP_KEY, settings.BACKUP_KEY_FILE, settings.BACKUP_DIR = "", "", tmp_path
    run = services.run_backup()
    assert not run.ok and "anahtar" in run.error.lower()


def test_key_from_file(settings, tmp_path, backup_env):
    kf = tmp_path / "key"
    kf.write_text(backup.new_key())
    settings.BACKUP_KEY, settings.BACKUP_KEY_FILE = "", str(kf)
    assert services.run_backup().ok


def test_backup_file_is_encrypted(user, backup_env):
    tasks.create_task(user, title="Çok gizli görev başlığı")
    run = services.run_backup()
    raw = (backup_env.BACKUP_DIR / run.filename).read_bytes()
    assert run.ok and raw.startswith(backup.MAGIC)
    assert b"gizli" not in raw and b"owner" not in raw and b"pbkdf2" not in raw


def test_roundtrip_restore(user, other, backup_env):
    proj = projects.create_project(user, name="İş")
    t = tasks.create_task(user, title="Kalıcı", project_id=proj.pk)
    tasks.delete_task(user, tasks.create_task(user, title="Çöpteki").pk)       # trash must survive too
    run = services.run_backup()
    tasks.update_task(user, t.pk, title="Değişti")
    tasks.create_task(other, title="Sonradan")
    path = backup_env.BACKUP_DIR / run.filename
    res = backup.restore(path)
    assert Task.objects.get(pk=t.pk).title == "Kalıcı"
    assert not Task.all_objects.filter(title="Sonradan").exists()
    assert Task.all_objects.filter(title="Çöpteki", deleted_at__isnull=False).exists()
    assert (backup_env.BACKUP_DIR / res["safety"]).exists()


def test_dry_run_changes_nothing(user, backup_env, capsys):
    t = tasks.create_task(user, title="A")
    run = services.run_backup()
    tasks.update_task(user, t.pk, title="B")
    call_command("yedek_geri_yukle", run.filename)
    out = capsys.readouterr().out
    assert "tasks.task: 1" in out and "Deneme" in out
    assert Task.objects.get(pk=t.pk).title == "B"
    call_command("yedek_geri_yukle", run.filename, "--uygula")
    assert Task.objects.get(pk=t.pk).title == "A"


def test_wrong_key_or_garbage_rejected(user, backup_env, tmp_path):
    run = services.run_backup()
    path = backup_env.BACKUP_DIR / run.filename
    backup_env.BACKUP_KEY = backup.new_key()
    with pytest.raises(backup.BackupError, match="yanlış"):
        backup.summarize(path)
    junk = tmp_path / "x.todobak"
    junk.write_bytes(b"hello")
    with pytest.raises(backup.BackupError):
        backup.summarize(junk)
    with pytest.raises(CommandError):
        call_command("yedek_geri_yukle", str(junk), "--uygula")


def test_restore_failure_rolls_back(user, backup_env):
    tasks.create_task(user, title="A")
    run = services.run_backup()
    tasks.create_task(user, title="Yeni")
    from unittest import mock
    real = backup.call_command

    def flaky(name, *a, **kw):
        if name == "loaddata":
            raise RuntimeError("boom")
        return real(name, *a, **kw)
    with mock.patch("apps.ops.backup.call_command", flaky):
        with pytest.raises(RuntimeError):
            backup.restore(backup_env.BACKUP_DIR / run.filename)
    assert Task.objects.filter(title="Yeni").exists()   # untouched


def test_yedek_al_command(user, backup_env, capsys):
    call_command("yedek_al")
    assert ".todobak" in capsys.readouterr().out and len(backup.list_backups()) == 1


def test_daily_backup_only_if_none_today(user, backup_env):
    assert jobs.daily_backup() == "ok"
    assert jobs.daily_backup() == "skipped"
    assert BackupRun.objects.filter(kind="auto").count() == 1
    BackupRun.objects.update(started_at=timezone.now() - timezone.timedelta(days=2))
    assert jobs.daily_backup() == "ok"


def test_daily_backup_failure_is_recorded_and_retried(backup_env):
    backup_env.BACKUP_KEY = ""
    assert jobs.daily_backup() == "failed"
    assert not selectors.has_successful_backup_today()


def test_retention_keeps_newest(user, backup_env):
    import time
    for i in range(4):
        run = services.run_backup()
        p = backup_env.BACKUP_DIR / run.filename
        new = p.with_name(f"todo-2030010{i}-000000.todobak")
        p.rename(new)
        BackupRun.objects.filter(pk=run.pk).update(filename=new.name)
        time.sleep(0.01)
    assert services.apply_retention() == {"removed": 2}
    assert [p.name for p in backup.list_backups()] == ["todo-20300103-000000.todobak", "todo-20300102-000000.todobak"]  # noqa: E501


def test_retention_logs_to_activity_for_staff(staff, backup_env):
    for i in range(3):
        (backup_env.BACKUP_DIR).mkdir(parents=True, exist_ok=True)
        (backup_env.BACKUP_DIR / f"todo-2030010{i}-000000.todobak").write_bytes(b"x")
    services.apply_retention()
    from apps.activity.models import ActivityEvent
    assert ActivityEvent.objects.filter(user=staff, verb="ops.backup.retention").exists()


def test_health_and_command(user, backup_env, capsys):
    names = {n for n, _s, _d in health.checks()}
    assert {"db", "migrations", "disk", "backup", "queue", "ocr"} <= names
    call_command("saglik")
    assert "db" in capsys.readouterr().out


def test_guncelle_requires_key_or_flag(settings, tmp_path):
    settings.BACKUP_KEY, settings.BACKUP_KEY_FILE = "", ""
    with pytest.raises(CommandError, match="anahtar"):
        call_command("guncelle")


def test_schedules_exist():
    from django_q.models import Schedule
    names = set(Schedule.objects.values_list("name", flat=True))
    assert {"ops-daily-backup", "ops-retention"} <= names
