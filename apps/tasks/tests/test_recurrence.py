from datetime import date

import pytest

from apps.tasks.recurrence import next_due, validate_rule


class Cal:
    def __init__(self, *days):
        self.days = set(days)

    def is_holiday(self, d):
        return d in self.days


D = date


def test_daily_basic():
    assert next_due({"freq": "daily"}, D(2026, 3, 1), D(2026, 3, 1)) == D(2026, 3, 2)


def test_daily_interval_late_keeps_rhythm():
    # due 1st, every 3 days, completed on the 8th -> 1,4,7,10 -> 10
    assert next_due({"freq": "daily", "interval": 3}, D(2026, 3, 1), D(2026, 3, 8)) == D(2026, 3, 10)


def test_daily_late_on_rhythm_day_returns_today():
    assert next_due({"freq": "daily", "interval": 3}, D(2026, 3, 1), D(2026, 3, 10)) == D(2026, 3, 10)


def test_weekly_default_weekday_is_prev_weekday():
    assert next_due({"freq": "weekly"}, D(2026, 3, 2), D(2026, 3, 2)) == D(2026, 3, 9)


def test_weekly_multiple_weekdays():
    r = {"freq": "weekly", "weekdays": [0, 3]}
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 2)) == D(2026, 3, 5)
    assert next_due(r, D(2026, 3, 5), D(2026, 3, 5)) == D(2026, 3, 9)


def test_weekly_every_two_weeks():
    r = {"freq": "weekly", "interval": 2, "weekdays": [0]}
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 2)) == D(2026, 3, 16)


def test_weekdays_skip_weekend():
    r = {"freq": "weekly", "weekdays": [0, 1, 2, 3, 4]}
    assert next_due(r, D(2026, 3, 6), D(2026, 3, 6)) == D(2026, 3, 9)


def test_weekly_late_skips_past_rhythm_dates():
    r = {"freq": "weekly", "weekdays": [0]}
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 20)) == D(2026, 3, 23)


def test_monthly_31_clamps_then_recovers():
    r = {"freq": "monthly", "monthday": 31}
    assert next_due(r, D(2026, 1, 31), D(2026, 1, 31)) == D(2026, 2, 28)
    assert next_due(r, D(2026, 2, 28), D(2026, 2, 28)) == D(2026, 3, 31)
    assert next_due(r, D(2026, 3, 31), D(2026, 3, 31)) == D(2026, 4, 30)


def test_monthly_default_day_from_prev_due():
    assert next_due({"freq": "monthly"}, D(2026, 5, 15), D(2026, 5, 15)) == D(2026, 6, 15)


def test_monthly_leap_year_29():
    r = {"freq": "monthly", "monthday": 29}
    assert next_due(r, D(2028, 1, 29), D(2028, 1, 29)) == D(2028, 2, 29)
    assert next_due(r, D(2027, 1, 29), D(2027, 1, 29)) == D(2027, 2, 28)


def test_monthly_interval_crosses_year():
    r = {"freq": "monthly", "interval": 3}
    assert next_due(r, D(2026, 11, 10), D(2026, 11, 10)) == D(2027, 2, 10)


def test_monthly_last_day():
    r = {"freq": "monthly", "monthday": -1}
    assert next_due(r, D(2026, 1, 31), D(2026, 1, 31)) == D(2026, 2, 28)


def test_yearly_feb29_only_in_leap_years():
    r = {"freq": "yearly"}
    assert next_due(r, D(2024, 2, 29), D(2024, 2, 29)) == D(2028, 2, 29)


def test_yearly_regular():
    assert next_due({"freq": "yearly"}, D(2026, 6, 1), D(2026, 6, 1)) == D(2027, 6, 1)


def test_last_friday_of_month():
    r = {"freq": "monthly", "nth_weekday": {"n": -1, "weekday": 4}}
    assert next_due(r, D(2026, 1, 30), D(2026, 1, 30)) == D(2026, 2, 27)


def test_last_friday_same_month_ahead():
    r = {"freq": "monthly", "nth_weekday": {"n": -1, "weekday": 4}}
    assert next_due(r, D(2026, 1, 2), D(2026, 1, 2)) == D(2026, 1, 30)


def test_second_tuesday():
    r = {"freq": "monthly", "nth_weekday": {"n": 2, "weekday": 1}}
    assert next_due(r, D(2026, 3, 10), D(2026, 3, 10)) == D(2026, 4, 14)


def test_last_business_day():
    r = {"freq": "monthly", "business_day": -1}
    assert next_due(r, D(2026, 1, 30), D(2026, 1, 30)) == D(2026, 2, 27)
    assert next_due(r, D(2026, 2, 27), D(2026, 2, 27)) == D(2026, 3, 31)


def test_last_business_day_respects_calendar():
    r = {"freq": "monthly", "business_day": -1}
    cal = Cal(D(2026, 2, 27))
    assert next_due(r, D(2026, 1, 30), D(2026, 1, 30), cal) == D(2026, 2, 26)


def test_first_business_day():
    r = {"freq": "monthly", "business_day": 1}
    assert next_due(r, D(2026, 2, 2), D(2026, 2, 2)) == D(2026, 3, 2)
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 2)) == D(2026, 4, 1)


def test_from_completion_daily():
    r = {"freq": "daily", "interval": 3, "from_completion": True}
    assert next_due(r, D(2026, 3, 1), D(2026, 3, 8)) == D(2026, 3, 11)


def test_from_completion_weekly_default():
    r = {"freq": "weekly", "from_completion": True}
    assert next_due(r, D(2026, 3, 1), D(2026, 3, 8)) == D(2026, 3, 15)


def test_from_completion_monthly():
    r = {"freq": "monthly", "from_completion": True}
    assert next_due(r, D(2026, 1, 1), D(2026, 3, 8)) == D(2026, 4, 8)


def test_skip_holidays():
    cal = Cal(D(2026, 3, 3))
    r = {"freq": "daily", "skip_holidays": True}
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 2), cal) == D(2026, 3, 4)


def test_skip_holidays_without_calendar_is_noop():
    r = {"freq": "daily", "skip_holidays": True}
    assert next_due(r, D(2026, 3, 2), D(2026, 3, 2)) == D(2026, 3, 3)


def test_very_late_completion_is_fast_and_correct():
    r = {"freq": "daily", "interval": 7}
    assert next_due(r, D(2000, 1, 1), D(2026, 3, 1)) >= D(2026, 3, 1)
    assert (next_due(r, D(2000, 1, 1), D(2026, 3, 1)) - D(2000, 1, 1)).days % 7 == 0


def test_not_in_past_even_when_far_late_monthly():
    r = {"freq": "monthly", "monthday": 15}
    assert next_due(r, D(2020, 1, 15), D(2026, 3, 20)) == D(2026, 4, 15)


@pytest.mark.parametrize("bad", [{}, {"freq": "x"}, {"freq": "daily", "interval": 0},
                                 {"freq": "weekly", "weekdays": [7]},
                                 {"freq": "monthly", "nth_weekday": {"n": 9, "weekday": 1}}])
def test_invalid_rules(bad):
    with pytest.raises(ValueError):
        validate_rule(bad)
