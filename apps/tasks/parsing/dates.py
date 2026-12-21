"""Date / time phrases (TR+EN)."""
from __future__ import annotations

import re
from datetime import date, time, timedelta

from .lexicon import MO, MONTHS, WD, WEEKDAYS
from .scan import Scanner

B0 = r"(?<![\w.:/])"
B1 = r"(?![\w])"


def _next_weekday(today: date, wd: int) -> date:
    return today + timedelta(days=(wd - today.weekday() - 1) % 7 + 1)


def _mk(y: int, m: int, d: int, today: date) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _month_day(today: date, d: int, m: int, y: int | None) -> date | None:
    if y is not None:
        return _mk(y, m, d, today)
    cand = _mk(today.year, m, d, today)
    if cand is not None and cand < today:
        cand = _mk(today.year + 1, m, d, today)
    return cand


def extract_date(sc: Scanner, today: date) -> date | None:
    n_days = rf"{B0}(\d{{1,3}}) (?:gun|day)s? (?:sonra|later){B1}"
    pats = [
        (rf"{B0}(?:haftaya|gelecek hafta|next week|ensuing week) ({WD}){B1}",
         lambda m: today - timedelta(days=today.weekday()) + timedelta(days=7 + WEEKDAYS[m.group(1)])),
        (rf"{B0}next ({WD}){B1}", lambda m: _next_weekday(today, WEEKDAYS[m.group(1)])),
        (rf"{B0}in (\d{{1,3}}) days?{B1}", lambda m: today + timedelta(days=int(m.group(1)))),
        (n_days, lambda m: today + timedelta(days=int(m.group(1)))),
        (rf"{B0}(\d{{1,3}}) (?:hafta|weeks?) (?:sonra|later){B1}",
         lambda m: today + timedelta(weeks=int(m.group(1)))),
        (rf"{B0}in (\d{{1,3}}) weeks?{B1}", lambda m: today + timedelta(weeks=int(m.group(1)))),
        (rf"{B0}(?:obur gun|day after tomorrow){B1}", lambda m: today + timedelta(days=2)),
        (rf"{B0}(?:bugun|today|tonight|bu aksam){B1}", lambda m: today),
        (rf"{B0}(?:yarin|tomorrow|tmrw){B1}", lambda m: today + timedelta(days=1)),
        (rf"{B0}(?:haftaya|gelecek hafta|next week){B1}", lambda m: today + timedelta(days=7)),
        (rf"{B0}(?:bu |this )?({WD}){B1}", lambda m: _next_weekday(today, WEEKDAYS[m.group(1)])),
        (rf"{B0}(\d{{1,2}})(?:\.|st|nd|rd|th)? ({MO})(?: (\d{{4}}))?{B1}",
         lambda m: _month_day(today, int(m.group(1)), MONTHS[m.group(2)],
                              int(m.group(3)) if m.group(3) else None)),
        (rf"{B0}({MO}) (\d{{1,2}})(?:st|nd|rd|th)?(?:,? (\d{{4}}))?{B1}",
         lambda m: _month_day(today, int(m.group(2)), MONTHS[m.group(1)],
                              int(m.group(3)) if m.group(3) else None)),
        (rf"{B0}(\d{{4}})-(\d{{2}})-(\d{{2}}){B1}",
         lambda m: _mk(int(m.group(1)), int(m.group(2)), int(m.group(3)), today)),
        (rf"{B0}(\d{{1,2}})[./](\d{{1,2}})(?:[./](\d{{4}}))?{B1}",
         lambda m: _month_day(today, int(m.group(1)), int(m.group(2)),
                              int(m.group(3)) if m.group(3) else None)),
    ]
    for pat, build in pats:
        for m in re.finditer(pat, sc.n):
            if any(sc.used[m.start():m.end()]):
                continue
            d = build(m)
            if d is not None:
                sc.take(m)
                return d
    return None


_SUF = r"(?:['’]?(?:te|ta|de|da))?"


def _hm(h: str, mi: str | None, ap: str | None) -> time | None:
    hour, minute = int(h), int(mi or 0)
    if ap == "pm" and hour < 12:
        hour += 12
    elif ap == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def extract_time(sc: Scanner) -> time | None:
    pats = [
        rf"{B0}(?:saat|at|@) ?(\d{{1,2}})(?::(\d{{2}}))? ?(am|pm)?{_SUF}{B1}",
        rf"{B0}(\d{{1,2}}):(\d{{2}}){_SUF}()(){B1}",
        rf"{B0}(\d{{1,2}})(?::(\d{{2}}))? ?(am|pm){B1}",
    ]
    for pat in pats:
        for m in re.finditer(pat, sc.n):
            if any(sc.used[m.start():m.end()]):
                continue
            g = m.groups()
            t = _hm(g[0], g[1], g[2] or None)
            if t is not None:
                sc.take(m)
                return t
    return None
