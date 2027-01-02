"""DRAM prices: windows by date, contract growth measured every month, both signals on the day a price comes out."""
import shutil
from datetime import timedelta
from types import SimpleNamespace as NS

import pandas as pd
import pytest

from src.weekly import contracts, dram, readings
from src.weekly.collect import Log
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from src.weekly.period import Period
from weekly_world import D

WEEK = Period(D("2026-12-18"), D("2026-12-25"))


@pytest.fixture
def files(tmp_path, monkeypatch):
    """The saved prices as of Christmas 2026, as copies that a test may change."""
    for module, name, day in ((dram, "SPOT", "date"), (dram, "CONTRACTS", "update_date"), (contracts, "FILE", "known")):
        copy = tmp_path / getattr(module, name).name
        shutil.copy(getattr(module, name), copy)
        monkeypatch.setattr(module, name, copy)
        rows = pd.read_csv(copy)
        rows[rows[day] <= "2026-12-25"].to_csv(copy, index=False)
    return tmp_path


def add(path, **row):
    rows = pd.read_csv(path)
    pd.concat([rows, rows.iloc[[-1]].assign(**row)]).to_csv(path, index=False)


def changes(steps):
    """The days on which a status began."""
    return [(f"{s.day:%m-%d}", s.status) for before, s in zip([None, *steps], steps) if not before or before.status != s.status]


def test_the_week_before_christmas(files):
    d = dram.picture(WEEK.end, WEEK.after)
    assert (d.spot, d.spot_before, d.cell, d.cell_before) == (49.167, 51.333, (4, 4), (4, 4))
    assert d.fall == pytest.approx(-17.74, abs=0.01) and d.high_week == D("2026-11-29")
    price = d.contract
    assert (price.usd, price.month, price.known) == (51.0, D("2026-11-30"), D("2026-12-01"))
    assert (price.growth, price.in_a_month, price.in_a_year) == (9.7, 2.0, 161.5)
    assert price.above_spot_since == D("2026-12-21") and d.contract_before.above_spot_since is None
    assert {s.status for s in dram.steps(WEEK)} == {FIRED}


def test_both_signals_through_the_year_2026(files):
    """What the owner was told about the measured growth: no full alarm in spring, and one since 1 December."""
    year = Period(D("2026-02-01"), D("2026-12-25"))
    assert changes(dram.steps(year)) == [
        ("02-02", NOT_FIRED), ("03-12", PARTIAL), ("05-18", NOT_FIRED), ("11-01", PARTIAL), ("12-01", FIRED)]
    assert changes(dram.spread(year)) == [
        ("02-02", NOT_FIRED), ("03-02", PARTIAL), ("04-20", NOT_FIRED), ("12-08", PARTIAL), ("12-21", FIRED)]


def test_where_both_signals_stood_a_week_before_christmas(files):
    assert dram.standing(dram.steps, WEEK.after) == (FIRED, D("2026-12-01"))
    assert dram.standing(dram.spread, WEEK.after) == (PARTIAL, D("2026-12-08"))
    assert dram.standing(dram.steps, D("2026-10-30")) == (NOT_FIRED, None)      # since May, longer than it looks back


def test_a_new_contract_price_counts_on_its_own_day_without_a_spot_price(files):
    """It comes out on the 1st, also on a holiday."""
    add(contracts.FILE, month="2026-12", usd=70.0, known="2027-01-01")
    week = Period(D("2026-12-25"), D("2027-01-01"))
    (step,), (gap,) = dram.steps(week), dram.spread(week)
    assert (step.day, step.status) == (week.end, PARTIAL) and "+45.8% in three months (December)" in step.reason
    assert (gap.day, gap.status) == (week.end, FIRED) and "$70.00, the contract price of December" in gap.reason


def test_a_growth_of_exactly_twenty_percent_belongs_to_the_row_that_begins_there(files):
    """September: 48 after 40 dollars. As a plain division that is 19.999999999999996 percent."""
    day = D("2026-10-01")
    assert dram.contract(day).growth == 20.0 and dram.cell(dram.spot_state(day), dram.contract(day))[0] == 2


def test_what_the_last_report_printed_is_not_computed_again(files):
    last = dram.picture(WEEK.after, WEEK.after)
    last.fall, last.cell = -9.9, (3, 3)
    d = dram.picture(WEEK.end, WEEK.after, last)
    assert (d.fall_before, d.cell_before, d.contract_before) == (-9.9, (3, 3), last.contract)


def test_the_high_goes_back_twelve_weeks_by_date_not_by_rows(files):
    spot = pd.read_csv(dram.SPOT)
    old = spot[spot["sku"] == dram.PRIMARY_SPOT_SKU].iloc[[0]].assign(date="2026-09-28", session_avg=90.0)
    pd.concat([spot, old]).to_csv(dram.SPOT, index=False)
    assert dram.first_day(WEEK.end) == D("2026-10-05")
    assert dram.spot_state(D("2026-12-18")).rolling_peak_date == D("2026-10-04")      # its twelfth week
    assert dram.spot_state(WEEK.end).rolling_peak_date == D("2026-11-29")
    assert dram.gaps(WEEK.end).startswith("DRAM spot prices: no data for 4 of the last 12 weeks (from 12 Oct")


