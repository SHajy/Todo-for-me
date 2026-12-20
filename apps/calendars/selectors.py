from apps.core.errors import ObjectNotFoundError
from apps.core.scoping import scoped

from .calendar import Calendar
from .models import DeadlineRule, Holiday


def get_calendar(user) -> Calendar:
    rows = list(scoped(Holiday.objects.all(), user).values_list("date", "kind"))
    return Calendar([d for d, k in rows if k == "holiday"], [d for d, k in rows if k == "workday"])


def list_holidays(user, year=None):
    qs = scoped(Holiday.objects.all(), user)
    return qs.filter(date__year=year) if year else qs


def holiday_keys(user) -> set:
    return set(scoped(Holiday.objects.all(), user).values_list("date", "name"))


def list_rules(user):
    return scoped(DeadlineRule.objects.all(), user)


def get_rule(user, rule_id) -> DeadlineRule:
    try:
        return scoped(DeadlineRule.objects.all(), user).get(pk=rule_id)
    except (DeadlineRule.DoesNotExist, ValueError, TypeError):
        raise ObjectNotFoundError("Rule not found") from None
