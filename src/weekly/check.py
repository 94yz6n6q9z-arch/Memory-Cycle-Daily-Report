"""Compares every sentence with the report before anything is sent.

First `tidy` takes out what is only too much. Statuses, dates and links are
printed by code. The writer could still contradict them in a sentence, point to
a news item that does not exist or bring in a figure or a name from nowhere.
`problems` finds such sentences, `pared` cuts out the part that is wrong, and
`without` removes what is wrong as a whole.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import Callable, Iterable, Optional

from src.config import BROKER_AUTHORITY_TIERS, TRACKED_BROKERS
from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.analysts import short_name
from src.weekly.calls import on_file, unproven
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, INSIDERS, LABEL, TOLD_BY_CODE
from src.weekly import publishers
from src.weekly.figures import MONTH, amounts, counts, exact, figures, unknown, unpurposed
from src.weekly.layout import money
from src.weekly.model import Move, Report
from src.weekly.names import unknown as nameless
from src.weekly.words import (
    HIDDEN, LABEL as HEAD, RELATIVE_YEAR, Said, Words, apart, repeats, sentences, shorter, stems)
from src.weekly.writer import wanted

DAY_WORDS = re.compile(r"\b(today|yesterday|tomorrow|tonight|overnight|daily|this morning|"
                       r"(?:last|past) 24 hours|24h)\b", re.I)
INTERNAL = re.compile(r"\b(layer ?[12]|t[1-4]_\w+|v\d\.\d+|R\d ?[×x] ?C\d|composite|latch(?:ed)?|ratchet\w*|"
                      r"reversal:|prompt|pipeline|prior brief|news items?|indicator [1-9])\b", re.I)
JARGON = re.compile(r"\b(?:reversal|fire|firing|trigger|inversion|miss) condition|\b(?:firing evidence|full firing)\b|"
                    r"\bscenario [AB]\b|\bsides? of the trigger\b|\bpermanent (?:published )?record\b", re.I)
LINK = re.compile(r"https?:|www\.|\b[\w-]+\.(?:com|net|org|kr|tw|cn)\b", re.I)
STATUS = re.compile(r"\b(not fired|partially fired|fully fired|fired)\b", re.I)
FIRING = re.compile(r"\b(?:partially |fully )?fir(?:es|ing)\b", re.I)
IN_A_ROW = re.compile(r"\b(?:consecutive|straight|successive|rises?|gains?|increases?|hikes?|falls?|drops?|declines?)\b", re.I)
SEVERAL = re.compile(r"\b(?:multiple|several|various|many|numerous)(?: \w+){0,2} (?:outlets|reports|papers|media|sources)\b", re.I)
NOTHING = re.compile(r"\bno (?:signal|status)\w*(?: status)? (?:has |have )?(?:chang|mov)|"
                     r"\bnone of the signals? (?:chang|mov)", re.I)
PHASE = re.compile(r"\bphase (\d)\b", re.I)
THIS_WEEK = re.compile(r"\b(?:this|last|the past) week\b", re.I)
FIRST_TIME = re.compile(r"\bfor the first time\b|\bfirst[- ]ever\b|\bnever before\b", re.I)
# Without “in 21 months” or “since 2025” that is no fact but a flourish, and mostly wrong: DDR5 got cheaper in 2022 as well.
SINCE_WHEN = r"(?!\s+(?:in|since)\b)"
FLOURISH = re.compile(rf" for the first time(?: ever)?{SINCE_WHEN}|(?<=\bfirst)[- ]ever\b", re.I)
# What DDR5 and its contracts did is measured. In the second trial “spot recovered above contract” although spot had fallen.
PRICE = re.compile(r"\b(spot|contract)\b", re.I)
OTHER_CHIP = re.compile(r"\b(?:ddr[34]\w*|nand|lpddr\w*|gddr\w*|hbm\w*|modules?|r?dimms?|ssds?|stocks?|shares?)\b", re.I)
ROSE = re.compile(r"\b(?:recover|rebound|rose|rise|rising|climb|gain|jump|surg|rall)\w*", re.I)
FELL = re.compile(r"\b(?:fell|fall|drop|declin|slid|slip|lost|tumbl|plung)\w*", re.I)
AHEAD = re.compile(r"\b(?:expect|forecast|predict|will|would|could|may|might|sees?|set to|likely|outlook|project|test|if|whether|"
                   r"when|until|unless|after|before|month|year|quarter)\w*\b", re.I)
# “Two analysts downgraded Micron” was one private author on Seeking Alpha and an article about him (fourth preview).
CALL = re.compile(r"\bdowngrad\w*|\bsell[- ]side\b|\banalysts? (?:warn|say|said|see|cut|slash|rais|lower|lift)\w*|"
                  r"\b(?:an|one|two|three|several|some|many|most|unnamed) (?:\w+ )?(?:analysts?|brokers?)\b", re.I)
FIRMS = {short_name(name).lower() for name in (*TRACKED_BROKERS, *BROKER_AUTHORITY_TIERS, *KOREAN_TO_ENGLISH_BROKER)} | {
    f.strip() for f in """argus, baird, barclays, benchmark, bnp paribas, cantor, cfra, clsa, counterpoint, cowen, daiwa,
    davidson, dbs, evercore, gartner, idc, jefferies, keybanc, kgi, loop capital, melius, morningstar, needham,
    new street, nomura, omdia, oppenheimer, piper sandler, raymond james, rbc, redburn, rosenblatt, semianalysis, stifel,
    summit insights, techinsights, trendforce, truist, wedbush, wells fargo, william blair, wolfe, yole""".split(",")}
# A guess of one private person stood there as the news of the week for “Guidance cuts” (twelfth preview).
PRIVATE = re.compile(r"\b(?:seeking alpha |motley fool )?(?:authors?|columnists?|contributors?|bloggers?|commentators?|"
                     r"private investors?)\b", re.I)
# The price of a whole module next to that of one chip: “DDR5 to fall to $1,700”, with the chip at $46.
CHIP = re.compile(r"\b(?:ddr5|dram|memory)\b.*\bprices?\b|\bprices?\b.*\b(?:ddr5|dram|memory)\b|\bddr5\b", re.I)
DOLLARS = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)(?![\d.,]*\s?(?:[kmbt]n?|thousand|million|billion|trillion)\b)", re.I)
DEARER = 5                          # times the contract price of a chip
ON_THE_NEWS = re.compile(r" (?:on|after) (?:the|this|that) (?:news|announcement|report)\b", re.I)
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
    “Where we stand” is printed again in later reports and so names no week. A share falls “on the news” only if a
    source says so.
    """
    # Of a share sale the line may repeat the amount: the sale itself is the news.
    beside = {s.id: exact(f"{s.reading} {s.fresh}") for s in report.signals if s.id != INSIDERS}

    def new(signal_id: str) -> Callable[[str], bool]:
        return lambda s: not NO_NEWS.match(s) and not exact(s) & beside.get(signal_id, set())

    def timeless(said: Said) -> Said:
        return replace(said, text=re.sub(rf",?\s*{THIS_WEEK.pattern}(?!['’]),?", "", said.text, flags=re.I))

    def fair(said: Said) -> Said:
        told = " ".join(n.says for n in report.news if n.number in said.news or not said.news).lower()
        text = ON_THE_NEWS.sub(lambda m: m[0] if m[0].lower() in told else "", said.text)
        return replace(said, text=FLOURISH.sub("", text))
    return replace(
        words, headline=fair(Said(words.headline)).text, points=[fair(s) for s in words.points], next=fair(words.next),
        moves={i: fair(s) for i, s in words.moves.items()}, news=[fair(s) for s in words.news],
        stands={i: _cut(timeless(fair(s)), LIMITS["stands"]) for i, s in words.stands.items()},
        lines={i: _cut(fair(s), _limit(f"lines/{i}"), new(i)) for i, s in words.lines.items()})


