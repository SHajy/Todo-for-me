from __future__ import annotations

from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.errors import ObjectNotFoundError, ValidationFailedError
from apps.core.scoping import scoped
from apps.tasks import services as task_services

from . import rules, selectors
from .models import DeadlineRule, DeadlineRuleRun, Holiday


# ------------------------------------------------------------ holidays
def add_holiday(user, *, date: date, name: str, kind="holiday", is_estimated=False) -> Holiday:
    name = (name or "").strip()[:200]
    if not name or not isinstance(date, type(timezone.localdate())):
        raise ValidationFailedError("date and name are required")
    if kind not in ("holiday", "workday"):
        raise ValidationFailedError("invalid kind")
    obj, _created = Holiday.objects.update_or_create(
        user=user, date=date, name=name, defaults={"kind": kind, "is_estimated": is_estimated})
    return obj


def delete_holiday(user, holiday_id) -> None:
    n, _ = scoped(Holiday.objects.filter(pk=holiday_id), user).delete()
    if not n:
        raise ObjectNotFoundError("Holiday not found")


def preview_import(user, parsed) -> list[dict]:
    """Annotate parsed rows with status new/duplicate/error (no writes)."""
    have = selectors.holiday_keys(user)
    seen, out = set(), []
    for r in parsed.rows:
        status = "error" if r.error else ("duplicate" if (r.date, r.name) in have | seen else "new")
        if not r.error:
            seen.add((r.date, r.name))
        out.append({"line": r.line, "date": r.date, "name": r.name, "kind": r.kind,
                    "estimated": r.estimated, "error": r.error, "status": status})
    return out


@transaction.atomic
def confirm_import(user, rows: list[dict]) -> dict:
    created = updated = 0
    for r in rows:
        if r.get("status") == "error" or not r.get("date"):
            continue
        _obj, was_created = Holiday.objects.update_or_create(
            user=user, date=r["date"], name=r["name"],
            defaults={"kind": r["kind"], "is_estimated": r["estimated"]})
        created += was_created
        updated += not was_created
    return {"created": created, "updated": updated}


# ------------------------------------------------------------ deadline rules
def _validate_rule(f: dict) -> dict:
    name = (f.get("name") or "").strip()
    if not name:
        raise ValidationFailedError("name is required")
    freq, day, month = f.get("freq", "monthly"), f.get("day", 1), f.get("month")
    if freq not in ("monthly", "yearly", "once"):
        raise ValidationFailedError("invalid freq")
    if day != -1 and not 1 <= day <= 31:
        raise ValidationFailedError("day must be 1..31 or -1")
    if freq != "monthly" and not (month and 1 <= month <= 12):
        raise ValidationFailedError("month is required")
    if freq == "once" and not f.get("year"):
        raise ValidationFailedError("year is required")
    if not 0 <= f.get("days_before", 0) <= 60 or not 1 <= f.get("priority", 3) <= 4:
        raise ValidationFailedError("days_before 0..60, priority 1..4")
    return {**f, "name": name[:200], "month": month if freq != "monthly" else None,
            "year": f.get("year") if freq == "once" else None}


_RULE_FIELDS = {"name", "freq", "day", "month", "year", "shift_if_holiday", "days_before",
                "priority", "enabled"}


def create_rule(user, **fields) -> DeadlineRule:
    if set(fields) - _RULE_FIELDS:
        raise ValidationFailedError("unknown fields")
    return DeadlineRule.objects.create(user=user, **_validate_rule(fields))


def update_rule(user, rule_id, **fields) -> DeadlineRule:
    rule = selectors.get_rule(user, rule_id)
    merged = {k: getattr(rule, k) for k in _RULE_FIELDS} | fields
    for k, v in _validate_rule(merged).items():
        setattr(rule, k, v)
    rule.save()
    return rule


def delete_rule(user, rule_id) -> None:
    selectors.get_rule(user, rule_id).delete()  # soft delete


# ------------------------------------------------------------ generation
def generate_deadline_tasks(user, today: date | None = None) -> list:
    """Create at most one task per (rule, period) whose window [deadline-days_before, deadline] is open."""
    today = today or timezone.localdate()
    cal = selectors.get_calendar(user)
    created = []
    for rule in selectors.list_rules(user).filter(enabled=True):
        for period, dl in rules.candidates(rule.freq, rule.day, rule.month, rule.year, today):
            if rule.shift_if_holiday:
                dl = rules.shift(dl, cal)
            start = dl - timedelta(days=rule.days_before)
            if not start <= today <= dl:
                continue
            if DeadlineRuleRun.objects.filter(rule=rule, period=period).exists():
                continue
            try:
                with transaction.atomic():
                    task = task_services.create_task(
                        user, title=rule.name, due_date=start, deadline=dl, priority=rule.priority)
                    DeadlineRuleRun.objects.create(user=user, rule=rule, period=period, task_id=task.pk)
            except IntegrityError:
                continue
            created.append(task)
    return created


def users_with_rules():
    return DeadlineRule.objects.filter(enabled=True).values_list("user", flat=True).distinct()


