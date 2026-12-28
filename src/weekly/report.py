"""Puts the finished figures together, has the sentences written and checks them.

`build` takes everything from the earlier steps and decides nothing. `write` asks
the writer, compares the text with the report and asks once more if something
does not fit. Sentences that still do not fit are left out. `carry` keeps what
the next run needs.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Optional

import pandas as pd

from src.analysis.phase_detector import compute_trailing_high
from src.analysis.tape_circuit_breaker import compute_tcb_components
from src.config import (ALL_TICKERS, BENCHMARKS, CORE_TICKERS, CYCLE_TROUGH_DATE, HYPERSCALERS, PHASE_5_DETECTION,
                        WIDER_BASKET)
from src.weekly import analysts, calendar, check, dram, layout, readings, replay, stories, writer
from src.weekly.ask import ASKED
from src.weekly.before import Before
from src.weekly.collect import Harvest, Log
from src.weekly.cost import Meter, text_of
from src.weekly.layout import day_text
from src.weekly.model import FIRED, Analyst, Carry, Event, Move, News, Price, Report, scenarios
from src.weekly.period import Period
from src.weekly.signals import Outcome
from src.weekly.stories import Story
from src.weekly.words import Words

logger = logging.getLogger(__name__)

TABLE = [*WIDER_BASKET, *BENCHMARKS]
COMPANIES = [*WIDER_BASKET, *HYPERSCALERS]          # single days of 4% or more
SHOWN = {"Samsung Electronics": "Samsung", "MSCI ACWI Semiconductor": "Chip index (SOX)",
         "Roundhill DRAM ETF": "DRAM ETF", "VanEck Semi ETF (SMH)": "Chip ETF (SMH)"}
CHART = pd.DateOffset(years=1)
LATE = 4                # days before the period in which a broker note may have come in late
NOTE = 600              # characters of an assessment kept for the next report


def build(period: Period, before: Before, harvest: Harvest, outcome: Outcome, found: list[Story],
          log: Log) -> Report:
    """`found`: everything read for the signals. The chances stay as they were until the text is written."""
    main = harvest.closes[replay.MAIN].dropna()
    close, high = float(main.iloc[-1]), float(main.max())
    high_day = main.idxmax().date()
    phase, level = int(outcome.phase["current_phase"]), int(outcome.alarm["level"])
    turned = [d for d in outcome.phase_days if d["changed"]]
    rose = next((d for d in outcome.alarm_days if d["day"].isoformat() == outcome.alarm["level_since"]), None)
    news, moves = _numbered(found, outcome, harvest.now.date())
    parts = compute_tcb_components(harvest.tape, sp_close=harvest.benchmark, phase_late=True)
    log.say(_old_prices(harvest.closes, period))
    log.say(calendar.gap(period.end))
    since = min(high_day - timedelta(days=30), (pd.Timestamp(period.end) - CHART).date())
    return Report(
        period=period, signals=outcome.signals, moves=moves,
        phase=phase, phase_before=before.phase,
        phase_since=turned[-1]["day"] if turned else before.phase_since,
        phase_reason=readings.phase_reason(turned[-1]) if turned and phase != before.phase else "",
        alarm_level=level, alarm_before=before.alarm,
        alarm_since=date.fromisoformat(outcome.alarm["level_since"]) if outcome.alarm["level_since"] else None,
        alarm_reason=readings.alarm_reason(rose["components"]) if rose and level > before.alarm else "",
        alarm_now=readings.alarm_parts(parts) if level else "",
        alarm_until=readings.alarm_release(level, close, parts["trend_break"].get("ma50"),
                                           parts["drawdown"]["peak_price"]),
        scenarios=scenarios(before.chances, before.windows, high, close, before.chances, before.windows),
        prices=_prices(harvest.closes, period),
        big_days=[{**d, "name": SHOWN.get(d["name"], d["name"])}
                  for d in replay.big_days(harvest.closes, COMPANIES, period.after, period.end)],
        main_closes=[(stamp.date(), float(v)) for stamp, v in main.items() if stamp.date() >= since],
        weeks=_weeks(main), high=high, high_day=high_day,
        dram=outcome.dram, dram_days=_spot(period.end), growths=dram.growths(period.end, outcome.dram.growth),
        news=news, analysts=_analysts(harvest, before, period), scores=outcome.scores,
        scores_before=before.scores or analysts.balance(harvest.actions, period.after),
        scores_week=analysts.balance(harvest.actions, period.end, 7),
        largest=analysts.weightiest(harvest.actions, period.end),
        gaps=outcome.gaps[max(outcome.gaps)] if outcome.gaps else {},
        gaps_fired=next((outcome.gaps[m.day] for m in outcome.moves
                         if m.id == "t3_relative_strength" and m.after == FIRED and not m.undone), {}),
        captive=outcome.captive, rivals=outcome.rivals, listing=outcome.listing,
        events=_events(harvest, period), distances=_distances(harvest, outcome, period.end))


def carry(period: Period, before: Before, harvest: Harvest, outcome: Outcome) -> Carry:
    """An assessment without new evidence is kept as it is, with the date it was made."""
    asked = {i.id for i in ASKED}
    notes = {}
    for signal_id, note in outcome.notes.items():
        if signal_id in asked and note.stand:
            old = before.carry.notes.get(signal_id)
            notes[signal_id] = old if note.stand == old else (
                f"Assessment of {day_text(period.end, year=True)}: {note.stand[:NOTE]}")
    pe = {**before.carry.pe, **harvest.pe}
    return Carry(collected_at=harvest.now, alarm=outcome.alarm, phase=outcome.phase, notes=notes, pe=pe,
                 pe_day=period.end if set(harvest.pe) == set(pe) else before.carry.pe_day,
                 captive=outcome.captive.score)


# -------------------------------------------------------------------- pieces

def _numbered(found: list[Story], outcome: Outcome, until: date) -> tuple[list[News], list[Move]]:
    """The printed news, and each change with the number of the item that decided it."""
    news = stories.printed(found, until, list(outcome.decided.values()))
    numbers = {(n.title, n.url): n.number for n in news}
    moves = []
    for m in outcome.moves:
        item = outcome.decided.get(m.id)
        number = numbers.get((item.title, item.url)) if item else None
        moves.append(replace(m, news=[number] if number else []))
    return news, moves


def _currency(name: str) -> str:
    ticker = ALL_TICKERS[name]
    return "" if ticker.startswith("^") else "₩" if ticker.endswith(".KS") else "$"


def _prices(closes: pd.DataFrame, period: Period) -> list[Price]:
    end = pd.Timestamp(period.end)
    spans = {"month": pd.DateOffset(months=1), "quarter": pd.DateOffset(months=3),
             "half": pd.DateOffset(months=6), "year": pd.DateOffset(years=1)}
    out = []
    for name in TABLE:
        series = closes[name].dropna() if name in closes else pd.Series(dtype=float)
        shown, currency = SHOWN.get(name, name), _currency(name)
        if series.empty:
            out.append(Price(shown, None, currency, None, None, note="no data", ticker=ALL_TICKERS[name]))
            continue
        changes = {k: replay.change_since(series, (end - span).date(), period.end) for k, span in spans.items()}
        out.append(Price(shown, float(series.iloc[-1]), currency, series.index[-1].date(),
                         replay.change_since(series, period.after, period.end), ticker=ALL_TICKERS[name], **changes))
    return out


def _old_prices(closes: pd.DataFrame, period: Period) -> str:
    """Names the prices that end before the last session of their market."""
    late: dict[str, list[str]] = {}
    for p in _prices(closes, period):
        due = period.kr_day if p.currency == "₩" or p.name == "KOSPI" else period.us_day
        if p.day is None or p.day < due:
            late.setdefault(f"end on {day_text(p.day)}" if p.day else "are missing", []).append(p.name)
    return " ".join(f"The prices of {', '.join(names)} {what}." for what, names in late.items())


def _weeks(main: pd.Series) -> list[tuple[date, float]]:
    """The last close of every week since the low of the cycle, for the long chart."""
    rows = {stamp.isocalendar()[:2]: (stamp.date(), float(v)) for stamp, v in main.items()
            if stamp >= pd.Timestamp(CYCLE_TROUGH_DATE)}
    return list(rows.values())


def _spot(end: date) -> list[tuple[date, float]]:
    """All saved spot prices, as in the daily chart."""
    return [(r.date, float(r.session_avg)) for r in dram.spot_rows(end).itertuples()]


def _analysts(harvest: Harvest, before: Before, period: Period) -> list[Analyst]:
    """Moves of the period, and those that came in too late for the last report."""
    moves = analysts.in_period(harvest.actions, period.after, period.end)
    if before.analysts is None:
        return moves
    seen = {(a.day, a.broker, a.stock, a.after) for a in before.analysts}
    late = analysts.in_period(harvest.actions, period.after - timedelta(days=LATE), period.after)
    return [a for a in late if (a.day, a.broker, a.stock, a.after) not in seen] + moves


def _events(harvest: Harvest, period: Period) -> list[Event]:
    """From the day of collection on, so that a late report shows nothing that has passed."""
    day = max(period.end, harvest.now.date() - timedelta(days=1))
    confirmed = {ticker: min(d for d in days if d > day) for ticker, days in harvest.results.items()
                 if any(d > day for d in days)}
    return calendar.coming(day, confirmed)


def _distances(harvest: Harvest, outcome: Outcome, end: date) -> list[str]:
    main = harvest.closes[replay.MAIN].dropna()
    close = float(main.iloc[-1])
    top = compute_trailing_high(main, PHASE_5_DETECTION["trailing_high_window_days"], as_of=end)
    on = [s for s in outcome.signals if s.status == FIRED]
    first = outcome.phase.get("condition_a_first_seen_iso")
    return readings.phase_step(
        int(outcome.phase["current_phase"]), sum(s.tier == 3 for s in on), close, top["high_price"],
        top["days_since_high"], any(s.id == "t2_eps_revisions" for s in on),
        date.fromisoformat(first) if first else None)


# ----------------------------------------------------------------- sentences

@dataclass
class _Try:
    answer: writer.Answer
    wrong: list[check.Problem]

    @property
    def rank(self) -> tuple[int, int]:
        return sum(p.drop for p in self.wrong), len(self.wrong)


def write(report: Report, outcome: Outcome, brief: str, meter: Meter, log: Log) -> Words:
    """The sentences of the report. Also settles the chances and the time windows.

    Raises if there is no usable text: a report without its summary is not sent.
    """
    given = writer.material(report, outcome.notes, brief)
    tries: list[_Try] = []
    wrong: list[str] = []
    for _ in range(2):
        said = meter.ask("writing", [{"custom_id": "report", "params": writer.request(given, wrong)}])["report"]
        try:
            answer = writer.read(text_of(said))
        except ValueError as error:
            wrong = [f"{error}. Answer with the complete JSON."]
            continue
        for line in writer.settle(report, answer):
            logger.info(f"chances: {line}")
        found = check.problems(report, answer.words, given)
        if getattr(said, "stop_reason", "") == "max_tokens":
            found.append(check.Problem("all", "", "the text was too long and is cut off at the end", drop=False))
        tries.append(_Try(answer, found))
        if not found:
            break
        wrong = [f"{p.place}: {p.what}" + (f" in: {p.text}" if p.text else "") for p in found]
        logger.warning("text check: " + " | ".join(wrong))
    if not tries:
        raise RuntimeError(f"the writer gave no usable text: {wrong[0]}")

    best = min(tries, key=lambda t: t.rank)
    writer.settle(report, best.answer)
    words = check.without(best.answer.words, best.wrong)
    lost = best.rank[0]
    if lost:
        log.say(f"Text check: {lost} sentence{'s' if lost > 1 else ''} did not fit the figures and "
                f"{'were' if lost > 1 else 'was'} left out.")
    if not words.changed and not words.matters:
        raise RuntimeError("nothing is left of the summary after the check")
    return replace(words, headline=words.headline or layout.headline(report))
