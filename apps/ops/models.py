from django.db import models


class BackupRun(models.Model):
    """Installation-level (like SiteConfiguration): backups cover the whole database."""
    KINDS = [("auto", "auto"), ("manual", "manual"), ("safety", "safety")]
    kind = models.CharField(max_length=8, choices=KINDS, default="manual")
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    filename = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    error = models.CharField(max_length=120, blank=True)   # exception class / short reason only

    class Meta:
        ordering = ["-id"]
