from django.db import models

from apps.core.models import SoftDeleteModel, SyncedModel, UserOwnedModel


class Holiday(SyncedModel, UserOwnedModel):
    KINDS = [("holiday", "Tatil"), ("workday", "Çalışma günü")]

    date = models.DateField(db_index=True)
    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=8, choices=KINDS, default="holiday")
    is_estimated = models.BooleanField(default=False)  # date still to be confirmed

    class Meta:
        ordering = ["date", "id"]
        constraints = [models.UniqueConstraint(fields=["user", "date", "name"], name="uniq_holiday")]


class DeadlineRule(SoftDeleteModel, SyncedModel, UserOwnedModel):
    FREQS = [("monthly", "Aylık"), ("yearly", "Yıllık"), ("once", "Bir kez")]

    name = models.CharField(max_length=200)
    freq = models.CharField(max_length=8, choices=FREQS, default="monthly")
    day = models.SmallIntegerField(default=1)             # 1..31, -1 = last day of month
    month = models.PositiveSmallIntegerField(null=True, blank=True)  # yearly/once
    year = models.PositiveSmallIntegerField(null=True, blank=True)   # once
    shift_if_holiday = models.BooleanField(default=True)  # move to the next business day
    days_before = models.PositiveSmallIntegerField(default=0)  # task appears this many days ahead
    priority = models.PositiveSmallIntegerField(default=3)
    enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]


class DeadlineRuleRun(UserOwnedModel):
    """Dedupe: one generated task per (rule, period)."""
    rule = models.ForeignKey(DeadlineRule, on_delete=models.CASCADE, related_name="runs")
    period = models.CharField(max_length=20)
    task = models.ForeignKey("tasks.Task", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rule", "period"], name="uniq_rule_period")]
