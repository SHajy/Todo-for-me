"""Pure calendar object handed to the recurrence engine and the rule generator."""
from __future__ import annotations

from datetime import date


class Calendar:
    def __init__(self, holidays=(), workdays=()):
        self.holidays = frozenset(holidays)
        self.workdays = frozenset(workdays)

    def is_holiday(self, d: date) -> bool:
        """Official non-working date (weekends are not holidays; the engine handles them)."""
        return d in self.holidays and d not in self.workdays

    def is_business_day(self, d: date) -> bool:
        if d in self.workdays:
            return True
        return d.weekday() < 5 and d not in self.holidays
