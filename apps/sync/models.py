import socket
import uuid

from django.conf import settings
from django.db import models, transaction
from django.db.models import F

from apps.core.models import SyncedModel, UserOwnedModel


class Device(models.Model):
    """This installation (single row). ``counter`` is the per-device logical clock (sync_version)."""
    device_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(max_length=80, blank=True)
    counter = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    @classmethod
    def get(cls) -> "Device":
        dev = cls.objects.order_by("pk").first()
        if dev is None:
            dev = cls.objects.create(name=socket.gethostname()[:80])
        return dev

    @classmethod
    def next_version(cls) -> int:
        dev = cls.get()
        with transaction.atomic():
            cls.objects.filter(pk=dev.pk).update(counter=F("counter") + 1)
            return cls.objects.values_list("counter", flat=True).get(pk=dev.pk)


class Peer(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    name = models.CharField(max_length=80)
    base_url = models.CharField(max_length=300, blank=True)        # blank = peer cannot be dialed (phone)
    device_id = models.UUIDField(unique=True)
    shared_key = models.CharField(max_length=64, editable=False)   # hex HMAC key, never sent after pairing
    last_pulled_version = models.JSONField(default=dict)           # {remote device_id: cursor}
    last_pushed_version = models.PositiveBigIntegerField(default=0)  # our counter already delivered
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    clock_skew_s = models.IntegerField(null=True, blank=True)       # peer clock minus ours, seconds
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]


class PairingOffer(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    offer_id = models.UUIDField(default=uuid.uuid4, unique=True)
    secret = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    failures = models.PositiveSmallIntegerField(default=0)


class SyncMeta(models.Model):
    """Per-record merge state: per-field clocks + last known wire values (also tombstones)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    model = models.CharField(max_length=60)
    uuid = models.UUIDField()
    field_times = models.JSONField(default=dict)
    origins = models.JSONField(default=dict)
    snapshot = models.JSONField(default=dict)
    source = models.CharField(max_length=36, blank=True)     # peer device the state came from (echo guard)
    tombstone_at = models.CharField(max_length=32, blank=True)  # hard-deleted record
    tombstone_origin = models.CharField(max_length=36, blank=True)
    sync_version = models.PositiveBigIntegerField(default=0, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["model", "uuid"], name="uniq_sync_meta")]
        indexes = [models.Index(fields=["user", "sync_version"])]


class SyncPending(models.Model):
    """Incoming record waiting for a referenced record that has not arrived yet."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    model = models.CharField(max_length=60)
    uuid = models.UUIDField()
    payload = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["model", "uuid"], name="uniq_sync_pending")]


class SyncAlias(models.Model):
    """Two devices created the same natural-key record independently: alias -> surviving uuid."""
    model = models.CharField(max_length=60)
    alias = models.UUIDField()
    uuid = models.UUIDField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["model", "alias"], name="uniq_sync_alias")]


class SyncBlob(SyncedModel, UserOwnedModel):
    """Registry of binary files (audio, attachments) keyed by sha256. Bytes live on disk, not on the wire."""
    SYNC_EXCLUDE = ("present",)

    sha256 = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField(default=0)
    content_type = models.CharField(max_length=120, blank=True)
    name = models.CharField(max_length=200, blank=True)
    present = models.BooleanField(default=False)   # bytes available on THIS device

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "sha256"], name="uniq_blob_user_sha")]
