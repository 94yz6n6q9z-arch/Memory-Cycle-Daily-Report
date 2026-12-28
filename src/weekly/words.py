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

    def filled(self, spare: Words) -> Words:
        """What the check took out of these words, from another try. A line that lost its text still has its sources."""
        lost = {i for i, s in self.lines.items() if s.news and not s.text and i in spare.lines and spare.lines[i].text}
        return replace(self, moves={**spare.moves, **self.moves}, stands={**spare.stands, **self.stands},
                       lines={i: spare.lines[i] if i in lost else s for i, s in self.lines.items()})

    def told_once(self, points: int, news: int) -> Words:
        """At most so many entries, and no story among the news that stands further up already."""
        told = {n for place, s in self.sentences() if place != "news" for n in s.news}
        others = []
        for s in self.news:
            if not told & set(s.news):
                others.append(s)
                told |= set(s.news)
        return replace(self, points=self.points[:points], news=others[:news])
