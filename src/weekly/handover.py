"""Keeps the daily report ready to take over again.

The daily report continues from what its own last run saved: the statuses and
chances, the tape alarm, the cycle phase, and the latch of the relative-strength
rule. Every weekly report writes its results into those four files as well. So
when REPORT_CADENCE goes back to "daily", the next daily report carries on from
the last weekly one, and its rules against silent steps back compare with the
right status.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from src.analysis.phase_detector import PHASE_4_LABEL, PHASE_5_LABEL
from src.analysis.tape_circuit_breaker import TCB_STATE_FILE, run_tape_circuit_breaker
from src.fast_tier import _reanchor_bear_case as measure_from_here
from src.state import save_phase_state
from src.weekly import replay
from src.weekly.before import DAILY
from src.weekly.collect import Harvest
from src.weekly.model import Carry, Report

LATCH = Path("state/rel_strength_state.json")
PHASES = {4: PHASE_4_LABEL, 5: PHASE_5_LABEL}
ONLY_WEEKLY = ("through", "way_back_seen_iso")          # the daily phase rule does not know these


def save(report: Report, carry: Carry, harvest: Harvest) -> None:
    _statuses(report, carry, harvest)
    _alarm(carry, harvest)
    save_phase_state({k: v for k, v in carry.phase.items() if k not in ONLY_WEEKLY}
                     | {"last_evaluated_iso": carry.phase["through"]})
    days = replay.relative_strength(harvest.closes, report.period.after, report.period.end)
    if days:
        LATCH.write_text(json.dumps({"latched": "red" if days[-1]["latched"] else None,
                                     "recovery_streak": days[-1]["calm_days"]}), encoding="utf-8")


def _statuses(report: Report, carry: Carry, harvest: Harvest) -> None:
    """Names and explanations of the signals stay as the daily report wrote them. Its sentences go."""
    path = Path(DAILY)
    state = json.loads(path.read_text(encoding="utf-8"))
    summary, statuses = state["executive_summary"], {s.id: s.status for s in report.signals}
    cases = {f"{s.case}_case": SimpleNamespace(**{
        **summary[f"{s.case}_case"], "probability_pct": float(s.chance),
        "peak_window_start": s.window[0], "peak_window_end": s.window[1]}) for s in report.scenarios}
    measure_from_here(SimpleNamespace(executive_summary=SimpleNamespace(**cases)), harvest.closes)
    summary.update({name: vars(case) for name, case in cases.items()})
    counts = {tier: report.tier_count(tier) for tier in (1, 2, 3, 4)}
    summary.update(
        current_phase=report.phase, current_phase_label=PHASES[report.phase],
        tier_status_summary=" | ".join(f"T{t}: {on}/{of} fired ({partly} partial)"
                                       for t, (on, partly, of) in counts.items()),
        new_triggers_today=[], delta_from_prior_text="", executive_brief="",
        urgent_attention_needed=False, urgent_attention_text="")
    for item in state["indicator_assessments"]:
        item.update(current_status=statuses.get(item["id"], item["current_status"]),
                    where_we_stand=carry.notes.get(item["id"], ""),
                    latest_developments="", relevant_links=[], change_vs_prior="")
    state["saved_at_iso"] = carry.collected_at.isoformat()
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _alarm(carry: Carry, harvest: Harvest) -> None:
    """Level and date come from the weekly report. The daily rule adds the figures behind them itself."""
    TCB_STATE_FILE.write_text(json.dumps({k: carry.alarm[k] for k in ("level", "level_since")}), encoding="utf-8")
    benchmark = pd.Series(dtype=float) if harvest.benchmark is None else harvest.benchmark
    run_tape_circuit_breaker(harvest.tape, carry.alarm["through"], benchmark, phase_late=True)
