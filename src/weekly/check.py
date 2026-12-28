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
from typing import Callable, Optional

from src.config import BROKER_AUTHORITY_TIERS, TRACKED_BROKERS
from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.analysts import short_name
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, INSIDERS, LABEL
from src.weekly.figures import MONTH, exact, figures, unknown
from src.weekly.model import Report
from src.weekly.words import Said, Words, apart, repeats, sentences
from src.weekly.writer import wanted

DAY_WORDS = re.compile(r"\b(today|yesterday|tomorrow|tonight|overnight|daily|this morning|"
                       r"(?:last|past) 24 hours|24h)\b", re.I)
INTERNAL = re.compile(r"\b(layer ?[12]|t[1-4]_\w+|v\d\.\d+|R\d ?[×x] ?C\d|composite|latch(?:ed)?|ratchet\w*|"
                      r"reversal:|prompt|pipeline|prior brief|news items?|indicator [1-9])\b", re.I)
JARGON = re.compile(r"\b(?:reversal|fire|firing|trigger|inversion|miss) condition|\b(?:firing evidence|full firing)\b|"
                    r"\bscenario [AB]\b", re.I)
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|kr|tw|cn)\b", re.I)
STATUS = re.compile(r"\b(not fired|partially fired|fully fired|fired)\b", re.I)
NOTHING = re.compile(r"\bno (?:signal|status)\w*(?: status)? (?:has |have )?(?:chang|mov)|"
                     r"\bnone of the signals? (?:chang|mov)", re.I)
PHASE = re.compile(r"\bphase (\d)\b", re.I)
THIS_WEEK = re.compile(r"\b(?:this|last|the past) week\b", re.I)
FIRST_TIME = re.compile(r"\bfor the first time\b|\bfirst[- ]ever\b|\bnever before\b", re.I)
# “Two analysts downgraded Micron” was one private author on Seeking Alpha and an article about him (fourth preview).
CALL = re.compile(r"\bdowngrad\w*|\bsell[- ]side\b|\banalysts? (?:warn|say|said|see|cut|slash|rais|lower|lift)\w*|"
                  r"\b(?:an|one|two|three|several|some|many|most|unnamed) (?:\w+ )?(?:analysts?|brokers?)\b", re.I)
FIRMS = {short_name(name).lower() for name in (*TRACKED_BROKERS, *BROKER_AUTHORITY_TIERS, *KOREAN_TO_ENGLISH_BROKER)} | {
    f.strip() for f in """argus, baird, barclays, benchmark, bnp paribas, cantor, cfra, clsa, counterpoint, cowen, daiwa,
    davidson, dbs, evercore, gartner, idc, jefferies, keybanc, kgi, loop capital, melius, morningstar, needham,
    new street, nomura, omdia, oppenheimer, piper sandler, raymond james, rbc, redburn, rosenblatt, semianalysis, stifel,
    summit insights, techinsights, trendforce, truist, wedbush, wells fargo, william blair, wolfe, yole""".split(",")}
NO_NEWS = re.compile(r"\W*(?:there (?:is|are|was|were) )?(?:no|none|nothing)\b", re.I)       # as the first words
ALARM = re.compile(rf"\balarm\b[^.;]{{0,30}}?\b([0-3])\b(?![.,]?\d| ?%| {MONTH}| (?:sessions?|days?|weeks?)\b)", re.I)

# Longest text per place, in words, a little more than the writer is told. "cards": the lines of the signals that
# have a card in section 4.
LIMITS = {"headline": 25, "points": 35, "next": 38, "moves": 44, "stands": 26, "lines": 21, "cards": 38, "news": 26}
POINTS, NEWS = 4, 5                 # as many of them are shown


@dataclass(frozen=True)
class Problem:
    place: str
    text: str
    what: str
    drop: bool = True           # False: no reason to remove it
    story: bool = True          # False: the title of its news may not stand in for the sentence either

    def __str__(self) -> str:
        return f"{self.place}: {self.what}" + (f" in: {self.text}" if self.text else "")


# ------------------------------------------------------------ too much of it

