"""Puts the finished figures together, has the sentences written and checks them.

`build` takes everything from the earlier steps and decides nothing. `write` asks
the writer, has the whole text read a second time and then every sentence by itself
against its sources, and leaves out what still does not fit the report. `carry`
keeps what the next run needs.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

import anthropic
import pandas as pd

from src.analysis.tape_circuit_breaker import compute_tcb_components
from src.config import CYCLE_TROUGH_DATE, HYPERSCALERS, WIDER_BASKET
from src.weekly import (
    analysts, calendar, check, contracts, cycle, dram, editor, layout, proof, readings, replay, seen, stories, writer)
from src.weekly.ask import ASKED
from src.weekly.before import Before
from src.weekly.collect import PRICES, Harvest, Log
from src.weekly.cost import LimitReached, Meter, text_of
from src.weekly.layout import day_text
from src.weekly.model import Carry, Event, Move, News, Price, Report
from src.weekly.period import Period
from src.weekly.signals import RULES, Outcome, spent
from src.weekly.stories import Story
from src.weekly.words import Words

logger = logging.getLogger(__name__)

SOX = "MSCI ACWI Semiconductor"         # the settings call the Philadelphia index by the name of another one
TABLE = [*WIDER_BASKET, replay.BENCHMARK, "Nasdaq 100", SOX]
COMPANIES = [*WIDER_BASKET, *HYPERSCALERS]          # single days of 4% or more, for the writer
SHOWN = {"Samsung Electronics": "Samsung", SOX: "SOX"}
CHART = pd.DateOffset(years=1)
NOTE = 600              # characters of an assessment kept for the next report
SPARE = 1               # points more than are printed go through the last check, in case one falls


def build(period: Period, before: Before, harvest: Harvest, outcome: Outcome, found: list[Story],
          log: Log) -> Report:
    """`found`: everything read for the signals."""
    main = harvest.closes[replay.MAIN].dropna()
    close, high = float(main.iloc[-1]), float(main.max())
    high_day = main.idxmax().date()
    phase, level = int(outcome.phase["current_phase"]), int(outcome.alarm["level"])
    turned = [d for d in outcome.phase_days if d["changed"]]
    rose = next((d for d in outcome.alarm_days if d["day"].isoformat() == outcome.alarm["level_since"]), None)
    news, moves = _numbered(found, outcome, harvest.now.date())
    parts = compute_tcb_components(harvest.tape, sp_close=harvest.benchmark, phase_late=True)
    figures = outcome.alarm.get("parabola")             # set while the circuit breaker is in parabola mode
    run = readings.parabola_built(figures, outcome.alarm.get("own") or {}) if figures else None
    log.say(_old_prices(harvest.closes, period))
    log.say(calendar.gap(period.end))
    since = min(high_day - timedelta(days=30), (pd.Timestamp(period.end) - CHART).date())
    return Report(
        period=period, signals=outcome.signals, moves=moves,
        phase=phase, phase_before=before.phase,
        phase_since=turned[-1]["day"] if turned else before.phase_since,
        phase_reason=cycle.why(turned[-1]) if turned and phase != before.phase else "",
        warned=date.fromisoformat(outcome.phase["warned_iso"]) if outcome.phase.get("warned_iso") else None,
        phase_called=cycle.called(outcome.phase, main), phase_next=_phase_next(main, outcome, period.end),
        alarm_level=level, alarm_before=before.alarm,
        alarm_since=date.fromisoformat(outcome.alarm["level_since"]) if outcome.alarm["level_since"] else None,
        alarm_reason=(readings.parabola_reason(run) if run else readings.alarm_reason(rose["components"]))
        if rose and level > before.alarm else "",
        alarm_until=layout.parabola_until(run) if run else readings.alarm_release(
            level, parts["trend_break"].get("ma50"), parts["drawdown"]["peak_price"]),
        parabola=run,
        prices=_prices(harvest.closes, period),
        big_days=[{**d, "name": SHOWN.get(d["name"], d["name"])}
                  for d in replay.big_days(harvest.closes, COMPANIES, period.after, period.end)],
        main_closes=[(stamp.date(), float(v)) for stamp, v in main.items() if stamp.date() >= since],
        weeks=_weeks(main), high=high, high_day=high_day,
        dram=outcome.dram, dram_days=_spot(period.end), growths=contracts.growths(period.end),
        contracts=[(m.end, m.usd) for m in contracts.on_file(period.end).values()],
        news=news, crowds=outcome.crowds, **_houses(before, period), rules=RULES,
        captive=outcome.captive, events=_events(harvest, period),
        results=readings.results(harvest.beats) + calendar.last_results(period.end, {b.company for b in harvest.beats}))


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
                 cash=spent(harvest) or before.carry.cash, captive=outcome.captive.score, analysts=len(analysts.on_file()))


# -------------------------------------------------------------------- pieces

def _numbered(found: list[Story], outcome: Outcome, until: date) -> tuple[list[News], list[Move]]:
    """The printed news, and each change with the number of the item that decided it."""
    rests = [s for note in outcome.notes.values() for s in note.rests if s.printable and s.day <= until]
    news = stories.printed(found, until, [*outcome.decided.values(), *rests])
    numbers = {(n.title, n.url): n.number for n in news}
    moves = []
    for m in outcome.moves:
        item = outcome.decided.get(m.id)
        number = numbers.get((item.title, item.url)) if item else None
        moves.append(replace(m, news=[number] if number else []))
    return news, moves


def _currency(name: str) -> str:
    ticker = PRICES[name]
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
            out.append(Price(shown, None, currency, None, note="no data", ticker=PRICES[name]))
            continue
        changes = {k: replay.change_since(series, (end - span).date(), period.end) for k, span in spans.items()}
        out.append(Price(
            shown, float(series.iloc[-1]), currency, series.index[-1].date(), ticker=PRICES[name],
            session=float((series.iloc[-1] / series.iloc[-2] - 1) * 100) if len(series) > 1 else None,
            week=replay.change_since(series, period.after, period.end), **changes))
    return out


def _old_prices(closes: pd.DataFrame, period: Period) -> str:
    """Names the prices that end before the last session of their market."""
    late: dict[str, list[str]] = {}
    for p in _prices(closes, period):
        due = period.kr_day if p.currency == "₩" else period.us_day
        if p.day is None or p.day < due:
            late.setdefault(f"end on {day_text(p.day)}" if p.day else "are missing", []).append(p.name)
    return " ".join(f"The prices of {', '.join(names)} {what}." for what, names in late.items())


def _spot(end: date) -> list[tuple[date, float]]:
    """All saved spot prices, as in the daily chart."""
    return [(r.date, float(r.session_avg)) for r in dram.spot_rows(end).itertuples()]


def _weeks(main: pd.Series) -> list[tuple[date, float]]:
    """The last close of every week since the low of the cycle, for the long chart."""
    rows = {stamp.isocalendar()[:2]: (stamp.date(), float(v)) for stamp, v in main.items()
            if stamp >= pd.Timestamp(CYCLE_TROUGH_DATE)}
    return list(rows.values())


def _houses(before: Before, period: Period) -> dict[str, Any]:
    """The steps of the period, with those from before it that only came to light since the last report, and a year of
    the crowd for the picture."""
    acts = analysts.read()
    late = [a for a in analysts.on_file()[before.carry.analysts:] if a.day <= period.after] if before.carry.analysts else []
    moved = analysts.changes(acts, period.after, period.end, late)
    days, since = analysts.history(acts, period.end)
    return dict(steps=[(a.house, a.day, analysts.told(a)) for a in moved], steps_count=analysts.counted(moved),
                crowd_days=days, leader_days=since)


def _events(harvest: Harvest, period: Period) -> list[Event]:
    """From the day of collection on, so that a late report shows nothing that has passed."""
    day = max(period.end, harvest.now.date() - timedelta(days=1))
    confirmed = {ticker: min(d for d in days if d > day) for ticker, days in harvest.results.items()
                 if any(d > day for d in days)}
    return calendar.coming(day, confirmed)


def _phase_next(main: pd.Series, outcome: Outcome, end: date) -> str:
    level, day = int(outcome.alarm["level"]), main.index[-1].date()
    view = cycle.look(main, day, {s.id: s.status for s in outcome.signals}, level)
    ripe = outcome.phase.get("ripe_iso")
    view.ripe = bool(ripe) and day - date.fromisoformat(ripe) <= cycle.RIPE_FOR
    return cycle.ahead(view, int(outcome.phase["current_phase"]), layout.alarm_text(level).partition(" · ")[2])


# ----------------------------------------------------------------- sentences

def write(report: Report, outcome: Outcome, brief: str, meter: Meter, log: Log) -> Words:
    """The sentences of the report.

    Raises if there is no usable text: a report without its summary is not sent.
    """
    given = writer.material(report, outcome.notes, brief)
    proven = writer.material(report, {}, brief, news=False)
    said = writer.material(report, {}, brief, own=True)             # for the second reading: no notes of the first steps
    file = writer.material(report, {i: writer.Note("", file=n.file) for i, n in outcome.notes.items()}, brief, own=True)
    wrong = ""
    for _ in range(2):
        question = {"custom_id": "report", "params": writer.request(report, given, wrong)}
        answer = meter.ask("writing", [question])["report"]
        try:
            words = writer.read(text_of(answer))
            if getattr(answer, "stop_reason", "") == "max_tokens":
                raise ValueError("it was too long and is cut off at the end")
        except ValueError as error:
            wrong = f"{error}. Answer with the complete JSON."
            logger.warning(f"writer: {wrong}")
            continue
        words = _checked(report, words, proven, said, file, meter, log)
        if words.points:
            return replace(words, headline=words.headline or layout.headline(report)).told_once(check.POINTS, check.NEWS)
        wrong = "nothing is left of the summary after the check. Take every claim from the material."
    raise RuntimeError(f"the writer gave no usable text: {wrong}")


def _checked(report: Report, words: Words, proven: str, said: str, file: str, meter: Meter, log: Log) -> Words:
    """The words after the second reading and the third look, without the sentences that still do not fit.

    `said`: what the sources say. `file`: the same with the notes on file. What the first steps noted about the news is in
    neither, so it proves no claim, no figure and no name.
    """
    headlines, lost = seen.recent(report.period.end), set()
    titles = [title for _, title in headlines]

    def held(words: Words) -> Words:
        """What the checks by code leave of them."""
        words = writer.settled(report, words)
        before, words = words, check.pared(report, words, file, proven, titles)
        for (place, old), (_, new) in zip(before.sentences(), words.sentences()):
            if old != new:
                logger.info(f"text check, {place}: “{old.text}” → “{new.text}”")
        faults = check.problems(report, words, file, proven, titles)
        if faults:
            logger.warning("text check: " + " | ".join(map(str, faults)))
        lost.update((p.place, p.text) for p in faults if p.drop)
        return check.without(words, faults)

    words = check.tidy(report, writer.settled(report, words))
    faults = check.problems(report, words, file, proven, titles)
    words = held(_second_reading(report, words, said, file, [str(p) for p in faults], meter, log))
    words = words.told_once(check.POINTS + SPARE, check.NEWS)
    left = _third_look(report, words, proven, file, headlines, meter, log)
    lost |= {(place, old.text) for place, old in editor.places(words).items() if place not in editor.places(left)}
    words = held(left)
    if lost:
        log.say(f"Text check: {len(lost)} sentence{'s' if len(lost) > 1 else ''} left out, because no source said so or because "
                f"{'they told' if len(lost) > 1 else 'it told'} something twice.")
    return words


def _second_reading(report: Report, words: Words, said: str, file: str, faults: list[str], meter: Meter, log: Log) -> Words:
    question = {"custom_id": "second", "params": editor.request(report, words, file, faults)}
    try:
        answer = text_of(meter.ask("writing", [question])["second"])
        return check.tidy(report, editor.corrected(report, words, answer, said, file))
    except ValueError as error:                 # the checks by code still hold
        logger.warning(f"second reading: {error}")
        log.say("The second reading of the texts brought no usable answer.")
        return words


def _third_look(report: Report, words: Words, proven: str, file: str, headlines: list[tuple[str, str]], meter: Meter,
                log: Log) -> Words:
    asked = proof.requests(words, report, proven, headlines, file)
    names = {f"proof-{n}": place for n, place in enumerate(asked)}      # a name may hold no “/”
    try:
        answers = meter.ask("proof", [{"custom_id": n, "params": asked[place][0]} for n, place in names.items()])
    except (LimitReached, anthropic.APIError) as error:                 # two checks are done, so the report does not wait
        logger.warning(f"third look: {error!r}")
        log.say("The last check of each text by itself was not possible this time.")
        return words
    old = editor.places(words)
    return proof.corrected(words, {
        place: proof.settled(old[place].text, text_of(answers[n]), asked[place][1]) for n, place in names.items()})
