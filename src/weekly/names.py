"""Names in sentences: which of them the sources of a sentence do not give.

In the seventh preview (28 December 2026) cloud companies “shift orders to CXMT” in the news of the week. That stood in
an old note, and the item named as the source says nothing of it. A director of Micron was called an “officer”.
"""
from __future__ import annotations

import re

from src.weekly.words import plain

CAPITAL = re.compile(r"(?<![\w.])[a-z]*[A-Z]\w*(?:&\w+)?")
ROLE = re.compile(r"\b(?:CEO|CFO|COO|CTO|chair(?:man|woman|person)?|directors?|officers?|presidents?|founders?|"
                  r"executives?)\b", re.I)
BEGINS = re.compile(r"(?:^|[.:!?])[\s“\"'(]*$")
# Words with a capital letter that belong to nobody.
COMMON = set("""jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july august september
    october november december mon tue wed thu fri sat sun monday tuesday wednesday thursday friday saturday sunday christmas
    us usa uk eu korea korean seoul china chinese beijing taiwan taiwanese japan japanese asia asian europe european american
    western wall street big tech ai agi pc dram nand hbm ddr ddr3 ddr4 ddr5 lpddr lpddr4 lpddr5 lpddr5x gddr gpu cpu asic ssd
    hdd oem odm lta ltas capex opex ocf fcf eps pe asp wfe fy q1 q2 q3 q4 h1 h2 1q 2q 3q 4q 1h 2h usd krw yoy qoq mom ytd ipo
    etf buy sell hold neutral outperform underperform overweight underweight i""".split())
SAME = {"bofa": "bank of america", "tsmc": "taiwan semiconductor", "msft": "microsoft", "amat": "applied materials",
        "mu": "micron", "dramexchange": "trendforce", "aws": "amazon web services"}


def of(text: str) -> set[str]:
    """Everybody a text names, in small letters."""
    return {hit[0].lower() for hit in CAPITAL.finditer(text)
            if re.search(r"[A-Z0-9]", hit[0][1:]) or not BEGINS.search(text[:hit.start()])} - COMMON


def unknown(text: str, source: str) -> list[str]:
    """Names and offices of the text that the source does not give.

    The first word of a sentence has its capital letter from there and is not checked, unless it has a second one.
    """
    known = plain(source)
    for short, long in SAME.items():
        if short in known.split() or long in known:
            known += f" {short} {long}"
    known = COMMON | set(known.split())
    said = [hit[0] for hit in CAPITAL.finditer(text)
            if re.search(r"[A-Z0-9]", hit[0][1:]) or not BEGINS.search(text[:hit.start()])] + ROLE.findall(text)
    return [w for w in dict.fromkeys(said) if not {w.lower(), w.lower().rstrip("s")} & known]
