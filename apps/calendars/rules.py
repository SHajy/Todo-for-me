"""Deadline-rule date math (no database)."""
from __future__ import annotations

import calendar as _cal
from datetime import date, timedelta


def _clamp(y: int, m: int, day: int) -> date:
    last = _cal.monthrange(y, m)[1]
    return date(y, m, last if day == -1 else min(day, last))


def candidates(freq, day, month, year, today: date) -> list[tuple[str, date]]:
    """(period_key, unshifted_deadline) pairs that may be relevant around ``today``."""
    out = []
    if freq == "monthly":
        for k in range(3):
            idx = today.year * 12 + today.month - 1 + k
            y, m = idx // 12, idx % 12 + 1
            out.append((f"{y}-{m:02d}", _clamp(y, m, day)))
    elif freq == "yearly" and month:
        for y in (today.year, today.year + 1):
            out.append((str(y), _clamp(y, month, day)))
    elif freq == "once" and month and year:
        out.append(("once", _clamp(year, month, day)))
    return out


def shift(d: date, cal, limit=14) -> date:
    for _ in range(limit):
        if cal.is_business_day(d):
            return d
        d += timedelta(days=1)
    return d
