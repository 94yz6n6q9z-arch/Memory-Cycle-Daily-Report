"""When the boom ends: the tiers say how ripe the cycle is, the analysts and the price say when to leave."""
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.weekly import cycle
from src.weekly.catalog import CAPTIVE, CATALOG, ESTIMATES, RIVALS, TIER, WATCH_ONLY
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import D

TIERS = {tier: [i for i in sorted(CATALOG) if TIER[i] == tier and i not in WATCH_ONLY and i != ESTIMATES] for tier in (1, 2, 3, 4)}
DAYS = pd.bdate_range("2026-01-05", "2026-12-24")
AFTER = D("2026-06-05")


def statuses(analysts=NOT_FIRED, **fired):
    """`fired`: how many signals of a tier are fully on, for example t1=4. The one of the analysts is not among them."""
    count = {tier: fired.get(f"t{tier}", 0) for tier in TIERS}
    return {i: FIRED if n < count[tier] else NOT_FIRED for tier, ids in TIERS.items() for n, i in enumerate(ids)} | {
        ESTIMATES: analysts, CAPTIVE: FIRED, RIVALS: FIRED}


def prices(*points):
    """Closes that run evenly from one (day, price) to the next."""
    x = [D(day).toordinal() for day, _ in points]
    return pd.Series(np.interp([d.toordinal() for d in DAYS], x, [p for _, p in points]), index=DAYS)


FLAT = prices(("2026-01-05", 100), ("2026-12-24", 100))
RIPE = dict(t1=3, t2=4)
START = {"current_phase": 4, "through": AFTER.isoformat()}


def run(closes, on, alarm=lambda day: 0, state=START, until="2026-12-24"):
    return cycle.phase(closes, state, D(until), on if callable(on) else lambda day: on, alarm)


def changes(days):
    return [(d["day"].isoformat(), d["phase"]) for d in days if d["changed"]]


@pytest.mark.parametrize("fired, ripe", [(dict(t1=3, t2=4), True), (dict(t1=2, t2=6), False), (dict(t1=6, t2=3), False)])
def test_the_cycle_is_ripe_when_both_first_tiers_say_so(fired, ripe):
    view = cycle.look(FLAT, D("2026-06-22"), statuses(**fired), 0)
    assert view.full == ripe
    days, _ = run(FLAT, statuses(FIRED, **fired))
    counts_itself = fired["t2"] + 1 >= cycle.RIPE[2] and fired["t1"] >= cycle.RIPE[1]       # the analysts belong to Tier 2
    assert (changes(days) != []) == counts_itself


def test_the_two_that_are_only_watched_do_not_count():
    assert cycle.look(FLAT, D("2026-06-22"), statuses(), 0).fired == {1: 0, 2: 0, 3: 0, 4: 0}


@pytest.mark.parametrize("analysts, alarm, fall, calls", [
    (NOT_FIRED, 3, 0, True), (NOT_FIRED, 2, 0, False),                  # the tape alarm at SELL
    (FIRED, 0, 0, True), (PARTIAL, 0, 0, False),                        # the analysts have turned
    (PARTIAL, 0, 20, True), (PARTIAL, 0, 19, False), (NOT_FIRED, 0, 40, False)])        # both have begun to
def test_each_way_to_get_out_at_its_limit(analysts, alarm, fall, calls):
    closes = FLAT.copy()
    closes.loc["2026-07-01":] = 100 - fall
    turned = lambda day: day >= D("2026-07-01")
    days, state = run(closes, lambda day: statuses(analysts if turned(day) else NOT_FIRED, **RIPE),
                      lambda day: alarm if turned(day) else 0, until="2026-07-31")
    assert changes(days) == ([("2026-07-02", 5)] if calls else [])      # on the second trading day
    assert state["current_phase"] == (5 if calls else 4)


def test_one_day_is_not_enough():
    days, state = run(FLAT, statuses(**RIPE), lambda day: 3 if day in (D("2026-07-01"), D("2026-07-03")) else 0)
    assert changes(days) == [] and state["seen_iso"] is None


def test_an_unripe_cycle_needs_tier_3_and_a_falling_price():
    closes = prices(("2026-01-05", 100), ("2026-06-30", 100), ("2026-07-31", 70), ("2026-12-24", 70))
    assert changes(run(closes, statuses(FIRED, t1=2, t2=2), lambda day: 3)[0]) == []        # neither alarm nor analysts
    called, = changes(run(closes, statuses(t1=2, t3=2))[0])
    first = next(day.date() for day in closes.index if closes[day] <= 80)
    assert called == ((pd.Timestamp(first) + pd.offsets.BDay(1)).date().isoformat(), 5)
    assert changes(run(closes, statuses(t1=2, t3=1))[0]) == [] == changes(run(FLAT, statuses(t1=2, t3=2))[0])


def test_ripe_lasts_for_ninety_days():
    """August 2026: two signals of the first tiers went off again on the way down."""
    until = D("2026-07-01")
    on = lambda day: statuses(**(RIPE if day <= until else {}))
    late = lambda days: run(FLAT, on, lambda day: 3 if day >= until + timedelta(days=days) else 0)
    assert changes(late(85)[0]) and not changes(late(95)[0])


