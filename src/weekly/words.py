"""The sentences of a report, and nothing else.

They come from the writer (src/weekly/writer.py). A sentence may point to news
items by number; the page turns the numbers into dated links.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?]”))\s+(?=[A-Z0-9“₩$~])")
# A point after these ends no sentence.
SHORT_FORM = re.compile(r"\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec|vs|No|Inc|Co|Corp|approx|[A-Z])\.$")


def plain(text: str) -> str:
    """A text in small letters and without signs, to compare it with another one."""
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def repeats(text: str, other: str) -> bool:
    """Do most words of the text stand in the other one already?"""
    words = {w for w in plain(text).split() if len(w) > 3 or w.isdigit()}
    return bool(words) and len(words & set(plain(other).split())) >= 0.6 * len(words)


def apart(stand: str, line: str) -> str:
    """The text under “where we stand” without the sentences that “new this week” tells. One always stays.

    Only the page leaves them out. The next report prints the whole text, when they are news no more.
    """
    return " ".join(s for s in sentences(stand) if not repeats(s, line)) or stand


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for part in END.split(text.strip()):
        if out and SHORT_FORM.search(out[-1]):
            out[-1] += f" {part}"
        elif part:
            out.append(part)
    return out


@dataclass
class Said:
    text: str
    news: list[int] = field(default_factory=list)


@dataclass
class Words:
    headline: str
    points: list[Said]                                      # what the reader must know, the most important first
    next: Said = field(default_factory=lambda: Said(""))    # which coming event could move what
    moves: dict[str, Said] = field(default_factory=dict)    # by signal id: why a status changed
    stands: dict[str, Said] = field(default_factory=dict)   # by signal id: where it stands
    lines: dict[str, Said] = field(default_factory=dict)    # by signal id: what the week brought
    news: list[Said] = field(default_factory=list)          # other stories of the week

    def sentences(self) -> list[tuple[str, Said]]:
        """Every text with the place it stands in, for the check."""
        out = [("headline", Said(self.headline)), ("next", self.next)]
        out += [(place, s) for place in ("points", "news") for s in getattr(self, place)]
        out += [(f"{place}/{i}", s) for place in ("moves", "stands", "lines") for i, s in getattr(self, place).items()]
        return [(place, s) for place, s in out if s.text]

    def told_once(self, points: int, news: int) -> Words:
        """At most so many entries, and no story among the news that stands further up already."""
        told = {n for place, s in self.sentences() if place != "news" for n in s.news}
        others = []
        for s in self.news:
            if not told & set(s.news):
                others.append(s)
                told |= set(s.news)
        return replace(self, points=self.points[:points], news=others[:news])
