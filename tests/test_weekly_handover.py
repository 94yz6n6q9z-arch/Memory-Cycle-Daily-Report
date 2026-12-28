"""Back to daily: the old report carries on from the last weekly one as if nothing had been switched."""
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import weekly_world as world
from src import fast_tier
from src.analysis.phase_detector import evaluate_phase_for_run, result_to_state_dict
from src.analysis.tape_circuit_breaker import run_tape_circuit_breaker
from src.config import PHASE_5_DETECTION
from src.data.prices import evaluate_relative_strength_signal
from src.state import load_phase_state, save_phase_state
from src.weekly import handover, replay, store
from src.weekly.before import CAPTIVE
from src.weekly.model import FIRED, Carry
from src.weekly.period import Period
from test_weekly_replay import candles, falling, history, signals       # noqa: F401  made-up prices
from weekly_world import D, NOW, WEEK

END = D("2026-12-24")
FRIDAYS = [D(day) for day in ("2026-09-25", "2026-10-02", "2026-11-06", "2026-11-20", "2026-12-04", "2026-12-18")]


@pytest.fixture
def folder(tmp_path, monkeypatch):
    (tmp_path / "state").mkdir()
    monkeypatch.chdir(tmp_path)
    Path(handover.DAILY).write_text(json.dumps(world.daily_state("2026-12-31")))


def switch(friday, closes, frame, benchmark, alarm, phase):
    """The last weekly report ends on this day; it leaves its four files behind."""
    page = replace(store.load(Path(__file__).parent / "weekly_samples" / "2026-12-25.json")[0],
                   period=Period(friday - timedelta(days=7), friday))
    cut = pd.Timestamp(friday)
    handover.save(page, Carry(NOW, alarm, phase), world.harvest(
        closes=closes.loc[:cut], tape=frame.loc[:cut], benchmark=None if benchmark is None else benchmark.loc[:cut]))


def sessions(prices, after):
    return [day.date() for day in prices.dropna().index if after < day.date() <= END]


@pytest.mark.parametrize("friday", FRIDAYS)
def test_alarm_and_relative_strength_go_on_as_if_nothing_had_changed(folder, history, candles, friday):
    benchmark = history["S&P 500"].dropna()
    start = {"level": 0, "level_since": "2026-01-05", "through": "2026-09-21"}
    _, alarm = replay.tape_alarm(candles, benchmark, start, friday)
    switch(friday, history, candles, benchmark, alarm, {"current_phase": 5, "through": friday.isoformat()})

    daily = []
    for day in sessions(candles["close"], friday):
        cut = pd.Timestamp(day)
        v = run_tape_circuit_breaker(candles.loc[:cut], day.isoformat(), benchmark.loc[:cut], phase_late=True)
        daily.append((day, v["level"], v["level_since"]))
    weekly, _ = replay.tape_alarm(candles, benchmark, alarm, END)
    assert daily == [(d["day"], d["level"], d["level_since"]) for d in weekly]

    daily = []
    for day in sessions(history["S&P 500"], friday):
        r = evaluate_relative_strength_signal(history.loc[:pd.Timestamp(day)])
        daily.append((day, replay.SEVERITY.get(r["overall_severity"], "Not fired"), r["latch"]["recovery_streak"]))
    assert daily == [(d["day"], d["status"], d["calm_days"])
                     for d in replay.relative_strength(history, friday, END)]


def test_these_fridays_find_the_latch_open_closed_and_counting(history):
    days = {d["day"]: d for d in replay.relative_strength(history, D("2026-09-20"), END)}
    assert any(days[f]["latched"] and days[f]["calm_days"] for f in FRIDAYS)
    assert any(days[f]["latched"] and not days[f]["calm_days"] for f in FRIDAYS)
    assert any(not days[f]["latched"] for f in FRIDAYS)


