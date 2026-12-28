"""Compares every sentence with the report before anything is sent.

First `tidy` takes out what is only too much. Statuses, dates and links are
printed by code. The writer could still contradict them in a sentence, point to
a news item that does not exist or bring in a figure from nowhere. `problems`
finds such sentences, `without` removes them.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Callable

from src.weekly.catalog import CATALOG, DEEP, INSIDERS, LABEL
from src.weekly.model import Report
from src.weekly.words import Said, Words, sentences
from src.weekly.writer import wanted

DAY_WORDS = re.compile(r"\b(today|yesterday|tomorrow|tonight|overnight|daily|this morning|"
                       r"(?:last|past) 24 hours|24h)\b", re.I)
INTERNAL = re.compile(r"\b(layer ?[12]|t[1-4]_\w+|v\d\.\d+|R\d ?[×x] ?C\d|composite|latch(?:ed)?|ratchet\w*|"
                      r"reversal:|prompt|pipeline|prior brief|news items?|indicator [1-9])\b", re.I)
JARGON = re.compile(r"\b(?:reversal|fire|firing|trigger|inversion|miss) condition|\bfiring evidence|\bscenario [AB]\b", re.I)
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|kr|tw|cn)\b", re.I)
STATUS = re.compile(r"\b(not fired|partially fired|fully fired|fired)\b", re.I)
NOTHING = re.compile(r"\bno (?:signal|status)\w*(?: status)? (?:has |have )?(?:chang|mov)|"
                     r"\bnone of the signals? (?:chang|mov)", re.I)
PHASE = re.compile(r"\bphase (\d)\b", re.I)
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
THIS_WEEK = re.compile(r"\b(?:this|last|the past) week\b", re.I)
FIRST_TIME = re.compile(r"\bfor the first time\b|\bfirst[- ]ever\b|\bnever before\b", re.I)
NO_NEWS = re.compile(r"\W*(?:there (?:is|are|was|were) )?(?:no|none|nothing)\b", re.I)       # as the first words
ALARM = re.compile(rf"\balarm\b[^.;]{{0,30}}?\b([0-3])\b(?![.,]?\d| ?%| {MONTH}| (?:sessions?|days?|weeks?)\b)", re.I)

# Longest text per place, in words, a little more than the writer is told. "cards": the lines of the signals that
# have a card in section 4.
LIMITS = {"headline": 25, "points": 35, "next": 38, "moves": 44, "stands": 26, "lines": 21, "cards": 38, "news": 26}
POINTS, NEWS = 4, 5                 # as many of them are shown
TOP = ("all", "headline", "points", "moves", "stands")      # a text missing here is worth a second try
MANY = 3                                                    # and so are this many missing ones elsewhere
UNITS = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
         "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12}
FIGURE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s?(k|mn?|bn?|tn?|thousand|million|billion|trillion)?\b", re.I)


@dataclass(frozen=True)
class Problem:
    place: str
    text: str
    what: str
    drop: bool = True           # False: no reason to remove it


def worth_a_try(found: list[Problem]) -> bool:
    """A second try costs as much as the first. For the story of one signal it is not worth it."""
    missing = [p.place.partition("/")[0] for p in found if p.drop or not p.text]
    return len(missing) >= MANY or any(place in TOP for place in missing)


# ------------------------------------------------------------ too much of it

def tidy(report: Report, words: Words) -> Words:
    """The same words, shorter.

    “New this week” is no place for sentences that say nothing happened, nor for figures that are printed beside it.
    “Where we stand” is printed again in later reports and so names no week.
    """
    # Of a share sale the line may repeat the amount: the sale itself is the news.
    beside = {s.id: _exact(f"{s.reading} {s.fresh}") for s in report.signals if s.id != INSIDERS}

    def new(signal_id: str) -> Callable[[str], bool]:
        return lambda s: not NO_NEWS.match(s) and not _exact(s) & beside.get(signal_id, set())

    def timeless(said: Said) -> Said:
        return replace(said, text=re.sub(rf",?\s*{THIS_WEEK.pattern}(?!['’]),?", "", said.text, flags=re.I))
    return replace(
        words, stands={i: _cut(timeless(s), LIMITS["stands"]) for i, s in words.stands.items()},
        lines={i: _cut(s, _limit(f"lines/{i}"), new(i)) for i, s in words.lines.items()})


def _cut(said: Said, limit: int, good: Callable[[str], bool] = lambda s: True) -> Said:
    """The good sentences, as many as fit. The first one says the most and always stays."""
    every = sentences(said.text)
    kept = [n for n, s in enumerate(every) if good(s)]
    while len(kept) > 1 and sum(len(every[n].split()) for n in kept) > limit:
        kept.pop()
    news = [said.news[n] for n in kept] if len(said.news) == len(every) else said.news if kept else []
    return Said(" ".join(every[n] for n in kept), news)


def _exact(text: str) -> set[float]:
    """The figures of a text that are no small counts and no years."""
    values = {digits: float(digits.replace(",", "")) for digits, _ in FIGURE.findall(_plain(text))}
    return {v for digits, v in values.items() if "." in digits or v >= 100 and not 2015 <= v <= 2040}


# ----------------------------------------------------------- what is not true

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
        hit = JARGON.search(text)
        if hit:
            add(f"says little to the reader: “{hit[0]}”", drop=False)
        if FIRST_TIME.search(text) and not any(
                "first" in f"{n.title} {n.why}".lower() for n in report.news if n.number in said.news):
            add("says “for the first time”, but none of its news does")
        if place == "news" and not known & set(said.news):
            add("rests on no news item")
        if NOTHING.search(text) and report.signal_moves:
            add("says that no signal changed")
        for hit in PHASE.finditer(text):
            if int(hit[1]) not in (report.phase, report.phase_before):
                add(f"wrong phase: {hit[0]}")
        for hit in ALARM.finditer(text):
            if int(hit[1]) not in (report.alarm_level, report.alarm_before):
                add(f"wrong tape alarm: {hit[0]}")
        for what in _statuses(report, place, said):
            add(what)
        if place.startswith("stands/") and THIS_WEEK.search(text):
            add("later reports print this sentence again, so it cannot say “this week”")
        for shown in _unknown(text, pool):
            add(f"figure that was not in the material: {shown}")
        longest = _limit(place)
        if len(text.split()) > longest:
            add(f"longer than {longest} words", drop=False)
    needed = [(f"moves/{m.id}", words.moves.get(m.id)) for m in report.last_moves]
    needed += [(f"stands/{s.id}", words.stands.get(s.id)) for s in report.signals if "stand" in wanted(report, s)]
    return out + [Problem(place, "", "has no text", drop=False) for place, said in needed if not (said and said.text)]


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

def _statuses(report: Report, place: str, said: Said) -> list[str]:
    """Status words must fit the signal the sentence is about."""
    found = [("fired" if s.lower() == "fully fired" else s.lower()) for s in STATUS.findall(said.text)]
    if not found:
        return []
    kind, _, own = place.partition("/")
    if kind in ("moves", "stands", "lines"):
        about = [own]
    else:       # the signals it names, and those that changed by the news it rests on
        about = [i for i, name in LABEL.items() if name.lower() in said.text.lower()]
        about += [m.id for m in report.moves if set(m.news) & set(said.news)]
    allowed = Counter()
    for signal in report.signals:
        if signal.id in about:
            allowed.update({signal.status.lower(), (signal.before or signal.status).lower()})
            allowed.update(s.lower() for m in report.moves if m.id == signal.id for s in (m.before, m.after))
    return [f"status “{word}” does not fit" for word in found if not allowed[word]]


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
