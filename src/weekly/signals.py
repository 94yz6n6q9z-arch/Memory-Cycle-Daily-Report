"""Every status of the period, final before a sentence is written.

One order, always the same: the signals that need reading (ask.py), those that
follow from figures, the composites that build on both, and last the tape alarm
and the cycle phase. The store of reasons is updated at the very end, so it says
what the report says.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Optional

from src.analysis import capex_ledger
from src.analysis.adr_aggregator import aggregate_adr_extractions
from src.analysis.adr_event_tracking import compute_adr_snapshot, cycle_phase_4_late_from_indicators
from src.analysis.capex_ledger import LEDGER_UPDATE_RE, _norm_period
from src.analysis.competitor_aggregator import aggregate_competitor_extractions
from src.analysis.competitor_scoring import compute_competitor_snapshot
from src.analysis.computed_verdicts import evaluate_capex_ocf, evaluate_pe
from src.analysis.dhcr import compute_dhcr_snapshot
from src.analysis.dhcr_accelerator_aggregator import aggregate_accelerator_extractions
from src.analysis.dhcr_arch_aggregator import aggregate_arch_extractions
from src.analysis.dhcr_revenue_aggregator import aggregate_revenue_extractions
from src.config import HYPERSCALERS
from src.data.prices import compute_hbm_price_trend
from src.fast_tier import _ingest_capex_guidance_evidence as note_spending_plans
from src.state import (
    EvidenceEntry, IndicatorEvidence, load_indicator_evidence_store, save_dhcr_state,
    save_indicator_evidence_store,
)
from src.weekly import analysts, ask, changes, dram, readings, replay
from src.weekly.before import CAPTIVE, Before
from src.weekly.catalog import CATALOG, TIER
from src.weekly.changes import Step
from src.weekly.collect import Harvest, Log
from src.weekly.layout import day_text
from src.weekly.model import FIRED, NOT_FIRED, Dram, Move, Signal, in_order
from src.weekly.period import Period
from src.weekly.stories import Story, cloud_calls
from src.weekly.writer import Note

logger = logging.getLogger(__name__)

RIVALS = {"7A": "CXMT", "7B": "Samsung", "7C": "Micron", "7D": "HBF"}
SAME_CALL = timedelta(days=14)      # sources date one and the same earnings call differently


@dataclass
class Found:
    """One signal over the period: its status by day and the figure behind it."""
    steps: list[Step] = field(default_factory=list)     # empty: no new value, the last status stays
    line: readings.Line = ("", "")
    note: Note = field(default_factory=lambda: Note(""))
    decided_by: Optional[Story] = None


@dataclass
class Outcome:
    signals: list[Signal]
    moves: list[Move]
    notes: dict[str, Note]              # what the writer is told about each signal
    decided: dict[str, Story]           # the evidence behind a change
    dram: Dram
    scores: dict[str, tuple[float, float]]
    phase_days: list[dict]
    phase: dict
    alarm_days: list[dict]
    alarm: dict
    captive: int


def judge(period: Period, before: Before, harvest: Harvest, stories: list[Story],
          mobile: Optional[str], meter, log: Log) -> Outcome:
    """`mobile`: direction of the LPDDR contract prices, from dram.fetch_prices."""
    store = load_indicator_evidence_store()
    for signal_id in set(store) & set(before.statuses):     # one last status, that of the last report
        store[signal_id].current_status = before.statuses[signal_id]
    note_spending_plans(store, f"{harvest.now:%Y-%m-%d}")
    calls = cloud_calls(period.end, harvest.results)
    verdicts = ask.ask(stories, before.statuses, store, period, meter, calls)

    found = {i: _read(v, period) for i, v in verdicts.items()}
    picture = dram.picture(period.end, period.after, before.dram)
    log.say(dram.gaps(period.end))
    found["t1_spot_decline"] = Found(dram.steps(period, before.dram), readings.dram_price(picture))
    scores = analysts.balance(harvest.actions, period.end)
    found["t2_eps_revisions"] = _estimates(harvest, scores, period)
    found["t2_pe_compressed"] = _price_earnings(harvest, before, period)
    found["t2_hyperscaler_capex_revenue"] = _cash_flow(harvest, period, log)
    found["t3_relative_strength"] = _strength(harvest, period)
    found[ask.PLATEAU] = _levelling_off(verdicts[ask.PLATEAU], calls, harvest, period, log)
    found["t1_competitor_dynamics"] = _rivals(period)
    found[CAPTIVE], captive = _captive_ratio(mobile, before.carry.captive, period)

    def on(day: date) -> dict[str, str]:
        """The status of every signal on the evening of `day`."""
        out = dict(before.statuses)
        for signal_id, f in found.items():
            for step in f.steps:
                if step.day <= day:
                    out[signal_id] = step.status
        return out
    found["t1_us_adr_event"] = _listing(on(period.end), captive, period)

    alarm_days, alarm = replay.tape_alarm(harvest.tape, harvest.benchmark, before.carry.alarm, period.end)
    phase_days, phase = replay.phase(harvest.closes[replay.MAIN], before.carry.phase, period.end,
                                     lambda day: _assessments(on(day)))

    now, signals, moves = on(period.end), [], []
    for signal_id in CATALOG:
        was, f = before.statuses.get(signal_id), found[signal_id]
        steps = changes.moves(signal_id, was, f.steps) if was else []
        since = steps[-1].day if steps else before.since.get(signal_id)
        signals.append(Signal(signal_id, now.get(signal_id, NOT_FIRED), was, since, *f.line))
        moves += steps
    moves.sort(key=lambda m: (-TIER[m.id], m.day))
    remember(store, signals, moves, period)
    return Outcome(
        signals=in_order(signals), moves=moves,
        notes={i: Note(before.carry.notes.get(i, "")) if i in verdicts and not verdicts[i].asked else f.note
               for i, f in found.items()},
        decided={m.id: found[m.id].decided_by for m in moves if found[m.id].decided_by},
        dram=picture, scores=scores, phase_days=phase_days, phase=phase,
        alarm_days=alarm_days, alarm=alarm, captive=captive)


def _assessments(statuses: dict[str, str]) -> list[SimpleNamespace]:
    return [SimpleNamespace(id=i, tier=TIER[i], current_status=s) for i, s in statuses.items() if i in TIER]


# ------------------------------------------------------------ read by the model

def _read(verdict: ask.Verdict, period: Period) -> Found:
    """A change is dated by the item that decided it, if that is from the period."""
    item = verdict.decided_by
    day = item.day if item and period.contains(item.day) else period.end
    note = Note(" ".join([verdict.summary, *verdict.reasons]).strip(), verdict.change)
    reason = verdict.change or verdict.summary
    return Found([Step(day, verdict.status, reason, verdict.reversal)], note=note, decided_by=item)


# --------------------------------------------------------------- from figures

def _estimates(harvest: Harvest, scores: dict, period: Period) -> Found:
    if not harvest.actions:
        return Found()
    steps = analysts.steps(harvest.actions, period.after, period.end)
    return Found(steps, readings.estimates(scores, steps[-1].status), Note(steps[-1].reason + "."))


def _price_earnings(harvest: Harvest, before: Before, period: Period) -> Found:
    """A company without a live value keeps its last one, so a gap cannot turn the signal off."""
    values = {**before.carry.pe, **harvest.pe}
    if not values:
        return Found()
    as_of = None if set(harvest.pe) == set(values) else before.carry.pe_day
    tickers = {name: ticker for ticker, name in analysts.STOCKS.items()}
    status = evaluate_pe({"forward_pe": {tickers[name]: v for name, v in values.items()}})["status"]
    line = readings.price_earnings(values, as_of, status)
    return Found([Step(period.end, status, line[0])] if harvest.pe else [], line)


def _cash_flow(harvest: Harvest, period: Period, log: Log) -> Found:
    """Judged only with all four companies: one that is missing would shift the mean."""
    if set(harvest.cash) != set(HYPERSCALERS):
        log.missing("cash flow of the cloud companies")
        return Found()
    mean = sum(harvest.cash.values()) / len(harvest.cash)
    status = evaluate_capex_ocf({"mean_capex_ocf_ratio_2q": mean / 100})["status"]
    line = readings.cash_flow(mean, dict(sorted(harvest.cash.items(), key=lambda c: -c[1])), status)
    return Found([Step(period.end, status, line[0])], line)


def _strength(harvest: Harvest, period: Period) -> Found:
    days = replay.relative_strength(harvest.closes, period.after, period.end)
    if not days:
        return Found()

    def line(d: dict) -> readings.Line:
        gaps = {"SK Hynix": (d["skhx_5d_vs_spx_pp"], d["skhx_20d_vs_spx_pp"]),
                "Micron": (d["mu_5d_vs_spx_pp"], d["mu_20d_vs_spx_pp"])}
        return readings.strength({k: v for k, v in gaps.items() if None not in v}, d["status"], d["calm_days"])
    return Found([Step(d["day"], d["status"], line(d)[0]) for d in days], line(days[-1]))


def _levelling_off(verdict: ask.Verdict, calls: list[Story], harvest: Harvest, period: Period, log: Log) -> Found:
    """The reading only finds the figures. The status follows from the ledger, as in the daily report."""
    ledger = capex_ledger.load_ledger()
    old = {c: dict(ledger.get(c) or {}) for c in capex_ledger.COMPANIES}
    days = {c: {s.day.isoformat() for s in calls if s.title.startswith(c)}
            | {d.isoformat() for d in harvest.results.get(HYPERSCALERS[c], []) if d <= period.end}
            for c in capex_ledger.COMPANIES}
    lines, doubtful = agreed(verdict.texts, ledger)
    if capex_ledger.apply_ledger_updates(lines, ledger, today=period.end.isoformat(), calendar_dates=days):
        capex_ledger.save_ledger(ledger)
    if doubtful:
        log.say(f"Spending plans of {' and '.join(doubtful)}: two readings gave different figures, "
                "so the older ones stay in use.")

    status = capex_ledger.evaluate_plateau(ledger)["status"]
    holding = [c for c in capex_ledger.COMPANIES
               if capex_ledger.company_stance(ledger.get(c) or {})[0] in ("stable", "cutting")]
    plans = readings.spending_plans({c: ledger.get(c) or {} for c in capex_ledger.COMPANIES})
    new = [c for c in capex_ledger.COMPANIES if (ledger.get(c) or {}) != old[c]]
    item = next((s for s in sorted(calls, key=lambda s: s.day, reverse=True) if s.title.startswith(tuple(new))),
                None) if new else None
    day = item.day if item and period.contains(item.day) else period.end
    return Found([Step(day, status, " ".join(plans[c] for c in new) or " ".join(plans.values()))],
                 readings.levelling_off(holding, status), Note(" ".join(plans.values())), item)


def agreed(texts: list[str], ledger: dict[str, dict]) -> tuple[list[str], list[str]]:
    """New spending plans that every reading gives with the same figures, and companies with doubts.

    The question shows the newest calls every week. A call that is in the ledger
    already must not count again as a new, unchanged plan.
    """
    found = []
    for text in texts:
        plans = {}
        for m in LEDGER_UPDATE_RE.finditer(text.replace("LEDGER_UPDATE", "\nLEDGER_UPDATE")):
            company, period = m["company"].title(), _norm_period(m["period"])
            if not _known(ledger.get(company) or {}, period, m["event_date"]):
                plans[(company, period, float(m["low"]), float(m["high"] or m["low"]))] = m[0]
        found.append(plans)
    if not found:
        return [], []
    same = [key for key in found[0] if all(key in plans for plans in found)]
    sure = {company for company, *_ in same}
    return [found[0][key] for key in same], sorted({key[0] for plans in found for key in plans} - sure)


def _known(plan: dict, period: str, call: str) -> bool:
    if not plan.get("event_date") or _norm_period(plan.get("period", "")) != period:
        return False
    try:
        return abs(date.fromisoformat(call) - date.fromisoformat(plan["event_date"])) <= SAME_CALL
    except ValueError:                  # no real date: nothing to rely on
        return True


# ----------------------------------------------------------------- composites

def _rivals(period: Period) -> Found:
    aggregate_competitor_extractions(newest_first=True)
    snapshot = compute_competitor_snapshot()
    parts = {RIVALS[s.sub_id]: s.estimated_eps_impact_pct for s in snapshot.subs}
    line = readings.competitors(parts, snapshot.composite_status)
    note = "; ".join(f"{RIVALS[s.sub_id]}: {s.status}. {s.current_state_summary}" for s in snapshot.subs)
    return Found([Step(period.end, snapshot.composite_status, line[0])], line, Note(note))


def _captive_ratio(mobile: Optional[str], before: Optional[int], period: Period) -> tuple[Found, int]:
    for aggregate in (aggregate_arch_extractions, aggregate_accelerator_extractions, aggregate_revenue_extractions):
        aggregate()
    snapshot = compute_dhcr_snapshot(extraction_log_signals=[], lpddr_contract_direction=mobile,
                                     hbm_price_trend=compute_hbm_price_trend(lookback_days=90))
    save_dhcr_state(asdict(snapshot))
    line = readings.captive_ratio(snapshot.position_score, before)
    return Found([Step(period.end, snapshot.status, line[0])], line, Note(snapshot.status_reasoning)), \
        snapshot.position_score


def _listing(statuses: dict[str, str], captive: int, period: Period) -> Found:
    """After all others: a listing at the peak of the cycle counts more, and they say where the cycle is."""
    aggregate_adr_extractions()
    late = cycle_phase_4_late_from_indicators(_assessments(statuses), {"position_score": captive})
    snapshot = compute_adr_snapshot(cycle_phase_4_late=late)
    line = readings.listing(snapshot.lifecycle_phase, snapshot.peak_coincidence_active)
    return Found([Step(period.end, snapshot.composite_status, line[0])], line)


# ------------------------------------------------------------ store of reasons

def remember(store: dict[str, IndicatorEvidence], signals: list[Signal], moves: list[Move], period: Period) -> None:
    """Final statuses and the reasons of the changes, with what would undo them."""
    today = period.end.isoformat()
    for s in signals:
        entry = store.setdefault(s.id, IndicatorEvidence(s.id, s.status, None, today))
        entry.current_status, entry.last_updated = s.status, today
        for m in (m for m in moves if m.id == s.id and not m.undone):
            if m.before == NOT_FIRED:
                entry.fired_since = m.day.isoformat()
            entry.evidence_log.append(EvidenceEntry(
                date=m.day.isoformat(), type="data_point", source="weekly report", persistence="live",
                value=f"{m.before} → {m.after}: {m.reversal or m.reason}",
                reversal_condition=CATALOG[s.id].ends if m.after == FIRED else CATALOG[s.id].fires))
    save_indicator_evidence_store(store)
    logger.info("signals: " + (", ".join(f"{m.id} {m.before} → {m.after} ({day_text(m.day)})" for m in moves)
                               or "no change"))
