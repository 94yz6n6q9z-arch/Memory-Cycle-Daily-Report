"""Every status of the period, final before a sentence is written.

One order, always the same: the signals that need reading (ask.py), those that
follow from figures, the composites that build on both, and last the tape alarm
and the cycle phase. The store of reasons is updated at the very end, so it says
what the report says.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Callable, Optional

from src.analysis import capex_ledger
from src.analysis.capex_ledger import LEDGER_UPDATE_RE, _norm_period
from src.analysis.competitor_aggregator import aggregate_competitor_extractions
from src.analysis.competitor_scoring import compute_competitor_snapshot
from src.analysis.computed_verdicts import REVERSAL_GATED_IDS, evaluate_capex_ocf, evaluate_pe
from src.config import HYPERSCALERS
from src.fast_tier import _ingest_capex_guidance_evidence as note_spending_plans
from src.state import (
    EvidenceEntry, IndicatorEvidence, load_indicator_evidence_store, save_indicator_evidence_store,
)
from src.weekly import analysts, ask, captive, changes, contracts, cycle, dram, history, readings, replay
from src.weekly.before import Before
from src.weekly.catalog import (
    BEATS, BELOW_LAST_YEAR, CAPTIVE, CATALOG, DRAM, ESTIMATES, FIRST_FALL, INSIDERS, LABEL, PLATEAU, RIVALS, SPREAD, TIER,
)
from src.weekly.changes import Step
from src.weekly.collect import Harvest, Log
from src.weekly.layout import day_text
from src.weekly.model import FIRED, NOT_FIRED, Captive, Contract, Crowd, Dram, Move, Signal, in_order
from src.weekly.period import Period
from src.weekly.stories import Story, cloud_calls
from src.weekly.writer import Note

logger = logging.getLogger(__name__)

MAKERS = {"7A": "CXMT", "7B": "Samsung", "7C": "Micron", "7D": "HBF"}
SAME_CALL = timedelta(days=14)      # sources date one and the same earnings call differently
A_WEEK = timedelta(days=7)
# Versions of the rules. The first report with new ones judges the last report by them (judge), once.
# 2 (28 December 2026): analyst houses have a memory (analysts.py), and the end of a boom has a rule of its own (cycle.py).
# 3 (2 January 2027): a contract price that comes down to the spot price ends nothing (dram.to_reach).
HOUSES, PRICES = 2, 3
RULES = PRICES


@dataclass
class Found:
    """One signal over the period: its status by day and the figure behind it."""
    steps: list[Step] = field(default_factory=list)     # empty: no new value, the last status stays
    line: str = ""                                      # where it stands
    fresh: str = ""                                     # what the week changed in the figure
    note: Note = field(default_factory=lambda: Note(""))
    decided_by: Optional[Story] = None


@dataclass
class Outcome:
    signals: list[Signal]
    moves: list[Move]
    notes: dict[str, Note]              # what the writer is told about each signal
    decided: dict[str, Story]           # the evidence behind a change
    dram: Dram
    crowds: list[Crowd]                 # the analyst houses: all three stocks together, then each
    phase_days: list[dict]
    phase: dict
    alarm_days: list[dict]
    alarm: dict
    captive: Captive


def judge(period: Period, before: Before, harvest: Harvest, stories: list[Story],
          mobile: Optional[str], meter, log: Log) -> Outcome:
    """`mobile`: direction of the LPDDR contract prices, from dram.fetch_prices."""
    store = load_indicator_evidence_store()
    acts = analysts.read()
    if before.daily or before.rules < PRICES:
        _start_prices(before, log)
    if before.daily:
        _put_right(before, store, log)
    if before.rules < HOUSES:
        _start_rules(before, harvest, acts, log)
    for signal_id in set(store) & set(before.statuses):     # one last status, that of the last report
        store[signal_id].current_status = before.statuses[signal_id]
    note_spending_plans(store, f"{harvest.now:%Y-%m-%d}")
    calls = cloud_calls(period.end, harvest.results)
    verdicts = ask.ask(stories, before.statuses, store, period, meter, calls, before.stands)
    for story in (v.doubt for v in verdicts.values() if v.doubt):
        story.printable = False         # what is too thin for a status is too thin for the news as well

    found = {i: _read(v, period) for i, v in verdicts.items()}
    picture = dram.picture(period.end, period.after, before.dram)
    log.say(contracts.missing(period.end))
    log.say(dram.gaps(period.end))
    price = picture.contract
    found[DRAM] = Found(dram.steps(period), readings.dram_price(picture), readings.dram_change(picture))
    found[SPREAD] = Found(dram.spread(period), readings.spread(picture), readings.spread_change(picture))
    _measured(found[FIRST_FALL], price.in_a_month, readings.contract_price(price), price, period)
    _measured(found[BELOW_LAST_YEAR], price.in_a_year, readings.against_last_year(price), price, period)
    found[FIRST_FALL].fresh = readings.contract_change(price, picture.contract_before)
    found[ESTIMATES], crowds = _houses(acts, before, period, log)
    found["t2_pe_compressed"] = _price_earnings(harvest, before, period)
    found["t2_hyperscaler_capex_revenue"] = _cash_flow(harvest, before.carry.cash, period, log)
    found["t3_relative_strength"] = _strength(harvest, period)
    found[PLATEAU] = _levelling_off(verdicts[PLATEAU], calls, harvest, period, log)
    if harvest.sales:
        found[INSIDERS].line = readings.share_sale(harvest.sales[0])
    if harvest.beats:
        found[BEATS].line = readings.beats(harvest.beats)
    found[RIVALS] = _rivals(period)
    found[CAPTIVE], ratio = _captive_ratio(mobile, before.carry.captive, period)

    def on(day: date) -> dict[str, str]:
        """The status of every signal on the evening of `day`."""
        out = dict(before.statuses)
        for signal_id, f in found.items():
            for step in f.steps:
                if step.day <= day:
                    out[signal_id] = step.status
        return out
    alarm_days, alarm = replay.tape_alarm(harvest.tape, harvest.benchmark, before.carry.alarm, period.end,
                                          closes=_long(harvest))
    failed = sorted({d["parabola_failed"] for d in alarm_days if d.get("parabola_failed")})
    if failed:
        log.say("The parabola mode of the circuit breaker could not be computed this week "
                f"({', '.join(failed)}). The tape alarm decided alone.")
    phase_days, phase = cycle.phase(harvest.closes[replay.MAIN], before.carry.phase, period.end, on,
                                    _levels(alarm_days, before.alarm))

    now, signals, moves = on(period.end), [], []
    for signal_id in CATALOG:
        was, f = before.statuses.get(signal_id), found[signal_id]
        steps = changes.moves(signal_id, was, f.steps) if was else []
        since = steps[-1].day if steps else before.since.get(signal_id)
        status = now.get(signal_id, NOT_FIRED)
        stand = before.stands.get(signal_id, "") if status == was else ""
        signals.append(Signal(signal_id, status, was, since, f.line, f.fresh, stand))
        moves += steps
    moves.sort(key=lambda m: (-TIER[m.id], m.day))
    remember(store, signals, moves, period)
    return Outcome(
        signals=in_order(signals), moves=moves,
        notes={i: _note(f.note, verdicts.get(i), before.carry.notes.get(i, "")) for i, f in found.items()},
        decided={m.id: found[m.id].decided_by for m in moves if found[m.id].decided_by},
        dram=picture, crowds=crowds, phase_days=phase_days, phase=phase,
        alarm_days=alarm_days, alarm=alarm, captive=ratio)


def _start_prices(before: Before, log: Log) -> None:
    """Both signals about prices start from what their rule says about the day of the last report.

    What only another rule changes is no news of this week. The daily report judged by TrendForce's forecast for a quarter,
    and the second trial took “Spot/contract inverted” back although nothing had reversed.
    """
    for signal_id, rule in ((DRAM, dram.steps), (SPREAD, dram.spread)):
        printed = before.statuses[signal_id]
        status, since = dram.standing(rule, before.end)
        if before.daily or status != printed:
            before.statuses[signal_id], before.since[signal_id] = status, since
        if status != printed:
            log.say(f"{LABEL[signal_id]} on {day_text(before.end)}: {status} "
                    + (f"by the monthly contract price, {printed} in the daily report, which goes by a forecast."
                       if before.daily else f"by the corrected rule, {printed} in the last report."))


def _put_right(before: Before, store: dict[str, IndicatorEvidence], log: Log) -> None:
    """Also for the first weekly report. The daily one once took a signal back although nothing had reversed. It blocks
    that since v3.47.0, but the wrong status stayed. A step back without a reversal does not count, so the signal starts
    as fired, and that is no news of this week either."""
    for signal_id in REVERSAL_GATED_IDS:
        daily, entry = before.statuses.get(signal_id), store.get(signal_id)
        steps = [e for e in (entry.evidence_log if entry else []) if " -> " in e.value]
        if steps and daily != FIRED and f"{FIRED} -> " in steps[-1].value and "REVERSAL" not in steps[-1].value:
            before.statuses[signal_id] = FIRED
            before.since[signal_id] = date.fromisoformat(entry.fired_since) if entry.fired_since else None
            on = day_text(date.fromisoformat(steps[-1].date), weekday=False)
            log.say(f"{LABEL[signal_id]} on {day_text(before.end)}: {FIRED}, {daily} in the daily report, which "
                    f"stepped back on {on} although nothing had reversed.")


def _start_rules(before: Before, harvest: Harvest, acts: list[analysts.Act], log: Log) -> None:
    """For the first report with new rules. What they say about the time before is no news of this week, so the last
    report is judged anew: the analyst houses from their memory, the tape alarm and the phase played back from the
    first signals on record."""
    record = history.read()
    if not record or len(acts) < analysts.FEWEST:
        return                                  # without the past nothing can be played back
    begin = before.end - analysts.YEAR
    first = analysts.judge(analysts.stand(acts, begin))
    houses = analysts.steps(acts, first.status, analysts.who(first), begin, before.end)
    old, moved = before.statuses[ESTIMATES], changes.moves(ESTIMATES, first.status, houses)
    before.statuses[ESTIMATES] = houses[-1].status
    before.since[ESTIMATES] = moved[-1].day if moved else None
    before.turned = analysts.who(analysts.judge(analysts.stand(acts, before.end)))
    before.stands.pop(ESTIMATES, None)          # it counts in the old points

    days, before.carry.alarm = replay.tape_alarm(
        harvest.tape, harvest.benchmark, {"level": 0, "level_since": None, "through": begin.isoformat()}, before.end,
        closes=_long(harvest))
    before.alarm = int(before.carry.alarm["level"])
    before.alarm_since = date.fromisoformat(before.carry.alarm["level_since"])
    of_day, called = {step.day: step.status for step in houses}, before.phase_since
    _, state = cycle.phase(
        harvest.closes[replay.MAIN], {**before.carry.phase, "current_phase": 4, "through": record[0][0].isoformat()},
        before.end, lambda day: {**history.on(record, day), ESTIMATES: of_day.get(day, first.status)}, _levels(days, 0))
    before.carry.phase, before.phase = state, int(state["current_phase"])
    began = state.get("phase_5_detected_date_iso")
    before.phase_since = date.fromisoformat(began) if began else None
    text = f"New rules since this report, played back over the past. {LABEL[ESTIMATES]}: {houses[-1].status}"
    if before.since[ESTIMATES]:
        text += f" since {day_text(before.since[ESTIMATES], weekday=False)}"
    text += f" ({old} by the old points)."
    if before.phase == 5 and called and called != before.phase_since:
        text += (f" Phase 5: called on {day_text(before.phase_since, weekday=False)}, by the old rule on "
                 f"{day_text(called, weekday=False)}.")
    if before.alarm:
        text += f" The tape alarm would have stood at this level since {day_text(before.alarm_since, weekday=False)}."
    log.say(text)


def _levels(days: list[dict], before: int) -> Callable[[date], int]:
    """The level of the circuit breaker on the evening of any day: that of the tape alarm, or in parabola mode that of
    the Parabola Circuit Breaker."""
    return lambda day: next((d["level"] for d in reversed(days) if d["day"] <= day), before)


def _long(harvest: Harvest):
    """The longest history of SK Hynix closes at hand, for the parabola mode: its brand needs a 3-year high."""
    return harvest.long if harvest.long is not None else harvest.closes[replay.MAIN].dropna()


# ------------------------------------------------------------ read by the model

def _read(verdict: ask.Verdict, period: Period) -> Found:
    """A change is dated by the item that decided it, if that is from the period."""
    item = verdict.decided_by
    day = item.day if item and period.contains(item.day) else period.end
    sentences = [t if t.endswith((".", "!", "?")) else f"{t}." for t in (verdict.summary, *verdict.reasons) if t]
    note = Note(" ".join(sentences), verdict.change, verdict.rests)
    reason = verdict.change or verdict.summary
    return Found([Step(day, verdict.status, reason, verdict.reversal)], note=note, decided_by=item)


def _note(note: Note, verdict: Optional[ask.Verdict], old: str) -> Note:
    """`old`: the last assessment. It stays if nothing new was read or a change did not hold."""
    if verdict and (verdict.held or not verdict.asked):
        return Note(old, verdict.held)
    return replace(note, file=old) if verdict else note


def _measured(found: Found, change: Optional[float], line: str, price: Contract, period: Period) -> None:
    """A lower contract price fires the signal, whatever the reading makes of the news. The rest, such as lower HBM
    contracts or the end of a fall, only the reading can say.

    The reason is the figure. In the second trial the reading had taken “the first-ever decline” from a headline.
    """
    found.line = line
    if (change or 0) < 0:
        day = price.known if period.contains(price.known) else period.end
        if found.steps and found.steps[-1].status == FIRED:
            day = found.steps[-1].day           # that of the story which reported it first
        else:
            found.decided_by = None
        found.steps = [Step(day, FIRED, line)]


# --------------------------------------------------------------- from figures

def _houses(acts: list[analysts.Act], before: Before, period: Period, log: Log) -> tuple[Found, list[Crowd]]:
    """The analyst houses. Without their memory nobody can say where they stand, so the last status stays."""
    view = analysts.stand(acts, period.end)
    crowds = [analysts.judge(view, stock) for stock in ("", *analysts.STOCKS.values())]
    if crowds[0].known < analysts.FEWEST:
        log.missing("the memory of the analyst houses")
        return Found(), []
    steps = analysts.steps(acts, before.statuses[ESTIMATES], before.turned, period.after, period.end)
    crowds[0].status = steps[-1].status
    line = analysts.reason(crowds[0])
    return Found(steps, line, note=Note(f"{line}.")), crowds


def _price_earnings(harvest: Harvest, before: Before, period: Period) -> Found:
    """A company without a live value keeps its last one, so a gap cannot turn the signal off."""
    values = {**before.carry.pe, **harvest.pe}
    if not values:
        return Found()
    as_of = None if set(harvest.pe) == set(values) else before.carry.pe_day
    tickers = {name: ticker for ticker, name in analysts.STOCKS.items()}
    status = evaluate_pe({"forward_pe": {tickers[name]: v for name, v in values.items()}})["status"]
    line = readings.price_earnings(values, as_of)
    return Found([Step(period.end, status, line)] if harvest.pe else [], line,
                 readings.last_time(readings.each(values), readings.each(before.carry.pe)))


def _cash_flow(harvest: Harvest, last: Optional[float], period: Period, log: Log) -> Found:
    mean = spent(harvest)
    if mean is None:
        log.missing("cash flow of the cloud companies")
        return Found()
    status = evaluate_capex_ocf({"mean_capex_ocf_ratio_2q": mean / 100})["status"]
    line = readings.cash_flow(mean)
    return Found([Step(period.end, status, line)], line,
                 readings.last_time(f"{mean:.0f}%", f"{last:.0f}%" if last else ""),
                 Note("By company: " + ", ".join(
                     f"{c} {v:.0f}%" for c, v in sorted(harvest.cash.items(), key=lambda c: -c[1])) + "."))


def spent(harvest: Harvest) -> Optional[float]:
    """Mean of the four large cloud companies. Only with all four: one that is missing would shift it."""
    return sum(harvest.cash.values()) / len(HYPERSCALERS) if set(harvest.cash) == set(HYPERSCALERS) else None


def _strength(harvest: Harvest, period: Period) -> Found:
    """From one week earlier on, to show the figures of the last report as well."""
    every = replay.relative_strength(harvest.closes, period.after - A_WEEK, period.end)
    days = [d for d in every if d["day"] > period.after]
    if not days:
        return Found()

    def points(d: dict) -> dict[str, tuple[float, float]]:
        both = {"SK Hynix": (d["skhx_5d_vs_spx_pp"], d["skhx_20d_vs_spx_pp"]),
                "Micron": (d["mu_5d_vs_spx_pp"], d["mu_20d_vs_spx_pp"])}
        return {stock: v for stock, v in both.items() if None not in v}
    steps = [Step(d["day"], d["status"], readings.strength(points(d), d["status"], d["calm_days"])) for d in days]
    old = [readings.gaps(points(d)) for d in every if d["day"] <= period.after]
    return Found(steps, steps[-1].reason, readings.last_time(readings.gaps(points(days[-1])), *old[-1:]))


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
    fresh = " ".join(plans[c] for c in new)
    return Found([Step(day, status, fresh or " ".join(plans.values()))],
                 readings.levelling_off(holding), fresh, Note(" ".join(plans.values())), item)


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
    line = readings.competitors({MAKERS[s.sub_id]: s.estimated_eps_impact_pct for s in snapshot.subs})
    note = "; ".join(f"{MAKERS[s.sub_id]}: {s.status}. {s.current_state_summary}" for s in snapshot.subs)
    return Found([Step(period.end, snapshot.composite_status, line)], line, note=Note(note))


def _captive_ratio(mobile: Optional[str], before: Optional[int], period: Period) -> tuple[Found, Captive]:
    now, ratio = captive.judge(mobile, before, period.end)
    line, last = f"{ratio.score} of 100", "" if before is None else f"{before} of 100"
    return Found([Step(period.end, now["status"], line)], line, readings.last_time(line, last),
                 Note(now["status_reasoning"])), ratio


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
                value=f"{m.before} → {m.after}: " + (f"REVERSAL: {m.reversal}" if m.reversal else m.reason),
                reversal_condition=CATALOG[s.id].ends if m.after == FIRED else CATALOG[s.id].fires))
    save_indicator_evidence_store(store)
    logger.info("signals: " + (", ".join(f"{m.id} {m.before} → {m.after} ({day_text(m.day)})" for m in moves)
                               or "no change"))
