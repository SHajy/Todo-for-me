import datetime

from django.db import migrations

JOBS = [("ops-daily-backup", "apps.ops.jobs.daily_backup", 3, 10),
        ("ops-retention", "apps.ops.jobs.retention", 3, 40)]


def add(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    from django.utils import timezone
    now = timezone.now()
    for name, func, hour, minute in JOBS:
        nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if nxt <= now:
            nxt += datetime.timedelta(days=1)
        Schedule.objects.get_or_create(name=name, defaults={
            "func": func, "schedule_type": "D", "repeats": -1, "next_run": nxt})


def remove(apps, schema_editor):
    apps.get_model("django_q", "Schedule").objects.filter(name__in=[j[0] for j in JOBS]).delete()


class Migration(migrations.Migration):
    dependencies = [("ops", "0001_initial"), ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more")]  # noqa: E501
    operations = [migrations.RunPython(add, remove)]
