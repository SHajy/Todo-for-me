"""Recurrence phrases (TR+EN) -> rule dict."""
from __future__ import annotations

from .lexicon import WD, WEEKDAYS
from .scan import Scanner

B0 = r"(?<![\w])"
B1 = r"(?![\w])"
_UNIT = {"gun": "daily", "hafta": "weekly", "ay": "monthly", "yil": "yearly",
         "day": "daily", "week": "weekly", "month": "monthly", "year": "yearly"}


def _r(freq, **kw):
    return {"freq": freq, "interval": 1, **kw}


def extract(sc: Scanner) -> tuple[dict | None, str]:
    """Consume recurrence phrases. Returns (rule | None, recurrence_text)."""
    rule, texts = None, []
    # order matters: most specific first
    specs = [
        (rf"{B0}her ayin son is gunu{B1}", lambda m: _r("monthly", business_day=-1)),
        (rf"{B0}her ayin ilk is gunu{B1}", lambda m: _r("monthly", business_day=1)),
        (rf"{B0}her ayin son ({WD})(?:si|i)?{B1}", lambda m: _r(
            "monthly", nth_weekday={"n": -1, "weekday": WEEKDAYS[m.group(1)]})),
        (rf"{B0}her ayin (\d{{1,2}})\.?{B1}", lambda m: _r("monthly", monthday=int(m.group(1)))),
        (rf"{B0}her ayin son gunu{B1}", lambda m: _r("monthly", monthday=-1)),
        (rf"{B0}every last ({WD}){B1}", lambda m: _r(
            "monthly", nth_weekday={"n": -1, "weekday": WEEKDAYS[m.group(1)]})),
        (rf"{B0}every last (?:business|work) ?day{B1}", lambda m: _r("monthly", business_day=-1)),
        (rf"{B0}her (\d+) (gun|hafta|ay|yil)(?:de|da|ta|te)? bir{B1}",
         lambda m: _r(_UNIT[m.group(2)], interval=int(m.group(1)))),
        (rf"{B0}every (\d+) (day|week|month|year)s?{B1}",
         lambda m: _r(_UNIT[m.group(2)], interval=int(m.group(1)))),
        (rf"{B0}every other (day|week|month|year){B1}", lambda m: _r(_UNIT[m.group(1)], interval=2)),
        (rf"{B0}(?:her is gunu|hafta ici her gun|every (?:week ?day|business day)){B1}",
         lambda m: _r("weekly", weekdays=[0, 1, 2, 3, 4])),
        (rf"{B0}(?:her|every) ({WD}){B1}", lambda m: _r("weekly", weekdays=[WEEKDAYS[m.group(1)]])),
        (rf"{B0}(?:her gun|every ?day|daily){B1}", lambda m: _r("daily")),
        (rf"{B0}(?:her hafta|every ?week|weekly){B1}", lambda m: _r("weekly")),
        (rf"{B0}(?:her ay|every ?month|monthly){B1}", lambda m: _r("monthly")),
        (rf"{B0}(?:her yil|every ?year|yearly|annually){B1}", lambda m: _r("yearly")),
    ]
    for pat, build in specs:
        if rule is not None:
            break
        m = sc.find(pat)
        if m:
            rule = build(m)
            texts.append(sc.take(m))
    m = sc.find(rf"{B0}(?:tatilleri atla|skip holidays|tatiller haric){B1}")
    if m:
        texts.append(sc.take(m))
        if rule is not None:
            rule["skip_holidays"] = True
    m = sc.find(rf"{B0}(?:tamamlandiktan sonra|after completion){B1}")
    if m:
        texts.append(sc.take(m))
        if rule is not None:
            rule["from_completion"] = True
    return rule, " ".join(t.lower() if t.isupper() else t for t in texts).strip()

