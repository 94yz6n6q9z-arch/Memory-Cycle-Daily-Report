"""Coming events: confirmed dates replace expected ones, and the list cannot run out unnoticed."""
from datetime import timedelta

import pytest

from src.weekly import calendar
from weekly_world import D

DAY = D("2027-01-08")


def titles(events):
    return [f"{'' if e.exact else 'about '}{e.day:%d %b} {e.title}" for e in events]


def test_events_of_the_next_weeks_in_order():
    found = titles(calendar.coming(DAY))
    assert found[0] == "14 Jan TSMC: fourth-quarter results"
    assert "about 28 Jan SK Hynix: fourth-quarter results" in found
    assert "01 Feb Korean exports and the DDR5 contract price of January" in found
    assert not any("CES" in t or "Samsung: first figures for the fourth" in t for t in found)       # not after the day itself


def test_a_confirmed_date_replaces_the_expected_one():
    found = titles(calendar.coming(DAY, {"MSFT": D("2027-01-26"), "META": D("2027-01-27")}))
    assert "26 Jan Microsoft: results" in found and "27 Jan Meta: results" in found
    assert not any("Microsoft and Meta" in t or t.startswith("about 28 Jan M") for t in found)
    found = titles(calendar.coming(DAY, {"MSFT": D("2027-01-26")}))
    assert "26 Jan Microsoft: results" in found and "about 28 Jan Meta: results" in found


def test_a_confirmed_date_without_an_expected_one_is_added():
    event, = [e for e in calendar.coming(DAY, {"NVDA": D("2027-01-20")}) if "NVIDIA" in e.title and e.exact]
    assert event.title == "NVIDIA: results" and event.day == D("2027-01-20")


def test_the_day_a_company_has_named_itself_wins():
    """The service has TSMC a day early: in Taiwan it is already the 14th."""
    assert [t for t in titles(calendar.coming(DAY, {"TSM": D("2027-01-13")})) if "TSMC" in t] == [
        "14 Jan TSMC: fourth-quarter results"]
    assert len([t for t in titles(calendar.coming(DAY, {"TSM": D("2027-01-25")})) if "TSMC" in t]) == 2


@pytest.mark.parametrize("week", range(60))
def test_the_list_speaks_up_before_it_runs_out(week):
    day = DAY + timedelta(weeks=week)
    left = [e for e in calendar.LISTED if day < e.day]
    if not left or max(e.day for e in left) - day <= timedelta(days=calendar.SOON):
        assert "needs new entries" in calendar.gap(day)
    else:
        assert calendar.gap(day) == ""


def test_every_entry_can_be_printed():
    for e in calendar.LISTED:
        assert e.title and e.why and not e.why.endswith(".") and e.day.weekday() < 5 or "becomes law" in e.title


def test_the_day_of_the_last_results_is_known():
    """Sixth preview: “SK Hynix posted record Q3 revenue” stood among the news of Christmas week."""
    hynix = "SK Hynix: third-quarter results came on Wed 28 Oct 2026. What they said is known, not news."
    assert calendar.last_results(D("2026-12-25"), {"Micron"}) == [
        hynix, "Samsung: full third-quarter results came about Thu 29 Oct 2026. What they said is known, not news."]
    assert calendar.last_results(D("2026-12-25"), {"SK Hynix", "Samsung"}) == calendar.last_results(D("2026-10-27")) == []
    assert calendar.last_results(D("2027-01-28"), {"Samsung"}) == [
        "SK Hynix: fourth-quarter results came about Thu 28 Jan 2027. What they said is known, not news."]


def test_the_report_asks_for_new_market_holidays_in_december():
    last = max(e.day for e in calendar.LISTED)
    assert "market holidays" not in calendar.gap(last)
    line = calendar.gap(D("2027-12-10"))
    assert "The list of market holidays ends on 31 December 2027 and needs new entries." in line