def test_a_week_without_any_price_is_still_judged(files):
    spot = pd.read_csv(dram.SPOT)
    spot[spot["date"] <= "2026-12-18"].to_csv(dram.SPOT, index=False)
    assert [s.day for s in dram.steps(WEEK)] == [s.day for s in dram.spread(WEEK)] == [WEEK.end]
    assert dram.story(WEEK) is None


def test_the_price_story_is_kept_without_a_score(files):
    from src.analysis.lean_news import split_by_keywords
    story = dram.story(WEEK)
    kept, scored, dropped = split_by_keywords([story])
    assert kept == [story] and "51.333 to 49.167 USD (−4.2%)" in story.summary
    assert "Contract price of a DDR5 16Gb chip by month: June 40 USD, July 45 USD" in story.summary
    assert story.published.date() == D("2026-12-24")


def test_a_dead_page_is_named_and_the_others_are_saved(files, monkeypatch):
    kept = []

    def broken(collector):
        raise RuntimeError("503")
    monkeypatch.setattr(dram.news, "scrape_trendforce_spot_structured", broken)
    monkeypatch.setattr(dram.news, "scrape_trendforce_contract", lambda collector: NS(rows=[1]))
    monkeypatch.setattr(dram.news, "persist_contract_to_history", lambda table, path: kept.append(path))
    monkeypatch.setattr(dram.news, "scrape_trendforce_lpddr_contract",
                        lambda collector: NS(signals=[1], latest_signal=NS(direction="up")))
    monkeypatch.setattr(dram.news, "persist_lpddr_contract_to_history", lambda result: kept.append("lpddr"))
    log = Log()
    assert dram.fetch_prices(log) == "up"
    assert log.down == ["DRAM spot prices"] and kept == [dram.CONTRACTS, "lpddr"]


# ---------------------------------------------- a contract price that comes down to the spot price

def new_year(files, contract=46.0, **spot):
    """The first days of 2027: spot prices by day, and the contract price of December."""
    add(contracts.FILE, month="2026-12", usd=contract, known="2027-01-01")
    for day, usd in {"2026-12-31": 47.73, **{k[1:].replace("_", "-"): v for k, v in spot.items()}}.items():
        add(dram.SPOT, sku=dram.PRIMARY_SPOT_SKU, date=day, session_avg=usd)


def test_a_contract_price_that_comes_down_to_the_spot_price_ends_nothing(files):
    """The second trial said “Fired → Not fired” on 1 January 2027, although spot had fallen once more."""
    new_year(files)
    week = Period(D("2026-12-25"), D("2027-01-01"))
    last = dram.spread(week)[-1]
    assert (last.day, last.status) == (week.end, FIRED) and {s.status for s in dram.spread(week)} == {FIRED}
    assert last.reason == ("The contract price came down to $46.00 in December. The spot price, $47.73, is not back above $51.00, "
                           "where contracts stood before")
    price = dram.contract(week.end)
    assert (price.usd, price.before_fall, price.above_spot_since) == (46.0, 51.0, D("2026-12-21"))
    assert dram.standing(dram.spread, week.end) == (FIRED, D("2026-12-21"))
    assert readings.spread(dram.picture(week.end, week.after)) == (
        "DDR5 spot price $47.73, contract price $46.00 (December): spot is 3.8% higher, because contracts came down. "
        "Ends when spot is back above $51.00")


@pytest.mark.parametrize("spot, february, status", [
    (52.0, None, NOT_FIRED),            # a real recovery: above the price from before the fall
    (47.0, None, FIRED), (45.0, None, FIRED),
    (45.0, 43.0, FIRED),                # the fall goes on: the price from before it still counts
    (47.0, 47.0, NOT_FIRED)])           # contracts rise again, and spot is not below them
def test_when_it_ends(files, spot, february, status):
    new_year(files, **{"_2027_01_15": spot, "_2027_02_02": spot})
    day = D("2027-01-15")
    if february:
        day = D("2027-02-02")
        add(contracts.FILE, month="2027-01", usd=february, known="2027-02-01")
    assert dram.spread(Period(day - timedelta(days=1), day))[-1].status == status


def test_a_fall_of_contracts_above_which_spot_stood_fires_nothing(files):
    spot = pd.read_csv(dram.SPOT)
    spot.loc[(spot["sku"] == dram.PRIMARY_SPOT_SKU) & (spot["date"] >= "2026-12-15"), "session_avg"] = 52.0
    spot.to_csv(dram.SPOT, index=False)
    new_year(files, _2026_12_31=52.0, _2027_01_04=50.0)
    assert dram.contract(D("2027-01-04")).before_fall is None
    assert dram.spread(Period(D("2027-01-01"), D("2027-01-04")))[-1].status == NOT_FIRED