def _cut(said: Said, limit: int, good: Callable[[str], bool] = lambda s: True) -> Said:
    """The good sentences, as many as fit. The first one says the most and always stays."""
    every = sentences(said.text)
    kept = [n for n, s in enumerate(every) if good(s)]
    while len(kept) > 1 and sum(len(every[n].split()) for n in kept) > limit:
        kept.pop()
    news = [said.news[n] for n in kept] if len(said.news) == len(every) else said.news if kept else []
    return Said(" ".join(every[n] for n in kept), news)


# ----------------------------------------------------------- what is not true

def problems(report: Report, words: Words, given: str, proven: Optional[str] = None,
             headlines: Iterable[str] = ()) -> list[Problem]:
    """`given` is the text the writer worked from; every figure must be in it.

    `proven` is the part of it that needs no source. An assessment can be wrong, so a sentence about this week has its
    figures and names from there or from the news it names. `headlines`: those of the last weeks, in plain words.
    """
    judge = _judge(report, words, given, proven, headlines)
    needed = [(f"moves/{m.id}", words.moves.get(m.id)) for m in report.last_moves if m.id not in TOLD_BY_CODE]
    needed += [(f"stands/{s.id}", words.stands.get(s.id)) for s in report.signals     # else the last one stays
               if "stand" in wanted(report, s) and not s.stand]
    return [p for place, said in words.sentences() for p in judge(place, said)] + [
        Problem(place, "", "has no text", drop=False) for place, said in needed if not (said and said.text)]