def tidy(report: Report, words: Words) -> Words:
    """The same words, shorter.

    “New this week” is no place for sentences that say nothing happened, nor for figures that are printed beside it.
    “Where we stand” is printed again in later reports and so names no week.
    """
    # Of a share sale the line may repeat the amount: the sale itself is the news.
    beside = {s.id: exact(f"{s.reading} {s.fresh}") for s in report.signals if s.id != INSIDERS}

    def new(signal_id: str) -> Callable[[str], bool]:
        return lambda s: not NO_NEWS.match(s) and not exact(s) & beside.get(signal_id, set())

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


# ----------------------------------------------------------- what is not true

def problems(report: Report, words: Words, given: str, proven: Optional[str] = None) -> list[Problem]:
    """`given` is the text the writer worked from; every figure must be in it.

    `proven` is the part of it that needs no source. An assessment can be wrong, so a sentence about this week has its
    figures from there or from the news it names.
    """
    out, known, pool = [], {n.number for n in report.news}, figures(given)
    order = [s.id for s in report.signals]
    sure = pool if proven is None else figures(proven)
    for place, said in words.sentences():
        def add(what: str, drop: bool = True, story: bool = True) -> None:
            out.append(Problem(place, said.text, what, drop, story))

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
        for call in _nameless(text):
            add(f"does not name the firm: “{call}”", story=False)
        if place == "news" and not known & set(said.news):
            add("rests on no news item")
        kind, _, own = place.partition("/")
        if kind == "lines":
            stand, above = words.stands.get(own, Said("")).text, _earlier(words, order, own, text)
            if repeats(text, stand) and apart(stand, text) == stand:
                add("tells the same as the text under “stands”", drop=False)
            if above:
                add(f"tells again what stands under “{LABEL[above]}”", story=False)
            if own not in BY_CODE and not known & set(said.news):
                add("rests on no news item", story=False)
        if place == "points" and any(repeats(s, m.text) for s in sentences(text) for m in words.moves.values()):
            add("tells again what stands right above it under “moves”")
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
        lost = unknown(text, pool)
        for shown in lost:
            add(f"figure that was not in the material: {shown}")
        if place != "headline" and not place.startswith("stands/"):
            named = figures(" ".join(f"{n.title} {n.why}" for n in report.news if n.number in said.news))
            for shown in unknown(text, sure + named):
                if shown not in lost:
                    add(f"figure that none of its news gives: {shown}")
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
    hollow = {(p.place, p.text) for p in found if p.drop and not p.story}

    def clean(place: str, said: Said) -> Said:
        return Said("") if (place, said.text) in bad else said

    def keep(place: str) -> list[Said]:
        return [s for s in getattr(words, place) if (place, s.text) not in bad]

    return Words(
        headline=clean("headline", Said(words.headline)).text, points=keep("points"), next=clean("next", words.next),
        moves={i: s for i, s in words.moves.items() if i in CATALOG and (f"moves/{i}", s.text) not in bad},
        stands={i: s for i, s in words.stands.items() if i in CATALOG and s.text and (f"stands/{i}", s.text) not in bad},
        lines={i: Said("", [] if (f"lines/{i}", s.text) in hollow else s.news) if (f"lines/{i}", s.text) in bad else s
               for i, s in words.lines.items() if i in CATALOG}, news=keep("news"))


# --------------------------------------------------------------- single rules

def _nameless(text: str) -> list[str]:
    """Calls of analysts without the name of a firm. Each half of a sentence stands for itself."""
    out = []
    for part in re.split(r"[;.]\s", text):
        hit = CALL.search(part)
        if hit and not any(re.search(rf"\b{re.escape(firm)}\b", part.lower()) for firm in FIRMS):
            out.append(hit[0])
    return out


def _earlier(words: Words, order: list[str], own: str, text: str) -> Optional[str]:
    """The signal further up whose line tells the same story, be it half of this text."""
    if own not in order:
        return None
    halves = [h for h in re.split(r"[;.]\s", text) if len(h.split()) > 4]
    return next((i for i in order[:order.index(own)]
                 if any(repeats(h, words.lines.get(i, Said("")).text) for h in halves)), None)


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
