"""Putting the figures together: nothing is decided here, nothing gets lost."""
import pandas as pd
import pytest

import weekly_world as world
from src.config import ALL_TICKERS, WIDER_BASKET
from src.weekly import report
from src.weekly.model import NOT_FIRED, PARTIAL, Analyst
from weekly_world import D, WEEK, action


@pytest.fixture
def made(tmp_path, monkeypatch):
    return lambda **collected: world.finished(tmp_path / str(len(list(tmp_path.iterdir()))), monkeypatch, world.AI(), **collected)[0]


def test_one_high_and_one_close_for_everything(made):
    page = made()
    main = world.closes()["SK Hynix"].loc[:pd.Timestamp(WEEK.end)]
    assert page.high == main.max() and page.high_day == D("2026-06-22")
    price = next(p for p in page.prices if p.name == "SK Hynix")
    assert price.close == main.iloc[-1] == page.main_closes[-1][1] and price.day == WEEK.kr_day
    assert price.week == pytest.approx((main.iloc[-1] / main.loc[:pd.Timestamp(WEEK.after)].iloc[-1] - 1) * 100)


def test_the_last_day_is_measured_against_the_session_before(made):
    """The owner checks the last day by hand, on a Saturday the one from Thursday to Friday."""
    prices = world.closes()
    prices.loc[pd.Timestamp("2027-01-08"):, "Micron"] *= 1.05
    rows = {p.name: p for p in made(closes=prices).prices}
    assert rows["Micron"].day == D("2027-01-08") and 4.5 < rows["Micron"].session < 5.0
    for name, own in (("SK Hynix", "SK Hynix"), ("Micron", "Micron"), ("Nasdaq 100", "Nasdaq 100")):
        series = prices[own].loc[:pd.Timestamp(WEEK.end)].dropna()
        assert rows[name].session == pytest.approx((series.iloc[-1] / series.iloc[-2] - 1) * 100)


def test_the_indices_are_those_the_owner_asked_for(made):
    """In this order. The shared settings call ^SOX by the name of another index and do not know ^NDX."""
    last = made().prices[11:]
    assert [(p.name, p.ticker, p.currency) for p in last] == [
        ("S&P 500", "^GSPC", ""), ("Nasdaq 100", "^NDX", ""), ("SOX", "^SOX", "")]
    assert ALL_TICKERS[report.SOX] == "^SOX" and [p.name for p in made().prices[:11]] == [
        report.SHOWN.get(name, name) for name in WIDER_BASKET]


def test_the_table_names_what_is_missing_or_old(made):
    prices = world.closes()
    prices.loc[pd.Timestamp("2027-01-08"):, "ASML"] = float("nan")
    page = made(closes=prices.drop(columns=["Nasdaq 100"]))
    rows = {p.name: p for p in page.prices}
    assert len(rows) == len(report.TABLE) == 14 and rows["Nasdaq 100"].close is None and rows["Nasdaq 100"].note == "no data"
    said = " ".join(page.health)
    assert "The prices of Nasdaq 100 are missing." in said and "The prices of ASML end on Thu 7 Jan." in said


def test_large_days_carry_short_names(made):
    prices = world.closes()
    prices.loc[pd.Timestamp("2027-01-06"):, "Samsung Electronics"] *= 0.93
    move, = made(closes=prices).big_days
    assert (move["name"], move["day"]) == ("Samsung", D("2027-01-06")) and -8 < move["pct"] < -6


def test_a_note_that_came_in_late_is_not_lost(tmp_path, monkeypatch):
    late = action("2026-12-30", -8.0, -4.0, broker="UBS", new=1_840_000)
    known = action("2026-12-29", -5.0, -2.0, broker="Citi", new=1_900_000)
    fresh = action("2027-01-06", 5.0, 2.0, broker="KB", new=2_100_000)
    shown = [Analyst(D("2026-12-29"), "Citi", "SK Hynix", known.target_price_prior, 1_900_000, "₩", "Buy", -2.0)]
    page, _ = world.finished(tmp_path, monkeypatch, world.AI(), last=world.before(analysts=shown), actions=[known, late, fresh])
    assert [a.broker for a in page.analysts] == ["UBS", "KB Securities"]
    first, _ = world.finished(tmp_path / "x", monkeypatch, world.AI(), actions=[known, late, fresh])
    assert [a.broker for a in first.analysts] == ["KB Securities"]          # first weekly report: the daily one showed them


def test_a_change_points_to_the_item_that_decided_it(tmp_path, monkeypatch):
    page, words = world.finished(tmp_path, monkeypatch)
    move, = page.last_moves
    item = next(n for n in page.news if n.number == move.news[0])
    assert item.title == "Micron signs five-year supply contract" and "t4_capex_slashed" in item.signals
    assert [n.number for n in page.news] == list(range(1, len(page.news) + 1))


def test_events_that_have_passed_are_not_announced(made):
    late = made(now=world.NOW.replace(day=11))
    assert min(e.day for e in late.events) >= D("2027-01-11") and min(e.day for e in made().events) > WEEK.end


def test_a_confirmed_date_is_used(made):
    page = made(results={"MSFT": [D("2026-10-28"), D("2027-01-26")]})
    assert any(e.title == "Microsoft: results" and e.exact and e.day == D("2027-01-26") for e in page.events)


def test_the_page_says_how_far_the_next_step_is(made):
    page = made()
    assert page.phase_next.startswith("Phase 5 ends when SK Hynix closes at a new 90-day high")
    assert page.alarm_level and "10 closes in a row" in page.alarm_until


def test_the_chart_of_spot_and_contract_has_its_days(made):
    """Up to the last day of the report, and never a price or a forecast from after it."""
    page = made()
    days = [day for day, _ in page.dram_days]
    assert days == sorted(days) and len(days) > 30 and days[-1] == WEEK.end and page.dram_days[-1][1] == page.dram.spot
    assert page.growths == [(D("2026-11-30"), 25.0), (D("2026-12-31"), 30.0)] and page.dram.contract.growth == 30.0
    assert page.contracts[-1] == (D("2026-12-31"), 52.0) and len(page.contracts) == 6


def test_the_next_report_learns_what_the_cloud_companies_spent(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    from types import SimpleNamespace as NS
    last = world.before()
    last.carry.cash = 102.0
    out = NS(notes={}, alarm={}, phase={}, captive=NS(score=52))
    assert report.carry(WEEK, last, world.harvest(), out).cash == pytest.approx(114.75)
    assert report.carry(WEEK, last, world.harvest(cash={"Meta": 90.0}), out).cash == 102.0      # three are missing


def test_the_table_of_estimates_and_the_signal_agree(made):
    page = made()                                           # one cut of 12% on 20 December
    assert page.cut_status == {"SK Hynix": PARTIAL, "Micron": NOT_FIRED, "Samsung": NOT_FIRED}
    assert page.signal("t2_eps_revisions").status == PARTIAL and page.scores["SK Hynix"] == (-6.0, 0.0)
