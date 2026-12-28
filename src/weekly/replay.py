"""The fixed price rules, judged once per trading day instead of once per run.

The daily report judges its rules on the last close each run happens to see. A
weekly report would only ever see Fridays, so here every session since the last
report is played back in order, with the same rule functions the daily report
uses. A test checks that both ways give the same result when the daily report
runs exactly once per session.

Nothing here reads the clock, the network or the state folder.
"""
from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from src.analysis.phase_detector import evaluate_phase_for_run, result_to_state_dict
from src.analysis.tape_circuit_breaker import (
    ACTION_LABELS,
    compute_tcb_components,
    compute_tcb_level,
)
from src.config import BIG_MOVER_THRESHOLD_PCT, PHASE_5_DETECTION
from src.data.prices import evaluate_relative_strength_signal

MAIN = "SK Hynix"
BENCHMARK = "S&P 500"
SEVERITY = {"red": "Fired", "yellow": "Partially fired"}
WARM_UP = 250           # sessions; the relative-strength latch needs no memory beyond this


def tidy(frame):
    """Prices indexed by plain trading dates."""
    index = pd.to_datetime(frame.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    return frame.set_axis(index.normalize(), axis=0).sort_index()


def up_to(frame, day: date):
    return frame.loc[:pd.Timestamp(day)]


def trading_days(prices: pd.Series, after: date, until: date) -> list[date]:
    """Days in the period for which this price exists."""
    return [stamp.date() for stamp in prices.dropna().index if after < stamp.date() <= until]


def relative_strength(history: pd.DataFrame, after: date, until: date) -> list[dict]:
    """Relative strength on every US session of the period.

    The signal stays on until five sessions in a row are calm again. That count
    follows from the prices alone, so it is rebuilt from a year of history. The
    daily report instead adds one per run, whatever the date.
    """
    every_day = [s.date() for s in history[BENCHMARK].dropna().index if s.date() <= until]
    out = []
    with tempfile.TemporaryDirectory() as folder:
        latch = str(Path(folder) / "latch.json")
        for day in every_day[-WARM_UP:]:
            result = evaluate_relative_strength_signal(up_to(history, day), latch)
            if day > after:
                out.append({
                    "day": day,
                    "status": SEVERITY.get(result["overall_severity"], "Not fired"),
                    "calm_days": result["latch"]["recovery_streak"],
                    "latched": result["latch"]["latched"] == "red",
                    **{k: result[k] for k in ("skhx_5d_vs_spx_pp", "skhx_20d_vs_spx_pp",
                                              "mu_5d_vs_spx_pp", "mu_20d_vs_spx_pp")},
                })
    return out


def tape_alarm(frame: pd.DataFrame, benchmark: Optional[pd.Series], state: dict,
               until: date, late_phase: bool = True) -> tuple[list[dict], dict]:
    """The tape alarm on every SK Hynix session after the last one judged.

    `state` holds level, level_since and through (last session judged). The level
    rises at once and falls only through the rule's own release condition. "Since"
    is the date of the session, not of the run.
    """
    level = int(state.get("level", 0))
    since = state.get("level_since")
    through = date.fromisoformat(state["through"])
    out = []
    for day in trading_days(frame["close"], through, until):
        parts = compute_tcb_components(
            up_to(frame, day),
            sp_close=None if benchmark is None else up_to(benchmark, day),
            phase_late=late_phase)
        computed = compute_tcb_level(parts)
        release = parts["_deescalation"]
        calm = release["closes_above_ma50_streak_ok"] and release["dd_recovered"]
        new = computed if computed >= level or calm else level
        if new != level or not since:
            since = day.isoformat()
        level = new
        out.append({
            "day": day,
            "level": level,
            "action": ACTION_LABELS[level],
            "level_since": since,
            "computed_level": computed,
            "components": {k: v for k, v in parts.items() if not k.startswith("_")},
            "release": release,
        })
        through = day
    return out, {"level": level, "level_since": since, "through": through.isoformat()}


def phase(closes: pd.Series, state: dict, until: date,
          assessments_on: Callable[[date], list]) -> tuple[list[dict], dict]:
    """The cycle phase on every SK Hynix session after the last one judged.

    Both directions need the condition on two different trading days. The rule
    itself asks for two runs in a row to enter phase 5 and for one to leave it.
    `assessments_on(day)` gives the signals with the status they had that day.
    """
    state = dict(state)
    through = date.fromisoformat(state["through"])
    out = []
    for day in trading_days(closes, through, until):
        result = evaluate_phase_for_run(assessments_on(day), up_to(closes, day), state,
                                        PHASE_5_DETECTION, as_of=day)
        new = result_to_state_dict(result, state)
        if state.get("current_phase") == 5 and new["current_phase"] == 4 \
                and not state.get("way_back_seen_iso"):
            new = {**state, "way_back_seen_iso": day.isoformat(),
                   "last_summary_line": "Phase 5 maintained: conditions for going "
                                        "back to phase 4 met on one trading day"}
        else:
            new["way_back_seen_iso"] = None
        new["through"] = day.isoformat()
        new.pop("last_evaluated_iso", None)
        out.append({"day": day, "phase": new["current_phase"],
                    "changed": new["current_phase"] != state.get("current_phase", 4),
                    "met": [c.name for c in result.condition_evals if c.met]})
        state = new
    return out, state


def big_days(history: pd.DataFrame, names: list[str], after: date, until: date,
             limit: float = BIG_MOVER_THRESHOLD_PCT) -> list[dict]:
    """Every daily move of `limit` percent or more in the period, largest first."""
    found = []
    for name in names:
        if name not in history:
            continue
        moves = history[name].dropna().pct_change() * 100
        found += [{"name": name, "day": stamp.date(), "pct": float(move)}
                  for stamp, move in moves.items()
                  if after < stamp.date() <= until and abs(move) >= limit]
    return sorted(found, key=lambda m: -abs(m["pct"]))


def change_since(prices: pd.Series, start: date, end: date) -> Optional[float]:
    """Percent change between the closes in force on two dates."""
    then, now = (up_to(prices.dropna(), day) for day in (start, end))
    if then.empty or now.empty or then.iloc[-1] == 0:
        return None
    return float((now.iloc[-1] / then.iloc[-1] - 1) * 100)
