from datetime import date, time

import pytest

from apps.tasks.parsing import parse

TODAY = date(2026, 3, 4)  # Wednesday


def p(text):
    return parse(text, TODAY)


def test_full_example():
    r = p("yarın 10:00 müşteriyi ara #satış !1 @ahmet")
    assert r.title == "müşteriyi ara"
    assert r.due_date == date(2026, 3, 5) and r.due_time == time(10, 0)
    assert r.project == "satış" and r.priority == 1 and r.labels == ["ahmet"]


def test_plain_title():
    r = p("süt al")
    assert (r.title, r.due_date, r.due_time, r.priority, r.labels, r.project) == \
        ("süt al", None, None, 4, [], None)


def test_bugun():
    assert p("rapor yaz bugün").due_date == TODAY


def test_yarin_dotless_i():
    r = p("YARIN doktor")
    assert r.due_date == date(2026, 3, 5) and r.title == "doktor"


def test_yarin_ascii():
    assert p("yarin doktor").due_date == date(2026, 3, 5)


def test_obur_gun():
    assert p("öbür gün toplantı").due_date == date(2026, 3, 6)


def test_haftaya():
    r = p("haftaya rapor")
    assert r.due_date == date(2026, 3, 11) and r.title == "rapor"


def test_haftaya_weekday():
    assert p("haftaya cuma rapor").due_date == date(2026, 3, 13)


def test_weekday_next_occurrence():
    assert p("pazartesi toplantı").due_date == date(2026, 3, 9)


def test_weekday_same_day_means_next_week():
    assert p("çarşamba spor").due_date == date(2026, 3, 11)


def test_weekday_ascii_carsamba():
    assert p("carsamba spor").due_date == date(2026, 3, 11)


def test_pazar_vs_pazartesi():
    assert p("pazar gezi").due_date == date(2026, 3, 8)
    assert p("pazartesi gezi").due_date == date(2026, 3, 9)


def test_bu_cuma():
    r = p("bu cuma rapor")
    assert r.due_date == date(2026, 3, 6) and r.title == "rapor"


def test_day_month_turkish():
    r = p("15 kasım fatura öde")
    assert r.due_date == date(2026, 11, 15) and r.title == "fatura öde"


def test_day_month_past_rolls_to_next_year():
    assert p("1 şubat vergi").due_date == date(2027, 2, 1)


def test_month_ascii_subat():
    assert p("10 subat vergi").due_date == date(2027, 2, 10)


def test_day_month_year():
    assert p("3 mart 2027 sınav").due_date == date(2027, 3, 3)


def test_invalid_date_not_consumed():
    r = p("31 şubat toplantı")
    assert r.due_date is None and "31" in r.title


def test_time_saat():
    r = p("saat 14 toplantı")
    assert r.due_time == time(14, 0) and r.title == "toplantı" and r.due_date == TODAY


def test_time_saat_suffix():
    r = p("yarın saat 9'da koşu")
    assert r.due_time == time(9, 0) and r.title == "koşu"


def test_time_colon():
    r = p("toplantı 14:30")
    assert r.due_time == time(14, 30) and r.title == "toplantı"


def test_bare_number_not_time():
    r = p("3 elma al")
    assert r.title == "3 elma al" and r.due_time is None and r.due_date is None


def test_bare_number_with_date():
    r = p("yarın 3 elma al")
    assert r.title == "3 elma al" and r.due_time is None


def test_invalid_time_ignored():
    assert p("saat 25 gel").due_time is None


def test_priority_bang():
    r = p("rapor !2")
    assert r.priority == 2 and r.title == "rapor"


def test_priority_p():
    assert p("p1 rapor").priority == 1


def test_priority_p_inside_word_ignored():
    assert p("ap1 test").priority == 4


def test_multiple_labels():
    r = p("rapor @iş @acil")
    assert r.labels == ["iş", "acil"] and r.title == "rapor"


def test_label_dedup_case_insensitive():
    assert p("x @iş @İş").labels == ["iş"]


def test_project_quoted():
    r = p('rapor #"Ana Proje" yarın')
    assert r.project == "Ana Proje" and r.title == "rapor"


def test_project_simple():
    assert p("rapor #ev").project == "ev"


def test_email_at_not_label():
    r = p("mail ahmet@x.com")
    assert r.labels == [] and "ahmet@x.com" in r.title