def _judge(report: Report, words: Words, given: str, proven: Optional[str],
           headlines: Iterable[str] = ()) -> Callable[[str, Said], list[Problem]]:
    """What is wrong with a text at its place in these words."""
    priced = [line for line in [n.says for n in report.news] + (proven or "").splitlines() + list(headlines) if amounts(line)]
    known, pool, steps = {n.number for n in report.news}, figures(given), on_file(report)
    order = [s.id for s in report.signals]
    sure = pool if proven is None else figures(proven)
    above = [m.text for m in words.moves.values()]

    def judge(place: str, said: Said) -> list[Problem]:
        out: list[Problem] = []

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
                "first" in n.says.lower() for n in report.news if n.number in said.news or place == "headline"):
            add("says “for the first time”, but none of its news does")
        for wrong in _wrong_way(report, text):
            add(wrong, story=False)
        for amount, purpose, other in unpurposed(text, priced):
            add(f"no source says that the {amount} are “{purpose}”" + (f", a headline says: {other}" if other else ""))
        for shown in _other_price(report, text):
            add(f"{shown} is not the price of the chip on this page ({money(report.dram.contract.usd, '$')}), but of a larger "
                "product: name it or leave the figure out")
        hit = HIDDEN.search(text)
        if hit:
            add(f"does not say who it is: “{hit[0]}”")
        hit = RELATIVE_YEAR.search(text)
        if hit and any(n.day.year != report.period.end.year for n in report.news if n.number in said.news):
            add(f"say which year: “{hit[0]}” comes from a headline of {report.period.after.year}", drop=False)
        hit = PRIVATE.search(text)
        if hit:
            add(f"what a private person thinks is no news: “{hit[0]}”", story=False)
        for call in _nameless(text):
            add(f"does not name the firm: “{call}”", story=False)
        rests_on = [n.title for n in report.news if n.number in said.news or place == "headline" or place.startswith("stands/")]
        for call in unproven(text, steps, rests_on):
            add(f"no step of an analyst house on file: “{call}”", story=False)
        if place == "news" and not known & set(said.news):
            add("rests on no news item")
        kind, _, own = place.partition("/")
        if kind == "lines":
            stand, earlier = words.stands.get(own, Said("")).text, _earlier(words, order, own, text)
            if repeats(text, stand) and apart(stand, text) == stand:
                add("tells the same as the text under “stands”", drop=False)
            if earlier:
                add(f"tells again what stands under “{LABEL[earlier]}”", story=False)
            elif own in order and any(repeats(h, text) for i in order[:order.index(own)]
                                      for h in _halves(words.lines.get(i, Said("")).text)):
                add("tells more of what stands under a signal further up: what both say, only one should", drop=False)
            if own not in BY_CODE and not known & set(said.news):
                add("rests on no news item", story=False)
        if place == "points" and (any(repeats(s, told) for s in sentences(text) for told in above)
                                  or any(_retells(text, m) for m in report.last_moves)):
            add("tells again what stands right above it, among the signals that changed")
        if place in ("headline", "points", "next", "news") and FIRING.search(text):
            add("a status word")
        if SEVERAL.search(text) and len({publishers.one(n.source) for n in report.news if n.number in said.news}) < 3:
            add("says that several report it, but its news come from fewer than three", drop=False)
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
        if place == "headline" or place.startswith("stands/"):
            for shown in nameless(_unquoted(text), given):
                add(f"name that was not in the material: {shown}")
            for shown in _uncounted(text, given):
                add(f"count that was not in the material: {shown}")
        else:
            told = " ".join(f"{n.says} {n.source}" for n in report.news if n.number in said.news)
            for shown in unknown(text, sure + figures(told)):
                if shown not in lost:
                    add(f"figure that none of its news gives: {shown}")
            printed = _printed(given if proven is None else proven, own)
            for shown in nameless(_unquoted(text), f"{told} {printed}"):
                add(f"name that none of its news gives: {shown}", story=False)
            for shown in _uncounted(text, f"{told} {printed}"):
                add(f"count that none of its news gives: {shown}")
        longest = _limit(place)
        if len(text.split()) > longest:
            add(f"longer than {longest} words", drop=False)
        return out
    return judge


def _unquoted(text: str) -> str:
    """The text without the names of signals."""
    return re.sub("|".join(map(re.escape, LABEL.values())), " ", text, flags=re.I)


