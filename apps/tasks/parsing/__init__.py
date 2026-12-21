"""Quick-add parser (pure python, TR + EN).

    parse("yarın 10:00 müşteriyi ara #satış !1 @ahmet", today)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, time, timedelta

from apps.tasks import recurrence

from . import dates, recur
from .scan import Scanner, normalize


@dataclass
class ParsedTask:
    title: str = ""
    due_date: date | None = None
    due_time: time | None = None
    priority: int = 4
    labels: list[str] = field(default_factory=list)
    project: str | None = None
    recurrence: dict | None = None
    recurrence_text: str = ""


_START = r"(?<![^\s(])"
_END = r"(?=$|[\s,;.!?)])"


def _tokens(sc: Scanner, out: ParsedTask) -> None:
    m = sc.find(rf"""{_START}#["“]([^"”]+)["”]""")
    if m:
        out.project = sc.text[m.start(1):m.end(1)].strip()
        sc.take(m)
    while True:
        m = sc.find(rf"{_START}#([^\s#@!]+){_END}")
        if m is None or out.project:
            break
        out.project = sc.text[m.start(1):m.end(1)].replace("_", " ")
        sc.take(m)
    for m in list(re.finditer(rf"{_START}@([^\s#@!,;]+)", sc.n)):
        if not any(sc.used[m.start():m.end()]):
            name = sc.text[m.start(1):m.end(1)].rstrip(".,;:")
            if name and normalize(name) not in [normalize(x) for x in out.labels]:
                out.labels.append(name)
            sc.take(m)
    m = sc.find(rf"{_START}(?:!|p)([1-4]){_END}")
    if m:
        out.priority = int(m.group(1))
        sc.take(m)


def parse(text: str, today: date) -> ParsedTask:
    sc = Scanner(text or "")
    out = ParsedTask()
    _tokens(sc, out)
    rule, rtext = recur.extract(sc)
    out.recurrence, out.recurrence_text = rule, rtext
    out.due_date = dates.extract_date(sc, today)
    out.due_time = dates.extract_time(sc)
    if rule and out.due_date is None:
        out.due_date = _first_occurrence(rule, today)
    elif out.due_time and out.due_date is None:
        out.due_date = today
    out.title = sc.remainder()
    return out


def _first_occurrence(rule: dict, today: date) -> date:
    if rule.get("weekdays") or rule.get("nth_weekday") or rule.get("business_day") \
            or rule.get("monthday"):
        try:
            return recurrence.next_due(rule, today - timedelta(days=1), today)
        except ValueError:
            return today
    return today