def test_hash_inside_word_not_project():
    assert p("c#sharp öğren").project is None


def test_her_gun():
    r = p("her gün su iç")
    assert r.recurrence["freq"] == "daily" and r.due_date == TODAY and r.title == "su iç"
    assert r.recurrence_text == "her gün"


def test_her_hafta():
    assert p("her hafta rapor").recurrence["freq"] == "weekly"


def test_her_pazartesi():
    r = p("her pazartesi toplantı")
    assert r.recurrence == {"freq": "weekly", "interval": 1, "weekdays": [0]}
    assert r.due_date == date(2026, 3, 9) and r.title == "toplantı"


def test_her_ay():
    assert p("her ay kira").recurrence["freq"] == "monthly"


def test_her_is_gunu():
    r = p("her iş günü rapor")
    assert r.recurrence["weekdays"] == [0, 1, 2, 3, 4] and r.title == "rapor"


def test_her_3_gunde_bir():
    r = p("her 3 günde bir ilaç")
    assert r.recurrence["freq"] == "daily" and r.recurrence["interval"] == 3
    assert r.title == "ilaç"


def test_her_ayin_son_cumasi():
    r = p("her ayın son cuması rapor")
    assert r.recurrence["nth_weekday"] == {"n": -1, "weekday": 4}
    assert r.due_date == date(2026, 3, 27)


def test_her_ayin_son_is_gunu():
    r = p("her ayın son iş günü fatura")
    assert r.recurrence["business_day"] == -1 and r.due_date == date(2026, 3, 31)


def test_tatilleri_atla():
    r = p("her gün spor tatilleri atla")
    assert r.recurrence["skip_holidays"] is True and r.title == "spor"


def test_recurrence_with_explicit_date():
    r = p("her hafta rapor yarın")
    assert r.recurrence["freq"] == "weekly" and r.due_date == date(2026, 3, 5)


def test_recurrence_with_time():
    r = p("her gün 08:00 ilaç")
    assert r.due_time == time(8, 0) and r.recurrence["freq"] == "daily"


def test_en_tomorrow():
    r = p("call mom tomorrow")
    assert r.due_date == date(2026, 3, 5) and r.title == "call mom"


def test_en_today_at():
    r = p("lunch today at 12:30")
    assert r.due_date == TODAY and r.due_time == time(12, 30) and r.title == "lunch"


def test_en_pm():
    assert p("gym tomorrow 6pm").due_time == time(18, 0)


def test_en_weekday():
    assert p("review friday").due_date == date(2026, 3, 6)


def test_en_month_day():
    assert p("tax march 20").due_date == date(2026, 3, 20)


def test_en_next_week():
    assert p("plan next week").due_date == date(2026, 3, 11)


def test_en_every_day():
    r = p("every day stretch")
    assert r.recurrence["freq"] == "daily" and r.title == "stretch"


def test_en_every_weekday():
    assert p("every weekday standup").recurrence["weekdays"] == [0, 1, 2, 3, 4]


def test_en_every_last_friday():
    r = p("every last friday report")
    assert r.recurrence["nth_weekday"] == {"n": -1, "weekday": 4}


def test_en_every_monday():
    assert p("every monday sync").recurrence["weekdays"] == [0]


def test_en_every_2_weeks():
    r = p("every 2 weeks clean")
    assert r.recurrence["freq"] == "weekly" and r.recurrence["interval"] == 2


def test_in_n_days():
    assert p("in 3 days renew").due_date == date(2026, 3, 7)


def test_n_gun_sonra():
    assert p("5 gün sonra ara").due_date == date(2026, 3, 9)


def test_empty_and_only_tokens():
    assert p("").title == ""
    assert p("yarın !1 @x").title == ""


def test_whitespace_collapsed():
    assert p("  rapor   yaz  ").title == "rapor yaz"


def test_title_preserves_original_case_and_chars():
    assert p("İSTANBUL Çay yarın").title == "İSTANBUL Çay"


@pytest.mark.parametrize("text,exp", [
    ("YARIN ARA", date(2026, 3, 5)), ("Bugün ARA", TODAY), ("SALI ara", date(2026, 3, 10)),
    ("PERŞEMBE ara", date(2026, 3, 5)),
])
def test_case_insensitive(text, exp):
    assert p(text).due_date == exp
