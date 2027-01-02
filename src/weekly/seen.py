"""Headlines that were read before, with the day each first came up.

Websites publish an old story again under a new date, and the news search takes it for a new one. In the fifth preview
(28 December 2026) Micron's outlook of June came back as news of 27 December. So a headline that was known before the
period is left out. The list begins with the stories the daily report had used since May 2026.

The list also knows what a single headline leaves open. “Micron Just Locked In $172 Billion” does not say what for; an
older one calls it an order book. `about` finds such headlines for the last check of a text (src/weekly/proof.py).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, timedelta
from typing import Iterable

from src.weekly.figures import amounts
from src.weekly.records import FOLDER
from src.weekly.words import plain, stems

FILE = FOLDER / "seen.tsv"              # one line per headline: day, tab, headline in plain words
LONG = 40                               # bytes; a shorter headline can be the same by chance
KEPT = timedelta(days=400)
RECENT = timedelta(days=60)             # how far back a headline may still explain one of this week
CLOSE, SHARED, AMOUNT = 14.0, 3, 9.0    # how rare the shared words have to be, how many of them, what a shared amount adds


def before(day: date) -> set[str]:
    """The headlines that first came up before `day`, in the form of collect.keys."""
    return {f"t:{headline}" for headline, first in _known().items() if first < day.isoformat()}


def add(headlines: Iterable[tuple[date, str]], today: date) -> None:
    """Notes new ones. Of one that is known already the first day counts."""
    known = _known()
    for day, headline in headlines:
        words = plain(headline)
        if len(words.encode()) >= LONG:
            known[words] = min(known.get(words, "9"), day.isoformat())
    oldest = (today - KEPT).isoformat()
    lines = sorted((day, words) for words, day in known.items() if day >= oldest)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text("".join(f"{day}\t{words}\n" for day, words in lines), encoding="utf-8")


def recent(until: date) -> list[tuple[str, str]]:
    """The headlines of the last two months with their days."""
    return [(day, words) for words, day in _known().items()
            if (until - RECENT).isoformat() <= day <= (until + timedelta(days=7)).isoformat()]


def about(text: str, headlines: list[tuple[str, str]], most: int = 3) -> list[tuple[str, str]]:
    """Those of them about the same amount or the same thing as one of the parts of a text, for each part the closest.

    A word counts the more, the fewer headlines have it.
    """
    every = [(day, words, stems(words), amounts(words)) for day, words in headlines]
    spread = Counter(stem for _, _, own, _ in every for stem in own)
    out: dict[str, str] = {}
    for part in re.split(r"[;.:]\s", text):
        own, sums = stems(part), amounts(part)
        ranked = sorted(((sum(math.log(len(every) / spread[w]) for w in own & theirs) + AMOUNT * bool(sums & theirs_too), day, words)
                         for day, words, theirs, theirs_too in every if len(own & theirs) >= SHARED or sums & theirs_too), reverse=True)
        out |= {words: day for weight, day, words in ranked[:most] if weight >= CLOSE}
    return [(day, words) for words, day in out.items()]


def _known() -> dict[str, str]:
    if not FILE.exists():
        return {}
    rows = (line.partition("\t") for line in FILE.read_text(encoding="utf-8").splitlines())
    return {words: day for day, _, words in rows if words}