def _printed(proven: str, own: str) -> str:
    """What the program prints, of the signals only this one: the row of the rivals names all of them."""
    head, _, rest = proven.partition("\nALL SIGNALS (")
    rows, _, tail = rest.partition("\n\n")
    return "\n".join([head, *(row for row in rows.splitlines() if row.startswith(f"- {own} |")), tail])


def pared(report: Report, words: Words, given: str, proven: Optional[str] = None, headlines: Iterable[str] = ()) -> Words:
    """The same words, where a fault takes only its part of a text along. What is wrong as a whole stays."""
    judge = _judge(report, words, given, proven, headlines)

    def cut(place: str, said: Said) -> Said:
        def faults(text: str) -> int:
            return sum(p.drop for p in judge(place, replace(said, text=text)))
        text, count = said.text, faults(said.text) if said.text else 0
        while count:
            rest = min(((faults(t), -len(t), t) for t in shorter(text) if len(t.split()) > 3), default=(count,))
            if rest[0] >= count:
                return said
            count, _, text = rest
        return said if text == said.text else Said(_headless(text), _still(report, said.news, text))
    each = lambda part: {i: cut(f"{part}/{i}", s) for i, s in getattr(words, part).items()}
    return replace(
        words, headline=cut("headline", Said(words.headline)).text, points=[cut("points", s) for s in words.points],
        next=cut("next", words.next), moves=each("moves"), stands=each("stands"), lines=each("lines"),
        news=[cut("news", s) for s in words.news])


def _headless(text: str) -> str:
    """Without its first words, if they spoke of both halves: “Analyst divide: Bank of America raised …”."""
    head = HEAD.match(text)
    rest = text[head.end():] if head else ""
    if not rest[:1].isupper() or re.search(r"[A-Z0-9]", head[0][1:]) or stems(head[0]) & stems(rest):
        return text
    return rest


def _still(report: Report, numbers: list[int], text: str) -> list[int]:
    """Of the news of a text those that tell what is left of it."""
    left = stems(text)
    fit = {n.number for n in report.news if len(left & stems(f"{n.title} {n.why}")) > 2}
    return [n for n in numbers if n in fit] or numbers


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

def _retells(text: str, move: Move) -> bool:
    """Is a point about a change that stands right above it? It names the signal, or has one of its figures, or most of
    the words of its reason."""
    shared = stems(text) & stems(move.reason)
    return LABEL[move.id].lower() in text.lower() or 2 * len(shared) >= len(stems(move.reason)) > 2 or (
        len(shared) > 2 and bool(exact(text) & exact(move.reason)))


def _uncounted(text: str, source: str) -> list[str]:
    """“The first drop after nine rises” stood on the page of the eleventh preview, and nobody had said nine.

    Only what stands in a row is checked. “Two to three weeks of stock” is a figure like others.
    """
    known = counts(source)
    return [shown for part in sentences(text) for n, shown in counts(part).items() if n not in known and (
        IN_A_ROW.search(shown) or re.search(r"\bfirst\b", part, re.I) and n > 3)]


def _wrong_way(report: Report, text: str) -> list[str]:
    """Says a text that the spot or the contract price of DDR5 rose although it fell, or the other way round?"""
    now = report.dram
    moved = {"spot": (now.spot_before, now.spot)}
    if now.contract.month != now.contract_before.month:
        moved["contract"] = (now.contract_before.usd, now.contract.usd)
    out = []
    for part in re.split(r"[;,.:]\s", text):
        subject = PRICE.search(part)                # the first one does it: “spot recovered above contract”
        if not subject or subject[1].lower() not in moved or OTHER_CHIP.search(part) or AHEAD.search(part):
            continue
        kind = subject[1].lower()
        (old, new), verb = moved[kind], part[subject.end():]
        if new < old and ROSE.search(verb) or new > old and FELL.search(verb):
            out.append(f"the {kind} price of DDR5 went from {money(old, '$')} to {money(new, '$')}, not as it says")
    return out


def _other_price(report: Report, text: str) -> list[str]:
    """Prices of DDR5 that no single chip has, without a word on what they are for."""
    return [f"${usd}" for part in re.split(r"[;.]\s", text) if CHIP.search(part) and not OTHER_CHIP.search(part)
            for usd in DOLLARS.findall(part) if float(usd.replace(",", "")) > DEARER * report.dram.contract.usd]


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
    return next((i for i in order[:order.index(own)]
                 if any(repeats(h, words.lines.get(i, Said("")).text) for h in _halves(text))), None)


def _halves(text: str) -> list[str]:
    return [h for h in re.split(r"[;.]\s", text) if len(h.split()) > 4]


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
