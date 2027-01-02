"""Numbers in sentences: which ones a text holds, and which of them another text does not know."""
from __future__ import annotations

import re

MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
UNITS = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
         "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12}
UNIT = r"(?i:k|mn?|bn?|tn?|thousand|million|billion|trillion)"
FIGURE = re.compile(rf"(?<![\w.])(\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?({UNIT})?\b")
# “22 Dec”, “Dec 18–28, 2026”, “Dec 22, 26 and 28”. But the second number of “Dec 18, 28%” is a figure.
ONE_DAY = r"(?:3[01]|[12]?\d)"
DAYS = rf"{ONE_DAY}(?:(?:\s?[-–—/,]\s?|\s(?:to|and)\s){ONE_DAY})*"
DAY = re.compile(rf"\b\d{{4}}-\d\d-\d\d\b|\b{DAYS} {MONTH}\b|\b{MONTH} {DAYS}(?![\d.,]*\d|\s?(?:%|{UNIT}\b))")


def figures(text: str) -> list[float]:
    """Every number of a text, once as written and once with its unit."""
    out = []
    for digits, unit in FIGURE.findall(_plain(text)):
        value = float(digits.replace(",", ""))
        out += [value, value * UNITS[unit.lower()]] if unit else [value]
    return out


def unknown(text: str, pool: list[float]) -> list[str]:
    """Figures of a sentence that the pool does not contain.

    Rounding is fine: “about 59%” fits 58.85%. Small counts, years and dates are not checked.
    """
    out = []
    for digits, unit in FIGURE.findall(_plain(DAY.sub(" ", text))):
        value = float(digits.replace(",", ""))
        if not unit and (value == int(value) and (value <= 12 or 2015 <= value <= 2040)):
            continue
        slack = 0.5 * 10 ** -len(digits.partition(".")[2]) * 1.02
        factor = UNITS[unit.lower()] if unit else 1.0
        if not any(abs(value - known) <= slack or abs(value * factor - known) <= slack * factor
                   for known in pool):
            out.append(f"{digits}{unit}")
    return out


def exact(text: str) -> set[float]:
    """The figures of a text that are no small counts and no years."""
    values = {digits: float(digits.replace(",", "")) for digits, _ in FIGURE.findall(_plain(text))}
    return {v for digits, v in values.items() if "." in digits or v >= 100 and not 2015 <= v <= 2040}


def measured(text: str) -> set[float]:
    """Amounts of money, percentages and weeks, however small."""
    return {float(a.replace(",", "")) for hit in MEASURED.finditer(text) for a in re.findall(r"\d[\d,]*(?:\.\d+)?", hit[0])}


# “$6.9 billion”, “−13.9%”, “3–8%”, “2 to 3 weeks”
MEASURED = re.compile(r"[$₩€]\s?\d[\d,.]*\d|[$₩€]\s?\d|\d[\d,.]*(?:\s?(?:[-–—]|to)\s?\d[\d,.]*)?\s?(?:%|percent\b|weeks?\b)")


SMALL = "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen".split()
ORDER = "second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split()
WORDS = {word: n for words in (SMALL, ORDER) for n, word in enumerate(words, 2)}
NUMBER = rf"(?:{'|'.join(SMALL)}|\d{{1,3}})"
IN_A_ROW = r"(?:consecutive|straight|successive)"
# “nine consecutive rises”, “5 and 20 days”, “8-month rally”, “9개월”, “eighth straight session”. “The fourth quarter” is none.
COUNTED = re.compile(
    rf"\b({NUMBER}(?:\s?(?:and|or|to|,|-|–)\s?{NUMBER})*)(?:[\s-]+(?:{IN_A_ROW}|monthly|weekly|daily|quarterly|trading|more)\b)*"
    r"(?:[\s-]+(?:rises?|gains?|increases?|hikes?|falls?|drops?|declines?|months?|weeks?|days?|sessions?|quarters?|years?)\b|"
    rf"개월|거래일|주|년)|\b({'|'.join(ORDER)})[\s-]+{IN_A_ROW}\b", re.I)


def counts(text: str) -> dict[int, str]:
    """How many months, rises or days in a row a text speaks of, in words or figures."""
    return {WORDS.get(n.lower()) or int(n): hit[0] for hit in COUNTED.finditer(text)
            for n in (re.findall(NUMBER, hit[1], re.I) if hit[1] else [hit[2]])}


# An amount with its unit, also in a headline without signs: “$6.9 billion”, “6 9 billion”.
AMOUNT = re.compile(rf"(?<![\w.,])(\d[\d,]*(?:\.\d+)?)\s?({UNIT})\b"), re.compile(rf"(?<![\w.,])(\d+ \d{{1,2}})\s({UNIT})\b")
LARGE = {"m": "million", "b": "billion", "t": "trillion"}
# What an amount is for: money that goes out, money that comes in, profit or debt. An order can be both.
OUT, IN, PROFIT, DEBT = "out", "in", "profit", "debt"
PURPOSE = {rf"order (?:book|backlog)s?|backlog|bookings?|revenues?|sales|sells?|sold": {IN},
           r"capex|capital|spend\w*|spent|invest\w*|outlays?|budgets?|expenditures?|buy|buys|buying|bought|purchas\w*": {OUT},
           r"orders?|ordered|ordering|contracts?|contracted|agreements?|deals?": {OUT, IN},
           r"profits?|incomes?|earn\w*|loss(?:es)?": {PROFIT}, r"debts?|bonds?|loans?|borrow\w*|financ\w*|fund\w*": {DEBT}}
PURPOSE_WORD = re.compile("|".join(rf"(?P<p{n}>\b(?:{words})\b)" for n, words in enumerate(PURPOSE)), re.I)


def amounts(text: str) -> set[str]:
    """“$172B” and “172 billion” as one and the same: “172 billion”."""
    return {f"{re.sub(r'[.,]', ' ' if '.' in n else '', n)} {LARGE[unit[0].lower()]}" for pattern in AMOUNT
            for n, unit in pattern.findall(re.sub(r"[−–—~₩$€¥%×+]", " ", text)) if unit[0].lower() in LARGE}


def purposes(text: str) -> dict[str, set[str]]:
    """The words of a text that say what an amount is for, each with the ways it can be meant."""
    senses = list(PURPOSE.values())
    return {hit[0].lower(): senses[int(hit.lastgroup[1:])] for hit in PURPOSE_WORD.finditer(text)}


def unpurposed(text: str, sources: list[str]) -> list[tuple[str, str, str]]:
    """Amounts of a text with a purpose that none of the sources gives them: amount, purpose, a source that gives another.

    “Micron locked in $172 billion in capex commitments” stood on the page of the twelfth preview. The headline said “Micron
    Just Locked In $172 Billion” and no more; an older one called it an order book.
    """
    out = []
    for part in re.split(r"[;,.:]\s", text):
        said = purposes(part)
        for amount in amounts(part) if said else ():
            known = [line for line in sources if amount in amounts(line)]
            meant = [(line, set().union(*purposes(line).values())) for line in known]
            if known and not any(senses & theirs for senses in said.values() for _, theirs in meant):
                out.append((amount, next(iter(said)), next((line for line, theirs in meant if theirs), "")))
    return out


def _plain(text: str) -> str:
    return re.sub(r"[−–—~₩$€%×+]", " ", text)
