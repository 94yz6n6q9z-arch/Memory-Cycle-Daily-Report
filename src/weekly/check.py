"""Compares every sentence with the report before anything is sent.

Statuses, dates and links are printed by code. The writer could still contradict
them in a sentence, point to a news item that does not exist or bring in a
figure from nowhere. `problems` finds such sentences, `without` removes them.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace

from src.weekly.catalog import CATALOG
from src.weekly.model import CASES, Report
from src.weekly.words import Said, Words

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
ALARM = re.compile(rf"\balarm\b[^.;]{{0,30}}?\b([0-3])\b(?![.,]?\d| ?%| {MONTH}| (?:sessions?|days?|weeks?)\b)", re.I)
CHANCE = re.compile(r"\b(base|bull|bear)\b[^.;%]{0,40}?(\d+(?:\.\d+)?) ?%", re.I)

# Longest text per place, in words. The page has to stay readable on a phone.
LIMITS = {"headline": 30, "changed": 45, "matters": 45, "same": 45, "moves": 80, "cards": 60,
          "chance_reason": 70, "themes": 45, "analysts": 60, "next": 40}
MOST = {"changed": 3, "matters": 2, "same": 2, "next": 4}
SUMMARY, SUMMARY_WORDS = 8, 250     # sentences and words of the paragraph on top: headline, changed, matters, same
STOP = re.compile(r"[.!?][”\"]?\s+(?=[A-Z“\"₩$\d])")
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
    """`given` is the text the writer worked from; every figure must be in it.

    The chances are the writer's own proposal. They count once code has settled
    them, so a sentence with a chance that was corrected fails.
    """
    out, known = [], {n.number for n in report.news}
    pool = figures(given) + [float(s.chance) for s in report.scenarios]
    for place, said in words.sentences():
        def add(what: str, drop: bool = True) -> None:
            out.append(Problem(place, said.text, what, drop))

        text, kind = said.text, place.split("/")[0]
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
        for hit in CHANCE.finditer(text):
            if not _case_fits(report, hit[1].lower(), float(hit[2])):
                add(f"figure does not belong to this scenario: “{hit[0]}”")
        for what in _statuses(report, place, text):
            add(what)
        for shown in _unknown(text, pool):
            add(f"figure that was not in the material: {shown}")
        if len(text.split()) > LIMITS[kind]:
            add(f"longer than {LIMITS[kind]} words", drop=False)
    for place, most in MOST.items():
        if len(getattr(words, place)) > most:
            out.append(Problem(place, "", f"more than {most} sentences", drop=False))
    top = [words.headline, *(said.text for said in (*words.changed, *words.matters, *words.same))]
    count = sum(1 + len(STOP.findall(text)) for text in top if text)
    if count > SUMMARY:
        out.append(Problem("changed", "", f"headline, changed, matters and same are {count} sentences, "
                                          f"at most {SUMMARY} fit", drop=False))
    length = sum(len(text.split()) for text in top)
    if length > SUMMARY_WORDS:
        out.append(Problem("changed", "", f"headline, changed, matters and same have {length} words, "
                                          f"at most {SUMMARY_WORDS} fit", drop=False))
    for move in report.last_moves:
        if move.id not in words.moves:
            out.append(Problem(f"moves/{move.id}", "", "no text for this change", drop=False))
    missing = [CATALOG[s.id].name for s in report.signals if s.id not in words.cards]
    if missing:
        out.append(Problem("cards", "", f"no entry for: {'; '.join(missing)}", drop=False))
    for signal_id in [*words.moves, *words.cards]:
        if signal_id not in CATALOG:
            out.append(Problem("cards", "", f"unknown signal {signal_id}"))
    return out


def without(words: Words, found: list[Problem]) -> Words:
    """The same words without the sentences that failed."""
    bad = {(p.place, p.text) for p in found if p.drop}

    def keep(place: str, items: list[Said]) -> list[Said]:
        return [s for s in items if (place, s.text) not in bad]

    def clean(place: str, said: Said) -> Said:
        return Said("") if (place, said.text) in bad else said

    themes = [replace(t, items=keep("themes", t.items)) for t in words.themes
              if ("themes", t.title) not in bad]
    return Words(
        headline=clean("headline", Said(words.headline)).text,
        changed=keep("changed", words.changed), matters=keep("matters", words.matters),
        same=keep("same", words.same),
        moves={i: s for i, s in words.moves.items() if i in CATALOG and (f"moves/{i}", s.text) not in bad},
        cards={i: replace(c, stand=clean(f"cards/{i}", c.stand), week=clean(f"cards/{i}", c.week))
               for i, c in words.cards.items() if i in CATALOG},
        chance_reason=clean("chance_reason", Said(words.chance_reason)).text,
        themes=[t for t in themes if t.items],
        analysts=clean("analysts", Said(words.analysts)).text,
        next=keep("next", words.next))


# --------------------------------------------------------------- single rules

def _statuses(report: Report, place: str, text: str) -> list[str]:
    """Status words must fit the signal the sentence is about."""
    said = [("fired" if s.lower() == "fully fired" else s.lower()) for s in STATUS.findall(text)]
    if not said:
        return []
    kind, _, own = place.partition("/")
    if kind in ("moves", "cards"):
        about = [own]
    else:
        about = [i for i, entry in CATALOG.items() if entry.name.lower() in text.lower()]
    allowed = Counter()
    for signal in report.signals:
        if signal.id in about:
            allowed.update({signal.status.lower(), (signal.before or signal.status).lower()})
            allowed.update(m.after.lower() for m in report.moves if m.id == signal.id)
    return [f"status “{word}” does not fit" for word in said if not allowed[word]]


def _case_fits(report: Report, case: str, value: float) -> bool:
    scenario = next(s for s in report.scenarios if s.case == case)
    fitting = [scenario.chance, scenario.chance_before, abs(scenario.from_here), abs(scenario.from_high)]
    return any(v is not None and abs(value - v) <= 0.51 for v in fitting)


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
