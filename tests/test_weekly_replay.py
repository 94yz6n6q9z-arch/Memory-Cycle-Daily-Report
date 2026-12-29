"""Weekly report: replaying every session gives what the daily rules give."""
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.analysis import tape_circuit_breaker as tape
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
