"""Putting the figures together: nothing is decided here, nothing gets lost."""
import pandas as pd
import pytest

import weekly_world as world
from src.weekly import report
from src.weekly.model import Analyst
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
    for s in page.scenarios:
        assert s.level == pytest.approx(page.high * (1 + s.from_high / 100))
        assert s.from_here == pytest.approx((s.level / price.close - 1) * 100)
        assert s.chance == s.chance_before and s.window == s.window_before


def test_the_table_names_what_is_missing_or_old(made):
    prices = world.closes()
    prices.loc[pd.Timestamp("2027-01-08"):, "ASML"] = float("nan")
    page = made(closes=prices.drop(columns=["Roundhill DRAM ETF"]))
    rows = {p.name: p for p in page.prices}
    assert len(rows) == len(report.TABLE) == 16 and rows["DRAM ETF"].close is None and rows["DRAM ETF"].note == "no data"
    said = " ".join(page.health)
    assert "The prices of DRAM ETF are missing." in said and "The prices of ASML end on Thu 7 Jan." in said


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
    assert page.distances[0].startswith("Phase 5 ends when SK Hynix makes a new 90-day high")
    assert page.alarm_level and "10 sessions in a row" in page.alarm_until and page.alarm_now


def test_points_are_compared_with_the_last_report(tmp_path, monkeypatch):
    page, _ = world.finished(tmp_path, monkeypatch, world.AI(), last=world.before(scores={"SK Hynix": (-9.0, 1.0)}))
    assert page.scores_before == {"SK Hynix": (-9.0, 1.0)}
    first, _ = world.finished(tmp_path / "x", monkeypatch, world.AI())      # the daily report kept no such figure
    assert first.scores_before["SK Hynix"] == (-6.0, 0.0) and first.scores.keys() == first.scores_before.keys()
