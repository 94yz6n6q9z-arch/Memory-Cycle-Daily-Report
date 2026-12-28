"""Weekly report: which days a report covers, and when one is due."""
from datetime import date, datetime, timedelta, timezone

import pytest

from src.weekly import period as p


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def test_first_start_after_friday_close_builds_the_week():
    assert p.due(at("2026-12-25T21:59"), "weekly", {}) is None
    week = p.due(at("2026-12-25T22:00"), "weekly", {})
    assert (week.after, week.end, week.key) == (date(2026, 12, 18), date(2026, 12, 25), "2026-12-25")


@pytest.mark.parametrize("late", ["2026-12-26T09:00", "2026-12-27T15:00", "2026-12-28T23:59"])
def test_a_late_start_still_reports_the_same_week(late):
    assert p.due(at(late), "weekly", {}).key == "2026-12-25"


def test_after_monday_the_week_is_given_up_and_the_next_report_covers_both():
    assert p.due(at("2026-12-29T00:00"), "weekly", {}) is None
    both = p.due(at("2027-01-01T22:00"), "weekly", ["2026-12-11", "2026-12-18"])
    assert (both.after, both.end, both.missed) == (date(2026, 12, 18), date(2027, 1, 1), 1)


def test_a_report_is_never_built_twice():
    sent = ["2026-12-18", "2026-12-25"]
    assert p.due(at("2026-12-26T09:00"), "weekly", sent) is None
    again = p.latest(at("2026-12-26T09:00"), "weekly", sent)            # for a start by hand
    assert (again.after, again.end) == (date(2026, 12, 18), date(2026, 12, 25))


def test_after_a_time_in_daily_mode_the_first_week_is_a_normal_one():
    assert p.latest(at("2027-04-10T09:00"), "weekly", ["2027-01-15"]).after == date(2027, 4, 2)
    assert p.latest(at("2027-02-13T09:00"), "weekly", ["2027-01-15"]).after == date(2027, 1, 15)


def test_opening_hours():
    week = p.Period(date(2027, 1, 1), date(2027, 1, 8))
    assert (week.opens, week.closes) == (at("2027-01-08T22:00"), at("2027-01-12T00:00"))
    day = p.Period(date(2027, 1, 7), date(2027, 1, 8), p.DAILY)
    assert (day.opens, day.closes) == (at("2027-01-09T04:00"), at("2027-01-10T04:00"))


def test_every_week_has_exactly_one_window():
    now, windows = at("2026-07-01T00:00"), {}
    while now < at("2027-07-01T00:00"):
        week = p.due(now, "weekly", {})
        if week:
            windows.setdefault(week.key, []).append(now)
        now += timedelta(hours=1)
    fridays = sorted(date.fromisoformat(k) for k in windows)
    assert len(fridays) == 52
    assert all(b - a == timedelta(days=7) for a, b in zip(fridays, fridays[1:]))
    assert {len(v) for v in windows.values()} == {74}


def test_daily_mode_has_one_report_per_us_session():
    assert p.due(at("2026-12-24T03:59"), "daily", {}) is None
    assert p.due(at("2026-12-24T04:00"), "daily", {}).end == date(2026, 12, 23)
    # Christmas and the weekend: nothing new, then Monday covers everything since.
    for quiet in ("2026-12-26T05:00", "2026-12-27T05:00", "2026-12-28T05:00"):
        assert p.due(at(quiet), "daily", {}) is None
    monday = p.due(at("2026-12-29T04:00"), "daily", ["2026-12-24"])
    assert (monday.after, monday.end) == (date(2026, 12, 24), date(2026, 12, 28))


def test_holidays_give_the_last_real_trading_day():
    christmas = p.Period(date(2026, 12, 18), date(2026, 12, 25))
    assert christmas.us_day == christmas.kr_day == date(2026, 12, 24)
    chuseok = p.Period(date(2026, 9, 18), date(2026, 9, 25))
    assert (chuseok.us_day, chuseok.kr_day) == (date(2026, 9, 25), date(2026, 9, 23))
    assert chuseok.closed("KR") == [date(2026, 9, 24), date(2026, 9, 25)]
    new_year = p.Period(date(2026, 12, 25), date(2027, 1, 1))
    assert (new_year.us_day, new_year.kr_day) == (date(2026, 12, 31), date(2026, 12, 30))


def test_sessions_skip_weekends_and_holidays():
    assert p.sessions(date(2026, 12, 18), date(2026, 12, 25), "KR") == [
        date(2026, 12, d) for d in (21, 22, 23, 24)]
    assert len(p.sessions(date(2025, 12, 31), date(2026, 12, 31), "US")) == 251


def test_holiday_lists_only_name_weekdays_and_reach_the_end():
    for days in p.CLOSED.values():
        assert all(d.weekday() < 5 for d in days)
        assert max(days) <= p.CALENDAR_UNTIL
