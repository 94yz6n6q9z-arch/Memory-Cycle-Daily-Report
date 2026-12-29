"""Putting the figures together: nothing is decided here, nothing gets lost."""
import pandas as pd
import pytest

import weekly_world as world
from src.config import ALL_TICKERS, WIDER_BASKET
from src.weekly import analysts, report, signals
from src.weekly.catalog import ESTIMATES
from src.weekly.collect import Log
from src.weekly.model import NOT_FIRED, PARTIAL
from weekly_world import D, WEEK, act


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


def test_a_step_that_came_to_light_late_is_not_lost(tmp_path, monkeypatch):
    """The table of the brokers often has a cut only days later. Then it stands in the next report, with its own day."""
    late, fresh = act("2026-12-30", "UBS", "₩1,800,000"), act("2027-01-06", "KB Securities", "₩2,100,000")
    page, _ = world.finished(tmp_path, monkeypatch, world.AI(), acts=[late, fresh])
    assert page.steps == [("UBS", D("2026-12-30"), "cut its SK Hynix target from ₩2M to ₩1.8M (−10%)"),
                          ("KB Securities", D("2027-01-06"), "raised its SK Hynix target from ₩2M to ₩2.1M (+5%)")]
    assert page.steps_count == "SK Hynix: 1 target cut, 1 raised"
    known = world.before()
    known.carry.analysts = None                 # the last report did not know the memory yet
    first, _ = world.finished(tmp_path / "x", monkeypatch, world.AI(), last=known, acts=[late, fresh])
    assert [house for house, *_ in first.steps] == ["KB Securities"]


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
    assert page.phase_next.startswith("Phase 5 ends when SK Hynix closes above ₩2,576,000 on two days")
    assert page.phase_called == "The call to get out came on 8 Aug (41% below it)." and page.rules == signals.RULES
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


def test_the_analyst_houses_stand_there_with_a_year_for_the_picture(made):
    """Morgan Stanley has warned of memory in June, and nobody else has turned."""
    page = made()
    assert [(c.stock, c.status, len(c.turned), c.known) for c in page.crowds] == [
        ("", PARTIAL, 1, 12), ("SK Hynix", PARTIAL, 1, 12), ("Micron", PARTIAL, 1, 1), ("Samsung", PARTIAL, 1, 1)]
    signal = page.signal(ESTIMATES)
    assert (signal.status, signal.reading) == (PARTIAL, "1 of 12 analyst houses has turned: Morgan Stanley (told clients to sell)")
    assert page.leader_days == {"Morgan Stanley": D("2026-06-29")}
    assert page.crowd_days == [(D("2026-01-08"), 0, 0), (D("2026-06-29"), 1, 1), (D("2026-09-01"), 1, 12), (WEEK.end, 1, 12)]
    assert page.steps == [("Daol", D("2027-01-05"), "cut its SK Hynix target from ₩2M to ₩1.9M (−5%)")]


def test_the_next_report_knows_how_much_of_the_memory_was_told(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    from types import SimpleNamespace as NS
    out = NS(notes={}, alarm={}, phase={}, captive=NS(score=52))
    analysts.add([act("2027-01-06", "UBS", "₩1,800,000")], Log())
    assert report.carry(WEEK, world.before(), world.harvest(), out).analysts == len(world.MEMORY) + 1