def test_an_alarm_that_only_the_release_rule_holds_up_stays(folder, candles):
    calm = candles.copy()
    calm["close"] = np.linspace(100, 200, len(calm))            # a steady rise: by itself no alarm at all
    calm["high"], calm["low"], calm["volume"] = calm["close"] * 1.01, calm["close"] * 0.99, 1e6
    calm.loc[calm.index[-14]:, "close"] *= 0.80                 # below the 50-day average, so no release
    alarm = {"level": 3, "level_since": "2026-07-31", "through": END.isoformat()}
    switch(END, pd.DataFrame({"SK Hynix": calm["close"], "Micron": calm["close"], "S&P 500": calm["close"]}), calm,
           None, alarm, {"current_phase": 5, "through": END.isoformat()})
    saved = json.loads(Path("state/tcb_state.json").read_text())
    assert (saved["level"], saved["level_since"]) == (3, "2026-07-31")
    assert saved["last_verdict"]["level"] == 3 and saved["last_verdict"]["last_date"] == END.isoformat()


def test_a_phase_change_seen_once_before_the_switch_is_confirmed_after_it(folder):
    closes, turned = falling(), []
    everything, _ = replay.phase(closes, {"current_phase": 4, "through": "2026-11-30"}, END, lambda day: signals())
    change = next(d["day"] for d in everything if d["changed"])
    before_it = max(d["day"] for d in everything if d["day"] < change)
    _, phase = replay.phase(closes, {"current_phase": 4, "through": "2026-11-30"}, before_it, lambda day: signals())
    assert phase["anti_flicker_pending_condition"]
    frame = pd.DataFrame({name: closes for name in ("SK Hynix", "Micron", "S&P 500")})
    switch(before_it, frame, world.candles(closes), None, {"level": 3, "level_since": "2026-07-31",
                                                          "through": before_it.isoformat()}, phase)
    assert set(load_phase_state()) == set(result_to_state_dict(
        evaluate_phase_for_run(signals(), closes, {}, PHASE_5_DETECTION, as_of=END), {}))       # the daily format
    for day in sessions(closes, before_it):
        result = evaluate_phase_for_run(signals(), closes.loc[:pd.Timestamp(day)], load_phase_state(),
                                        PHASE_5_DETECTION, as_of=day)
        save_phase_state(result_to_state_dict(result, load_phase_state()))
        turned += [day] * result.flipped_this_run
    assert turned == [change] and load_phase_state()["phase_5_detected_date_iso"] == change.isoformat()


def test_statuses_are_those_of_the_weekly_report(tmp_path, monkeypatch):
    page, _ = world.finished(tmp_path, monkeypatch)
    first = world.daily_state("2026-12-31", t4_layoffs=FIRED)
    Path(handover.DAILY).write_text(json.dumps(first))
    through = WEEK.end.isoformat()
    carry = Carry(NOW, {"level": 3, "level_since": "2026-07-31", "through": through},
                  {"current_phase": 5, "phase_5_detected_date_iso": "2026-08-08", "through": through},
                  notes={"t2_ltas_signed": "Assessment of Fri 8 Jan 2027: Contracts hold."})
    handover.save(page, carry, world.harvest())

    last = fast_tier.load_prior_state()
    cards = {c["id"]: c for c in last["indicator_assessments"]}
    listing = cards.pop(world.LISTING)
    assert listing == next(c for c in first["indicator_assessments"] if c["id"] == world.LISTING)
    assert {i: c["current_status"] for i, c in cards.items()} == {
        s.id: s.status for s in page.signals if s.id != CAPTIVE}            # the daily keeps that one apart
    assert cards["t4_capex_slashed"]["current_status"] == FIRED and cards["t4_layoffs"]["current_status"] != FIRED
    assert cards["t2_ltas_signed"]["where_we_stand"] == "Assessment of Fri 8 Jan 2027: Contracts hold."
    assert cards["t2_ltas_signed"]["name"] == "Name of t2_ltas_signed"

    summary = last["executive_summary"]
    assert "Old." not in json.dumps([summary, *cards.values()])             # no sentence of the old daily report
    assert (summary["current_phase"], summary["current_phase_label"], summary["new_triggers_today"]) == (5, "Decline", [])
    for case in ("base_case", "bull_case", "bear_case"):                    # the next daily run writes them anew
        assert summary[case] == first["executive_summary"][case]
    assert last["saved_at_iso"] == NOW.isoformat()
    on, partly, of = page.tier_count(4)
    assert summary["tier_status_summary"].endswith(f"T4: {on}/{of} fired ({partly} partial)")
