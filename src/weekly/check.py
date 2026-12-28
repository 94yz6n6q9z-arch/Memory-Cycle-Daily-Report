"""Compares every sentence with the report before anything is sent.

Statuses, dates and links are printed by code. The writer could still contradict
them in a sentence, point to a news item that does not exist or bring in a
figure from nowhere. `problems` finds such sentences, `without` removes them.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from src.weekly.catalog import CATALOG, DEEP, LABEL
from src.weekly.model import Report
from src.weekly.words import Said, Words
from src.weekly.writer import wanted

DAY_WORDS = re.compile(r"\b(today|yesterday|tomorrow|tonight|overnight|daily|this morning|"
                       r"(?:last|past) 24 hours|24h)\b", re.I)
INTERNAL = re.compile(r"\b(layer ?[12]|t[1-4]_\w+|v\d\.\d+|R\d ?[×x] ?C\d|composite|latch(?:ed)?|ratchet\w*|"
                      r"reversal:|prompt|pipeline|prior brief|news items?|indicator [1-9])\b", re.I)
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|kr|tw|cn)\b", re.I)
STATUS = re.compile(r"\b(not fired|partially fired|fully fired|fired)\b", re.I)
NOTHING = re.compile(r"\bno (?:signal|status)\w*(?: status)? (?:has |have )?(?:chang|mov)|"
                     r"\bnone of the signals? (?:chang|mov)", re.I)
PHASE = re.compile(r"\bphase (\d)\b", re.I)
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
THIS_WEEK = re.compile(r"\b(?:this|last|the past) week\b", re.I)
ALARM = re.compile(rf"\balarm\b[^.;]{{0,30}}?\b([0-3])\b(?![.,]?\d| ?%| {MONTH}| (?:sessions?|days?|weeks?)\b)", re.I)

# Longest text per place, in words. A little more than the writer is told: a few words too many are not worth
# a second try. "cards": the lines of the signals that have a card in section 4.
LIMITS = {"headline": 25, "points": 35, "next": 38, "moves": 44, "stands": 26, "lines": 21, "cards": 38, "news": 26}
POINTS, NEWS = 4, 5                 # as many of them are shown
UNITS = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
         "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12}
FIGURE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?(k|mn?|bn?|tn?|thousand|million|billion|trillion)?\b", re.I)


@dataclass(frozen=True)
class Problem:
    place: str
    text: str
    what: str
    drop: bool = True           # False: worth a second try, but no reason to remove it


def problems(report: Report, words: Words, given: str) -> list[Problem]:
    """`given` is the text the writer worked from; every figure must be in it."""
    out, known, pool = [], {n.number for n in report.news}, figures(given)
    for place, said in words.sentences():
        def add(what: str, drop: bool = True) -> None:
            out.append(Problem(place, said.text, what, drop))

        text = said.text
        for n in said.news:
            if n not in known:
                add(f"news number {n} does not exist")
        for rule, what in ((DAY_WORDS, "names a day only a daily report knows"),
                           (INTERNAL, "internal wording"), (LINK, "contains a link")):
            hit = rule.search(text)
            if hit:
                add(f"{what}: “{hit[0]}”")
        if NOTHING.search(text) and report.signal_moves:
            add("says that no signal changed")
        for hit in PHASE.finditer(text):
            if int(hit[1]) not in (report.phase, report.phase_before):
                add(f"wrong phase: {hit[0]}")
        for hit in ALARM.finditer(text):
            if int(hit[1]) not in (report.alarm_level, report.alarm_before):
                add(f"wrong tape alarm: {hit[0]}")
        for what in _statuses(report, place, text):
            add(what)
        if place.startswith("stands/") and THIS_WEEK.search(text):
            add("later reports print this sentence again, so it cannot say “this week”")
        for shown in _unknown(text, pool):
            add(f"figure that was not in the material: {shown}")
        longest = _limit(place)
        if len(text.split()) > longest:
            add(f"longer than {longest} words", drop=False)
    for move in report.last_moves:
        if move.id not in words.moves:
            out.append(Problem(f"moves/{move.id}", "", "no text for this change", drop=False))
    for part, texts in (("stand", words.stands), ("line", words.lines)):
        # An empty line is an answer: nothing is new. An empty stand is none.
        missing = [s.name for s in report.signals if part in wanted(report, s)
                   and (s.id not in texts or part == "stand" and not texts[s.id].text)]
        if missing:
            out.append(Problem(f"{part}s", "", f"no entry for: {'; '.join(missing)}", drop=False))
    for signal_id in [*words.moves, *words.stands, *words.lines]:
        if signal_id not in CATALOG:
            out.append(Problem("lines", "", f"unknown signal {signal_id}"))
    return out


def _limit(place: str) -> int:
    kind, _, signal_id = place.partition("/")
    return LIMITS["cards" if kind == "lines" and signal_id in DEEP else kind]


def without(words: Words, found: list[Problem]) -> Words:
    """The same words without the sentences that failed. Of a line its sources stay, so the page can name the story."""
    bad = {(p.place, p.text) for p in found if p.drop}

    def clean(place: str, said: Said) -> Said:
        return Said("") if (place, said.text) in bad else said

    def keep(place: str) -> list[Said]:
        return [s for s in getattr(words, place) if (place, s.text) not in bad]

    return Words(
        headline=clean("headline", Said(words.headline)).text, points=keep("points"), next=clean("next", words.next),
        moves={i: s for i, s in words.moves.items() if i in CATALOG and (f"moves/{i}", s.text) not in bad},
        stands={i: s for i, s in words.stands.items() if i in CATALOG and s.text and (f"stands/{i}", s.text) not in bad},
        lines={i: Said("", s.news) if (f"lines/{i}", s.text) in bad else s for i, s in words.lines.items()
               if i in CATALOG}, news=keep("news"))


# --------------------------------------------------------------- single rules

def _statuses(report: Report, place: str, text: str) -> list[str]:
    """Status words must fit the signal the sentence is about."""
    said = [("fired" if s.lower() == "fully fired" else s.lower()) for s in STATUS.findall(text)]
    if not said:
        return []
    kind, _, own = place.partition("/")
    if kind in ("moves", "stands", "lines"):
        about = [own]
    else:
        about = [i for i, name in LABEL.items() if name.lower() in text.lower()]
    allowed = Counter()
    for signal in report.signals:
        if signal.id in about:
            allowed.update({signal.status.lower(), (signal.before or signal.status).lower()})
            allowed.update(m.after.lower() for m in report.moves if m.id == signal.id)
    return [f"status “{word}” does not fit" for word in said if not allowed[word]]


def figures(text: str) -> list[float]:
    """Every number of a text, once as written and once with its unit."""
    out = []
    for digits, unit in FIGURE.findall(_plain(text)):
        value = float(digits.replace(",", ""))
        out += [value, value * UNITS[unit.lower()]] if unit else [value]
    return out


def _unknown(text: str, pool: list[float]) -> list[str]:
    """Figures of a sentence that the material does not contain.

    Rounding is fine: “about 59%” fits 58.85%. Small counts, years and days of
    the month are not checked.
    """
    out = []
    plain = re.sub(rf"\b\d{{1,2}} {MONTH}\b|\b{MONTH} \d{{1,2}}\b", " ", _plain(text))
    for digits, unit in FIGURE.findall(plain):
        value = float(digits.replace(",", ""))
        if not unit and (value == int(value) and (value <= 12 or 2015 <= value <= 2040)):
            continue
        slack = 0.5 * 10 ** -len(digits.partition(".")[2]) * 1.02
        factor = UNITS[unit.lower()] if unit else 1.0
        if not any(abs(value - known) <= slack or abs(value * factor - known) <= slack * factor
                   for known in pool):
            out.append(f"{digits}{unit}")
    return out


def _plain(text: str) -> str:
    return re.sub(r"[−–—~₩$€%×+]", " ", text)
