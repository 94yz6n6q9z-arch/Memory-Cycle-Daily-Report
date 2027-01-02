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


def _plain(text: str) -> str:
    return re.sub(r"[−–—~₩$€%×+]", " ", text)
