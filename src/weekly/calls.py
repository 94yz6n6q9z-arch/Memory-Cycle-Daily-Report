"""What a sentence says an analyst house has done: only what is on file.

“… as Morgan Stanley downgrades Micron to Sell” was the headline of the test build of 29 December 2026. A private author
on Seeking Alpha had said Sell. Morgan Stanley stood in the same material with its warning of June, the rule to name the
firm asked for a name, and the second reading let it pass. The reader may sell on such a sentence. So a rating of the
three stocks and an advice to sell them need the step of that house in the memory (analysts.py), where two papers had to
say it. Other steps, such as the target for another company, may also rest on a headline that tells them of the house.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable

from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.analysts import ALL, DOWNGRADED, UPGRADED, short_name
from src.weekly.houses import CHANGED, NAMES, WARNS, WORDS
from src.weekly.model import Report

SELL, ADVICE = "rated Sell", "told to sell"
CUT, RAISED, LESS, MORE = "target cut", "target raised", "estimate cut", "estimate raised"
WARNED = "warning"
PROVEN = (DOWNGRADED, UPGRADED, SELL, ADVICE)       # of the three stocks: only by the memory

_LOWER, _HIGHER = r"(?:cut|lower|slash|trim|reduc|halv)\w*", r"(?:rais|lift|hik|boost|increas)\w*"
_AIM, _PROFIT = r"(?:targets?|PTs?|TPs?)", r"(?:profit|earnings|EPS)\b[^.;,]{0,20}?\b(?:estimate|forecast)s?"
# A rating begins with a capital, so “cuts output to hold prices” is none.
_WORST = r"(?-i:Sell|Underweight|Underperform|Reduce)"
_WORSE = rf"(?:{_WORST}|(?-i:Hold|Neutral|Equal[- ]?Weight|(?:Market|Sector|Peer)[- ](?:Perform|Weight)|In[- ]Line))"
_BEST = r"(?-i:(?:Strong |Conviction )?Buy|Overweight|Outperform)"


def _moved(verb: str, thing: str, short: str, korean: str = "") -> re.Pattern:
    """“cut its target”, “the target was cut”, “target −12%”."""
    return re.compile(rf"\b{verb}\b[^.;]{{0,50}}?\b{thing}\b|\b{thing}(?: (?:was|were|is|are|has|have|been|both|all|again))* {verb}\b|"
                      rf"\b{thing} {short}\d{korean}", re.I)


KINDS = {
    DOWNGRADED: re.compile(rf"\bdowngrad\w*\b(?![^.;]{{0,30}}\b(?:outlook|forecast|guidance|estimate))|\brating cut\b|"
                           rf"\b{_LOWER}\b[^.;,]{{0,40}}?\b(?:to {_WORSE}|rating)\b", re.I),
    UPGRADED: re.compile(rf"\bupgrad\w*\b(?! (?:its|their|an?|the (?!stock|share)|limits?|limitations?|restrictions?|"
                         r"curbs?|caps?|bans?|plans?|cycles?|paths?|rules?)\b)|"
                         rf"\b{_HIGHER}\b[^.;,]{{0,40}}?\b(?:to {_BEST}|rating)\b", re.I),
    SELL: re.compile(rf"\b(?:to|at|an?|its|rate[sd]?(?: [\w-]+){{0,3}}) {_WORST}\b|\b{_WORST} (?:rating|call|recommendation)\b", re.I),
    ADVICE: re.compile(r"\bwarn\w* investors\b|\b(?:warn\w*|tells?|told|urge[sd]?|advis\w+)\b[^.;]{0,40}?\b(?:sell|reduce|"
                       r"take profits?|get out|against (?:memory|chip|SK Hynix|Samsung|Micron))\b", re.I),
    CUT: _moved(_LOWER, _AIM, "[−-]", "|목표.{0,30}(?:하향|낮|내려|↓)"),
    RAISED: _moved(_HIGHER, _AIM, r"\+", "|목표.{0,30}(?:상향|높|올려|↑)"),
    LESS: _moved(_LOWER, _PROFIT, "[−-]"), MORE: _moved(_HIGHER, _PROFIT, r"\+"),
    WARNED: re.compile(r"\bwarn\w*", re.I)}
IN_HEADLINES = {**KINDS, **CHANGED, ADVICE: WARNS, WARNED: WARNS}


def _houses() -> dict[str, re.Pattern]:
    korean = defaultdict(set)
    for name, english in KOREAN_TO_ENGLISH_BROKER.items():
        korean[short_name(english)] |= {name} if re.search("(?:증권|투자)$", name) else set()
    names = {house: "|".join([rf"\b{re.escape(house)}\b", *sorted(papers)]) for house, papers in korean.items()}
    return {house: re.compile(pattern, re.I) for house, pattern in {**names, **NAMES}.items()}


HOUSES = _houses()
STOCKS = {stock: re.compile(pattern, re.I) for stock, pattern in WORDS.items()}
JOINED = re.compile(r"(?:'s|’s)?(?:, | and | & |, and |/| as well as )")
PART = re.compile(r"[;.]\s")
AGENCY = re.compile(r"moody|\bs&p\b|\bfitch\b", re.I)       # they rate debt, not shares
# “Citi cut its target after Samsung warned”, “Citi says Micron raised its sales target”: not Citi's step
OTHERS = re.compile(r"\b(?:hynix|samsung(?! securities)|micron|trendforce|gartner|idc|counterpoint|omdia|nvidia|apple|dell)"
                    r"(?: \w+)? $", re.I)
OWN = re.compile(rf"\b(?:{_AIM}|{_PROFIT})", re.I)


def on_file(report: Report) -> list[tuple[str, str]]:
    """House and step: those of the period, and what the two leaders did within a year. The writer is told both."""
    return [(house, did) for house, _, did in report.steps] + [
        (house, f"{crowd.stock}: {why}") for crowd in report.crowds for house, why in crowd.leaders.items() if why]


def unproven(text: str, steps: Iterable[tuple[str, str]], headlines: Iterable[str]) -> list[str]:
    """The steps the text tells that neither the memory nor a headline it may rest on knows."""
    steps, headlines, out = list(steps), list(headlines), []
    for part in PART.split(text):
        for kind, rule in KINDS.items():
            for hit in rule.finditer(part):
                noun = bool(OWN.match(hit[0]))          # “BNK's SK Hynix target cut”: the stock stands before it
                if kind in (WARNED, CUT, RAISED, LESS, MORE) and not noun and OTHERS.search(part[:hit.start()]):
                    continue
                near = part[max(0, hit.start() - 30):hit.end()] if noun else part[hit.start():hit.end() + 40]
                about = _stocks(near) or _stocks(part)
                houses = _who(part, hit)
                if not houses and kind in (DOWNGRADED, UPGRADED, SELL) and about - {ALL} and not AGENCY.search(part) \
                        and "alarm" not in part:
                    out.append(hit[0])          # a private author, or a house nobody knows
                out += [f"{house}, {hit[0]}" for house in houses if not (
                    any(name == house and KINDS[kind].search(did) and _same(about, _stocks(did)) for name, did in steps)
                    or any(_says(line, house, kind, about) for line in headlines))]
    return list(dict.fromkeys(out))


def _who(part: str, hit: re.Match) -> list[str]:
    """Who does it: “Bernstein and Citi downgraded …”, else “… downgraded by Citi”."""
    found = sorted({(m.start(), m.end(), house) for house, rule in HOUSES.items() for m in rule.finditer(part)})
    row = [f for f in found if f[0] < hit.start()][::-1] or [f for f in found if f[0] >= hit.start()]
    group = row[:1]
    for one in row[1:]:
        first, second = sorted((group[-1], one))
        if not JOINED.fullmatch(part[first[1]:second[0]]):
            break
        group.append(one)
    return [house for _, _, house in group]


def _stocks(text: str) -> set[str]:
    """Which of the three it is about, or “Memory”. Samsung Securities is a house."""
    text = HOUSES["Samsung Securities"].sub("", text)
    named = {stock for stock, rule in STOCKS.items() if stock != ALL and rule.search(text)}
    return named or ({ALL} if STOCKS[ALL].search(text) else set())


def _same(one: set[str], other: set[str]) -> bool:
    return not one or not other or ALL in one | other or bool(one & other)


def _says(line: str, house: str, kind: str, about: set[str]) -> bool:
    in_line = _stocks(line)
    if kind in PROVEN and (about or in_line) or about - {ALL} and not about & in_line:
        return False
    return bool(HOUSES[house].search(line) and IN_HEADLINES[kind].search(line))
