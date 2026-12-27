"""Weekly report: replaying every session gives what the daily rules give."""
import json
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src.analysis import tape_circuit_breaker as tape
from src.analysis.phase_detector import evaluate_phase_for_run, result_to_state_dict
from src.config import PHASE_5_DETECTION
from src.data.prices import evaluate_relative_strength_signal
from src.weekly import replay

DAYS = pd.bdate_range("2024-06-03", "2026-12-24")


def walk(seed, drift=0.0, swing=0.02, crash_from=None):
    rng = np.random.default_rng(seed)
    moves = rng.normal(drift, swing, len(DAYS))
    if crash_from is not None:
        moves[crash_from:crash_from + 25] -= 0.03
    return pd.Series(100 * np.exp(np.cumsum(moves)), index=DAYS)


@pytest.fixture
def history():
    crash = len(DAYS) - 60
    frame = pd.DataFrame({"SK Hynix": walk(1, 0.002, 0.03, crash),
                          "Micron": walk(2, 0.001, 0.03, crash + 5),
                          "S&P 500": walk(3, 0.0004, 0.008)})
    frame.loc["2026-12-08", "SK Hynix"] = np.nan        # Korea closed
    frame.loc["2026-12-15", "S&P 500"] = np.nan         # New York closed
    return frame


def as_days(frame, after, until):
    return [d.date() for d in frame.index if after < d.date() <= until]


def test_relative_strength_equals_one_daily_run_per_session(history, tmp_path):
    state = tmp_path / "latch.json"
    daily = {}
    for stamp in history["S&P 500"].dropna().index[-replay.WARM_UP:]:
        r = evaluate_relative_strength_signal(history.loc[:stamp], str(state))
        daily[stamp.date()] = (replay.SEVERITY.get(r["overall_severity"], "Not fired"),
                               r["latch"]["recovery_streak"])
    after, until = date(2026, 9, 30), date(2026, 12, 24)
    weekly = replay.relative_strength(history, after, until)
    assert {d["day"]: (d["status"], d["calm_days"]) for d in weekly} == {
        d: v for d, v in daily.items() if d > after}
    assert {d["status"] for d in weekly} >= {"Fired", "Not fired"}


def test_the_release_count_does_not_depend_on_how_often_the_report_runs(history):
    whole = replay.relative_strength(history, date(2026, 10, 1), date(2026, 12, 24))
    pieces = []
    for start in (date(2026, 10, 1), date(2026, 11, 6), date(2026, 12, 4)):
        until = {date(2026, 10, 1): date(2026, 11, 6), date(2026, 11, 6): date(2026, 12, 4),
                 date(2026, 12, 4): date(2026, 12, 24)}[start]
        pieces += replay.relative_strength(history, start, until)
    assert pieces == whole


@pytest.fixture
def candles(history):
    close = history["SK Hynix"].dropna()
    rng = np.random.default_rng(9)
    return pd.DataFrame({"close": close, "high": close * 1.02, "low": close * 0.98,
                         "volume": rng.integers(1e6, 3e6, len(close)).astype(float)})


def test_tape_alarm_equals_one_daily_run_per_session(history, candles, tmp_path, monkeypatch):
    monkeypatch.setattr(tape, "TCB_STATE_FILE", tmp_path / "tcb.json")
    after, until = date(2026, 9, 21), date(2026, 12, 24)
    start = {"level": 0, "level_since": "2026-01-05", "through": after.isoformat()}
    (tmp_path / "tcb.json").write_text(json.dumps(start))
    daily = []
    for day in as_days(candles, after, until):
        v = tape.run_tape_circuit_breaker(
            df=candles.loc[:pd.Timestamp(day)], today_iso=day.isoformat(),
            sp_close=history["S&P 500"].dropna().loc[:pd.Timestamp(day)], phase_late=True)
        daily.append((day, v["level"], v["level_since"], v["action"]))
    weekly, state = replay.tape_alarm(candles, history["S&P 500"].dropna(), start, until)
    assert [(d["day"], d["level"], d["level_since"], d["action"]) for d in weekly] == daily
    assert max(level for _, level, _, _ in daily) == 3
    assert state == {"level": daily[-1][1], "level_since": daily[-1][2], "through": until.isoformat()}


def test_an_alarm_that_came_and_went_midweek_is_seen(candles, history):
    """One look on Friday would show no change at all."""
    calm = candles.copy()
    n = len(calm)
    calm["close"] = np.linspace(100, 200, n)          # steady rise, no alarm
    calm["volume"] = 1e6
    calm.iloc[-4, calm.columns.get_loc("close")] *= 0.90
    after = calm.index[-6].date()
    days, _ = replay.tape_alarm(calm, history["S&P 500"].dropna(),
                                {"level": 0, "level_since": None, "through": after.isoformat()},
                                calm.index[-1].date())
    assert [d["level"] for d in days][0] == 0 and max(d["level"] for d in days) >= 1


