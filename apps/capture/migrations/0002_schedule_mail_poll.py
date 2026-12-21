from django.db import migrations

NAME = "capture-mail-poll"


def add(apps, schema_editor):
    Schedule = apps.get_model("django_q", "Schedule")
    Schedule.objects.get_or_create(name=NAME, defaults={
        "func": "apps.capture.jobs.poll_mail", "schedule_type": "I", "minutes": 5, "repeats": -1})


def remove(apps, schema_editor):
    apps.get_model("django_q", "Schedule").objects.filter(name=NAME).delete()


class Migration(migrations.Migration):
    dependencies = [("capture", "0001_initial"), ("django_q", "0019_alter_task_options_alter_ormq_key_alter_ormq_lock_and_more")]  # noqa: E501
    operations = [migrations.RunPython(add, remove)]
