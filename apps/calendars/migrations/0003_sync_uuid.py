"""Make user-data models syncable: uuid (3-step safe backfill) + sync_version."""
from django.db import migrations

from apps.core.migration_utils import sync_operations


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("calendars", "0002_schedule")]
    operations = sync_operations("calendars", ['Holiday', 'DeadlineRule'])