def test_the_warning_stands_while_the_analysts_have_begun_to_turn():
    on = lambda day: statuses(PARTIAL if D("2026-07-01") <= day < D("2026-09-01") else NOT_FIRED, **RIPE)
    assert run(FLAT, on, until="2026-08-14")[1]["warned_iso"] == "2026-07-01"
    assert run(FLAT, on, until="2026-09-04")[1]["warned_iso"] is None
    days, state = run(FLAT, on, lambda day: 3 if day >= D("2026-08-03") else 0)
    assert changes(days) == [("2026-08-04", 5)] and state["warned_iso"] == "2026-07-01"     # kept: the page tells it


def test_the_way_back_needs_the_record_and_calm_everywhere():
    """The old rule asked for a high of 90 days. From January 2027 on any bounce would have been one."""
    closes = prices(("2026-01-05", 200), ("2026-06-05", 60), ("2026-09-01", 60), ("2026-12-01", 200), ("2026-12-24", 200))
    state = {"current_phase": 5, "phase_5_detected_date_iso": "2026-03-02", "through": AFTER.isoformat()}
    days, last = run(closes, statuses(PARTIAL, t3=1), state=state)
    back, = changes(days)
    first = next(day for day in closes.index if day.date() > D("2026-09-01") and closes[day] >= 180)
    assert back == ((first + pd.offsets.BDay(1)).date().isoformat(), 4)
    assert (last["phase_5_detected_date_iso"], last["warned_iso"]) == (None, None)
    for on, alarm in ((statuses(FIRED), 0), (statuses(t3=2), 0), (statuses(), 3)):
        assert changes(run(closes, on, lambda day: alarm, state=state)[0]) == []


def test_a_week_at_a_time_gives_the_same_days():
    closes = prices(("2026-01-05", 100), ("2026-06-22", 200), ("2026-07-10", 140), ("2026-12-24", 90))
    on = lambda day: statuses(PARTIAL if day >= D("2026-06-29") else NOT_FIRED, **RIPE)
    alarm = lambda day: 3 if day >= D("2026-07-08") else 0
    whole, last = run(closes, on, alarm)
    pieces, state = [], START
    for friday in pd.date_range("2026-06-12", "2026-12-25", freq="7D"):
        days, state = cycle.phase(closes, state, friday.date(), on, alarm)
        pieces += days
    assert [(d["day"], d["phase"]) for d in pieces] == [(d["day"], d["phase"]) for d in whole] and state == last


# ----------------------------------------------------------------------- texts

def test_the_reason_for_a_change():
    view = cycle.look(prices(("2026-01-05", 100), ("2026-06-22", 200), ("2026-07-10", 140), ("2026-12-24", 90)), D("2026-07-10"),
                      statuses(FIRED, t3=2, **RIPE), 3)
    said = lambda view, phase=5: cycle.why({"phase": phase, "view": view})
    assert said(replace(view, ripe=True)) == (
        "The tape alarm stands at SELL; “Analyst sentiment” is fully fired; SK Hynix is 30% below its high of 90 days and "
        "“Analyst sentiment” has begun to fire.")
    assert said(view) == "2 signals of Tier 3 are fully fired and SK Hynix is 30% below its high of 90 days."
    assert said(view, 4).startswith("On two trading days SK Hynix closed within 10% of its record")


def test_what_comes_next():
    view = cycle.look(FLAT * 20_000, D("2026-06-22"), statuses(PARTIAL, t3=1, **RIPE), 1)
    unripe, ripe = cycle.ahead(view, 4, "Clear"), cycle.ahead(replace(view, ripe=True), 4, "Clear")
    assert "The cycle is not ripe. It is when so many signals are fully fired: 3 of Tier 1 (now 3) and 4 of Tier 2 (now 4)." in unripe
    assert "2 signals of Tier 3 (now 1) and a price 20% below its high of 90 days (now ±0.0%)" in unripe
    assert ripe.startswith("The cycle is ripe. Phase 5 begins when one of these holds on two trading days: the tape alarm at "
                           "SELL (now Clear); “Analyst sentiment” fully fired (now: Partially fired); or SK Hynix 20% below")
    assert cycle.ahead(view, 5, "SELL") == (
        "Phase 5 ends when SK Hynix closes above ₩1,800,000 on two days, which is 10% below its record, with the tape alarm off "
        "SELL (now SELL), “Analyst sentiment” not fully fired (now: Partially fired) and fewer than 2 signals of Tier 3 on (now 1).")


def test_when_the_rules_called_it():
    closes = prices(("2026-01-05", 100), ("2026-06-22", 200), ("2026-07-02", 150), ("2026-12-24", 90))
    state = {"current_phase": 5, "phase_5_detected_date_iso": "2026-07-02", "warned_iso": "2026-06-26"}
    assert cycle.called(state, closes) == "The warning came on 26 Jun (10% below it), the call to get out on 2 Jul (25% below it)."
    assert cycle.called({**state, "warned_iso": None}, closes) == "The call to get out came on 2 Jul (25% below it)."
    assert cycle.called({**state, "current_phase": 4}, closes) == ""
