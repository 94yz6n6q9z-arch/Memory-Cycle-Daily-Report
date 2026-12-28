"""Headlines that were read before, with the day each first came up.

Websites publish an old story again under a new date, and the news search takes it for a new one. In the fifth preview
(28 December 2026) Micron's outlook of June came back as news of 27 December. So a headline that was known before the
period is left out. The list begins with the stories the daily report had used since May 2026.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Iterable

from src.weekly.records import FOLDER
from src.weekly.words import plain

FILE = FOLDER / "seen.tsv"              # one line per headline: day, tab, headline in plain words
LONG = 40                               # bytes; a shorter headline can be the same by chance
KEPT = timedelta(days=400)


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


def _known() -> dict[str, str]:
    if not FILE.exists():
        return {}
    rows = (line.partition("\t") for line in FILE.read_text(encoding="utf-8").splitlines())
    return {words: day for day, _, words in rows if words}