def signals(relative="Fired", plateau="Fired", eps="Not fired"):
    return [SimpleNamespace(id=i, tier=t, current_status=s) for i, t, s in (
        ("t3_relative_strength", 3, relative), ("t3_capex_plateau", 3, plateau),
        ("t2_eps_revisions", 2, eps))]


PHASE_4 = {"current_phase": 4, "through": "2026-11-30"}


def falling():
    days = pd.bdate_range("2026-08-03", "2026-12-24")
    return pd.Series(np.r_[np.linspace(100, 200, 80), np.linspace(198, 120, len(days) - 80)], index=days)


def test_phase_equals_one_daily_run_per_session():
    closes, state, daily = falling(), dict(PHASE_4), []
    for day in as_days(closes, date(2026, 11, 30), date(2026, 12, 24)):
        r = evaluate_phase_for_run(signals(), closes.loc[:pd.Timestamp(day)], state,
                                   PHASE_5_DETECTION, as_of=day)
        state = result_to_state_dict(r, state)
        daily.append((day, r.current_phase))
    weekly, last = replay.phase(closes, PHASE_4, date(2026, 12, 24), lambda day: signals())
    assert [(d["day"], d["phase"]) for d in weekly] == daily
    assert daily[-1][1] == 5 and sum(d["changed"] for d in weekly) == 1
    assert last["phase_5_detected_date_iso"] == next(d["day"] for d in weekly if d["changed"]).isoformat()


def test_a_phase_change_inside_one_week_needs_two_trading_days():
    closes = falling()
    state = {"current_phase": 4, "through": "2026-12-17", "condition_a_first_seen_iso": "2026-12-01"}
    days, _ = replay.phase(closes, state, date(2026, 12, 24), lambda day: signals())
    assert [d["phase"] for d in days] == [4, 5, 5, 5, 5]


def test_leaving_phase_5_needs_two_trading_days_as_well():
    days = pd.bdate_range("2026-08-03", "2026-12-24")
    rising = pd.Series(np.linspace(100, 200, len(days)), index=days)
    calm = lambda day: signals("Not fired", "Not fired")
    state = {"current_phase": 5, "through": "2026-12-21", "phase_5_detected_date_iso": "2026-08-08"}
    seen, last = replay.phase(rising, state, date(2026, 12, 24), calm)
    assert [d["phase"] for d in seen] == [5, 4, 4]
    assert last["phase_5_detected_date_iso"] is None
    spike = rising.copy()
    spike.iloc[-2:] = 100                                # the new high lasted one day
    seen, last = replay.phase(spike, state, date(2026, 12, 24), calm)
    assert [d["phase"] for d in seen] == [5, 5, 5]
    assert last["phase_5_detected_date_iso"] == "2026-08-08" and last["way_back_seen_iso"] is None


def test_a_status_counts_from_its_own_day():
    closes = falling()
    state = {"current_phase": 4, "through": "2026-12-11", "condition_a_first_seen_iso": None}
    turned = date(2026, 12, 16)
    on = lambda day: signals(plateau="Fired" if day >= turned else "Not fired")
    seen, last = replay.phase(closes, state, date(2026, 12, 24), on)
    assert last["condition_a_first_seen_iso"] == turned.isoformat()
    # Held for five days on the 21st, confirmed on a second trading day.
    assert [d["day"].day for d in seen if d["changed"]] == [22]


def test_big_days_and_changes_use_dates_not_rows(history):
    days = replay.big_days(history, ["SK Hynix", "unknown"], date(2026, 9, 30), date(2026, 12, 24))
    assert days and all(abs(d["pct"]) >= 4 for d in days)
    assert abs(days[0]["pct"]) == max(abs(d["pct"]) for d in days)
    prices = pd.Series([100.0, 110.0, 121.0], index=pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-24"]))
    assert replay.change_since(prices, date(2026, 12, 20), date(2026, 12, 25)) == pytest.approx(10)
    assert replay.change_since(prices, date(2026, 12, 1), date(2026, 12, 25)) is None


def test_tidy_drops_clock_and_time_zone():
    raw = pd.DataFrame({"a": [1.0, 2.0]}, index=pd.to_datetime(["2026-12-24 09:00", "2026-12-23 09:00"]).tz_localize("Asia/Seoul"))
    assert list(replay.tidy(raw).index) == [pd.Timestamp("2026-12-23"), pd.Timestamp("2026-12-24")]
