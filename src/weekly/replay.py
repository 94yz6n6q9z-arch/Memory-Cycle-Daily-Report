"""The fixed price rules, judged once per trading day instead of once per run.

The daily report judges its rules on the last close each run happens to see. A
weekly report would only ever see Fridays, so here every session since the last
report is played back in order, with the same rule functions the daily report
uses. A test checks that both ways give the same result when the daily report
runs exactly once per session.

Nothing here reads the clock, the network or the state folder.
"""
from __future__ import annotations

import logging
import tempfile
from datetime import date
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from src.analysis import parabola_circuit_breaker as parabola
from src.analysis.tape_circuit_breaker import (
    ACTION_LABELS,
    compute_tcb_components,
    compute_tcb_level,
)
from src.config import BIG_MOVER_THRESHOLD_PCT
from src.data.prices import evaluate_relative_strength_signal

MAIN = "SK Hynix"
BENCHMARK = "S&P 500"
SEVERITY = {"red": "Fired", "yellow": "Partially fired"}
WARM_UP = 250           # sessions; the relative-strength latch needs no memory beyond this
# The Parabola Circuit Breaker was chosen on this day, with the runs of 2025 and 2026 in view. A run branded before it
# is history: played back, those months show what the tape alarm said, not what a rule fitted to them would have said.
PARABOLA_FROM = date(2027, 1, 1)

logger = logging.getLogger(__name__)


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


def parabola_run(closes: pd.Series, benchmark: Optional[pd.Series], day: date) -> tuple[Optional[dict], str]:
    """What the Parabola Circuit Breaker says on the evening of `day`, if it decides then.

    It decides from the day SK Hynix is branded a parabola candidate until that run is over. Then its verdict comes
    back, else None. The second value says why it could not be computed: the tape alarm then decides alone, as before.
    """
    try:
        verdict = parabola.evaluate(up_to(closes, day), None if benchmark is None else up_to(benchmark, day))
    except Exception as error:                  # the tape alarm must not fall with it
        logger.exception("parabola rule of the circuit breaker")
        return None, type(error).__name__
    run = verdict.get("episode") or {}
    decides = verdict.get("regime") in ("live", "exited") and run.get("brand_date", "") >= PARABOLA_FROM.isoformat()
    return (verdict if decides else None), ""


def parabola_possible(closes: pd.Series, until: date) -> bool:
    """False if no day up to `until` can be the brand of a run that counts. Then nothing of it has to be computed."""
    try:
        past = pd.to_numeric(up_to(closes, until), errors="coerce").dropna()
        return bool(parabola.brand_days(past)[past.index >= pd.Timestamp(PARABOLA_FROM)].any())
    except Exception:                           # then every session is asked, and that step says what is wrong
        return True


def _run_figures(verdict: dict) -> dict:
    """The figures of the run that the page shows and the next report may need. Plain values, for the file."""
    run = verdict["episode"]
    number = lambda value: None if value is None else float(value)        # noqa: E731
    return {
        "state": verdict["regime"], "brand": run["brand_date"], "entry": number(run["entry"]),
        "first_stop": number(run["first_stop"]), "high": number(run["high"]), "high_day": run["high_date"],
        "stop": number(run["next_stop"] if verdict["regime"] == "live" else run["stop"]),       # for the next session; or the one the exit fell below
        "doubled": run["doubled_date"], "excused": list(run["excused"]),
        "exit_day": run["exit_date"], "exit_price": number(run["exit_price"]), "new_high": bool(run["new_high_since_exit"]),
        "run_high": number(run["run_high"]), "close": number(verdict["last_close"])}


def tape_alarm(frame: pd.DataFrame, benchmark: Optional[pd.Series], state: dict,
               until: date, late_phase: bool = True, closes: Optional[pd.Series] = None) -> tuple[list[dict], dict]:
    """The circuit breaker on every SK Hynix session after the last one judged.

    It is one circuit breaker with two modes. Normally the tape alarm decides: its level rises at once and falls only
    through the rule's own release condition. From the day SK Hynix is branded a parabola candidate until that run is
    over, the Parabola Circuit Breaker decides instead: no alarm while its stop holds, SELL once a close is below it.
    The tape alarm goes on counting behind it and decides again afterwards. The hand-over between the two is the
    function the daily report uses, so both reports say the same about every session.

    `state` holds level, level_since and through (last session judged). In parabola mode it also holds `own`, the
    level and date of the tape alarm itself, and `parabola`, the figures of the run. "Since" is the date of the
    session, not of the run. `closes`: a longer price history, because a brand needs a 3-year high. Without it the
    closes of `frame` are used.
    """
    own = state.get("own") or state
    level = int(own.get("level", 0))
    since = own.get("level_since")
    through = date.fromisoformat(state["through"])
    history = frame["close"] if closes is None else closes
    shown = {"level": int(state.get("level", 0)), "level_since": state.get("level_since"),
             **{k: state[k] for k in ("own", "parabola") if k in state}}     # without a new session nothing changes
    watch = parabola_possible(history, until)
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
        told = {
            "day": day,
            "level": level,
            "action": ACTION_LABELS[level],
            "level_since": since,
            "computed_level": computed,
            "components": {k: v for k, v in parts.items() if not k.startswith("_")},
            "release": release,
        }
        shown = {"level": level, "level_since": since}
        run, failed = parabola_run(history, benchmark, day) if watch else (None, "")
        if run:
            told = parabola.arbitrate(told, run)
            shown = {"level": told["level"], "level_since": told["level_since"],
                     "own": {"level": level, "level_since": since}, "parabola": _run_figures(run)}
        elif failed:
            told["parabola_failed"] = failed
        out.append(told)
        through = day
    return out, {"level": shown["level"], "level_since": shown["level_since"], "through": through.isoformat(),
                 **{k: shown[k] for k in ("own", "parabola") if k in shown}}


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
