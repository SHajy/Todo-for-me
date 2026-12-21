"""Safe 3-step uuid rollout for models that become SyncedModel (use inside a migration).

1. add ``uuid`` nullable (+ ``sync_version``)  2. backfill UNIQUE uuids per row  3. make it unique, non-null.
Use with ``atomic = False`` so schema and data steps do not share one transaction (PostgreSQL).
"""
import uuid

from django.db import migrations, models


def make_backfill(app_label: str, model_name: str):
    def run(apps, schema_editor):
        model = apps.get_model(app_label, model_name)
        batch = []
        for obj in model.objects.filter(uuid__isnull=True).only("pk").iterator():
            obj.uuid = uuid.uuid4()
            batch.append(obj)
            if len(batch) >= 500:
                model.objects.bulk_update(batch, ["uuid"])
                batch = []
        if batch:
            model.objects.bulk_update(batch, ["uuid"])
    return run


def sync_operations(app_label: str, model_names: list[str]) -> list:
    ops: list = []
    for name in model_names:
        low = name.lower()
        ops += [
            migrations.AddField(model_name=low, name="sync_version", field=models.PositiveBigIntegerField(
                db_index=True, default=0)),
            migrations.AddField(model_name=low, name="uuid", field=models.UUIDField(
                editable=False, null=True)),
        ]
    for name in model_names:
        ops.append(migrations.RunPython(make_backfill(app_label, name), migrations.RunPython.noop))
    for name in model_names:
        ops.append(migrations.AlterField(model_name=name.lower(), name="uuid", field=models.UUIDField(
            db_index=True, default=uuid.uuid4, editable=False, unique=True)))
    return ops
