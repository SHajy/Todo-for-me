"""Pure recurrence engine (no Django). See next_due()."""
from __future__ import annotations

import calendar as _cal
from collections.abc import Iterator
from datetime import date, timedelta

FREQS = ("daily", "weekly", "monthly", "yearly")
_MAX_ITER = 6000


def validate_rule(rule: dict) -> dict:
    """Return a normalised copy or raise ValueError."""
    if not isinstance(rule, dict) or rule.get("freq") not in FREQS:
        raise ValueError("freq must be one of " + ", ".join(FREQS))
    out = dict(rule)
    iv = out.get("interval", 1)
    if not isinstance(iv, int) or isinstance(iv, bool) or not 1 <= iv <= 1000:
        raise ValueError("interval must be an integer 1..1000")
    out["interval"] = iv
    wds = out.get("weekdays")
    if wds is not None:
        if not isinstance(wds, list) or not wds or any(
                not isinstance(w, int) or not 0 <= w <= 6 for w in wds):
            raise ValueError("weekdays must be a list of 0..6 (Mon=0)")
        out["weekdays"] = sorted(set(wds))
    md = out.get("monthday")
    if md is not None and (not isinstance(md, int) or md == 0 or not -1 <= md <= 31):
        raise ValueError("monthday must be 1..31 or -1")
    nw = out.get("nth_weekday")
    if nw is not None and (not isinstance(nw, dict) or nw.get("n") not in (-1, 1, 2, 3, 4, 5)
                           or nw.get("weekday") not in range(7)):
        raise ValueError("nth_weekday needs n in -1,1..5 and weekday 0..6")
    bd = out.get("business_day")
    if bd is not None and (not isinstance(bd, int) or bd == 0 or not -1 <= bd <= 23):
        raise ValueError("business_day must be -1 or 1..23")
    return out


def _is_business(d: date, cal) -> bool:
    return d.weekday() < 5 and not (cal is not None and cal.is_holiday(d))


def _month_days(y: int, m: int) -> int:
    return _cal.monthrange(y, m)[1]


def _ym(base: date, k: int) -> tuple[int, int]:
    idx = base.year * 12 + base.month - 1 + k
    return idx // 12, idx % 12 + 1


def _nth_weekday(y: int, m: int, n: int, wd: int) -> date:
    last = _month_days(y, m)
    if n in (-1, 5):
        d = date(y, m, last)
        d -= timedelta(days=(d.weekday() - wd) % 7)
        if n == 5 and d.day <= 28:
            d = date(y, m, last)  # no 5th occurrence: fall back to last
            d -= timedelta(days=(d.weekday() - wd) % 7)
        return d
    first = date(y, m, 1)
    return first + timedelta(days=(wd - first.weekday()) % 7 + 7 * (n - 1))


def _business_day(y: int, m: int, n: int, cal) -> date:
    days = [date(y, m, d) for d in range(1, _month_days(y, m) + 1)]
    days = [d for d in days if _is_business(d, cal)]
    if not days:  # pathological calendar
        return date(y, m, _month_days(y, m))
    return days[-1] if n == -1 else days[min(n, len(days)) - 1]


def _daily(rule, anchor, floor) -> Iterator[date]:
    iv = rule["interval"]
    k = max(1, (floor - anchor).days // iv - 1)
    while True:
        yield anchor + timedelta(days=k * iv)
        k += 1


def _weekly(rule, anchor, floor) -> Iterator[date]:
    iv = rule["interval"]
    wds = rule.get("weekdays") or [anchor.weekday()]
    monday = anchor - timedelta(days=anchor.weekday())
    k = max(0, (floor - monday).days // (7 * iv) - 1)
    while True:
        week = monday + timedelta(weeks=k * iv)
        for wd in wds:
            d = week + timedelta(days=wd)
            if d > anchor:
                yield d
        k += 1


def _monthly(rule, anchor, floor, cal) -> Iterator[date]:
    iv = rule["interval"]
    k = max(0, ((floor.year - anchor.year) * 12 + floor.month - anchor.month) // iv - 1)
    while True:
        y, m = _ym(anchor, k * iv)
        if rule.get("nth_weekday"):
            nw = rule["nth_weekday"]
            d = _nth_weekday(y, m, nw["n"], nw["weekday"])
        elif rule.get("business_day"):
            d = _business_day(y, m, rule["business_day"], cal)
        else:
            md = rule.get("monthday") or anchor.day
            last = _month_days(y, m)
            d = date(y, m, last if md == -1 else min(md, last))
        if d > anchor:
            yield d
        k += 1


def _yearly(rule, anchor, floor) -> Iterator[date]:
    iv = rule["interval"]
    k = 1
    while True:
        try:
            d = date(anchor.year + k * iv, anchor.month, anchor.day)
        except ValueError:  # Feb 29 in a non-leap year: skip
            k += 1
            continue
        yield d
        k += 1


def next_due(rule: dict, prev_due: date, today: date, calendar=None) -> date:
    """First rhythm date after ``prev_due`` that is not before ``today``.

    The rhythm stays tied to ``prev_due`` (late completion keeps the rhythm).
    With ``from_completion`` the rhythm restarts from ``today`` instead.
    ``calendar`` is any object with ``is_holiday(date) -> bool``; it is used
    for ``business_day`` and ``skip_holidays``.
    """
    rule = validate_rule(rule)
    from_completion = bool(rule.get("from_completion"))
    anchor = today if from_completion else prev_due
    floor = today
    freq = rule["freq"]
    gen = {"daily": lambda: _daily(rule, anchor, floor),
           "weekly": lambda: _weekly(rule, anchor, floor),
           "monthly": lambda: _monthly(rule, anchor, floor, calendar),
           "yearly": lambda: _yearly(rule, anchor, floor)}[freq]()
    for i, d in enumerate(gen):
        if i > _MAX_ITER:
            break
        if not from_completion and d < today:
            continue
        if rule.get("skip_holidays") and calendar is not None and calendar.is_holiday(d):
            continue
        return d
    raise ValueError("could not compute next date")
