"""Make user-data models syncable: uuid (3-step safe backfill) + sync_version."""
from django.db import migrations

from apps.core.migration_utils import sync_operations


class Migration(migrations.Migration):
    atomic = False
    dependencies = [("projects", "0001_initial")]
    operations = sync_operations("projects", ['Project', 'Section'])
