"""The sentences of a report, and nothing else.

They come from the writer (src/weekly/writer.py). A sentence may point to news
items by number; the page turns the numbers into dated links.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Said:
    text: str
    news: list[int] = field(default_factory=list)


@dataclass
class Card:
    stand: Said                 # where the signal stands
    week: Said                  # what the week added; empty text if nothing


@dataclass
class Theme:
    title: str
    items: list[Said]


@dataclass
class Words:
    headline: str
    changed: list[Said]
    matters: list[Said]
    same: list[Said]
    moves: dict[str, Said] = field(default_factory=dict)        # by signal id
    cards: dict[str, Card] = field(default_factory=dict)        # by signal id
    chance_reason: str = ""
    themes: list[Theme] = field(default_factory=list)
    analysts: str = ""
    next: list[Said] = field(default_factory=list)

    def sentences(self) -> list[tuple[str, Said]]:
        """Every text with the place it stands in, for the check."""
        out = [("headline", Said(self.headline)), ("chance_reason", Said(self.chance_reason)),
               ("analysts", Said(self.analysts))]
        for place in ("changed", "matters", "same", "next"):
            out += [(place, s) for s in getattr(self, place)]
        out += [(f"moves/{i}", s) for i, s in self.moves.items()]
        for i, card in self.cards.items():
            out += [(f"cards/{i}", card.stand), (f"cards/{i}", card.week)]
        for theme in self.themes:
            out += [("themes", Said(theme.title))] + [("themes", s) for s in theme.items]
        return [(place, s) for place, s in out if s.text]
