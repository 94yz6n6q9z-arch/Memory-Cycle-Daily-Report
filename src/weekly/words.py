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
SMALL = set("and are but does for from has have its not than that the their this was were will with".split())
# How a part begins that can go without harm to the rest: “…, reinforcing the gap”, “…, though …”, “…, the clearest …”.
TAIL = re.compile(r"(?:also |further |thus )?(?:\w+ing|with|without|as|though|although|but|while|whereas|which|so|because|"
                  r"after|despite|since|consistent|due|amid|for|in|signal\w*|and|the|an?)\b", re.I)
LABEL = re.compile(r"[^:;.]{1,40}: ")       # “DRAM spot: ”, the first words of a point
# “Samsung and SK hynix Filled the Coffers; Now This Place Will Lose Government Grants” hides who it is. The writer and two
# checks took it for the two companies. Of 400 headlines of a week three are like that.
HIDDEN = re.compile(
    r"\bth(?:is|ese) (?!(?:weeks?|years?|months?|quarters?|times?|days?|mornings?|decade|is|was|are|has|had|will|would|could|can|may|"
    r"might|should|means|shows|says|hits|lifts|puts|sends|makes|gives|turns|keeps|leaves|helps|hurts|explains)\b)(?:[\w()-]+ ){0,4}?"
    r"(?:places?|towns?|city|cities|county|region|stocks?|company|companies|chip ?makers?|firms?|names?|giants?|suppliers?|plays?|"
    r"etfs?|leaders?|winners?|picks?)\b", re.I)

# “Amazon: Wall Street Wants Spending Cuts-I Don't” became “Amazon is resisting calls to cut its spending”. The “I” is a
# private author. What somebody says between quotation marks has a speaker and stays.
QUOTED = re.compile(r"[“\"‘'](?:[^”\"’']|(?<=\w)[’'](?=\w))*[”\"’'](?!\w)")
PERSONAL = re.compile(r"(?<![\w.])(?<!\b[Pp]hase )(?<!\b[Pp]art )(?<!\b[Tt]ype )(?:I|My|my)\b(?!\.)")
RELATIVE_YEAR = re.compile(r"\b(this|next|last) year\b(?:['’]s)?(?: \((20\d\d)\))?", re.I)


def private(title: str) -> bool:
    """Does a headline tell what its author does or thinks?"""
    return bool(PERSONAL.search(QUOTED.sub(" ", title)))


def dated(title: str, year: int) -> str:
    """The headline with the year it means: “Q1 Next Year (2027)”. A report of January reads headlines of December."""
    return RELATIVE_YEAR.sub(lambda hit: f"{hit[0]} ({year + {'this': 0, 'next': 1, 'last': -1}[hit[1].lower()]})", title)


def undated(text: str) -> str:
    """“Demand next year (2027)” as a sentence says it: “demand in 2027”."""
    def year(hit: re.Match) -> str:
        if not hit[2]:
            return hit[0]
        before = text[:hit.start()].rstrip().rpartition(" ")[2].lower()
        fits = re.fullmatch(r"q[1-4]|[12]h|h[12]|[12]q|quarter|half|in|for|of|by|since|from|until|through|during|early|late|mid", before)
        return hit[2] + ("'s" if re.search(r"['’]s", hit[0]) else "") if fits or "’s" in hit[0] or "'s" in hit[0] else f"in {hit[2]}"
    return RELATIVE_YEAR.sub(year, text)


def plain(text: str) -> str:
    """A text in small letters and without signs, to compare it with another one."""
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def stems(text: str) -> set[str]:
    """The words that carry the sense, cut short, so that “reduce” and “reduces” are one."""
    return {w[:5] for w in plain(text).split() if w.isdigit() or (len(w) > 2 and w not in SMALL)}


def repeats(text: str, other: str) -> bool:
    """Do most words of the text stand in the other one already?"""
    words = {w for w in plain(text).split() if len(w) > 3 or w.isdigit()}
    return bool(words) and len(words & set(plain(other).split())) >= 0.6 * len(words)


def apart(stand: str, line: str) -> str:
    """The text under “where we stand” without the sentences that “new this week” tells. One always stays.

    Only the page leaves them out. The next report prints the whole text, when they are news no more.
    """
    return " ".join(s for s in sentences(stand) if not repeats(s, line)) or stand


def shorter(text: str) -> list[str]:
    """The text without one of its parts: a remark in brackets, the end of a half, a half or a sentence."""
    label = LABEL.match(text)
    label = label[0] if label else ""
    body = text[len(label):]
    out = [body[:m.start()] + body[m.end():] for m in re.finditer(r" \([^()]*\)", body)]
    every = sentences(body)
    for n, sentence in enumerate(every):
        halves = sentence.split("; ")
        fewer = [halves[:h] + halves[h + 1:] for h in range(len(halves)) if len(halves) > 1]
        for h, half in enumerate(halves):
            for joint in re.finditer(r", | — | – | (?=(?:as|while|after) [A-Z])", half):
                if joint[0] != ", " or TAIL.match(half[joint.end():]):
                    fewer.append([*halves[:h], half[:joint.start()], *halves[h + 1:]])
        for kept in fewer:
            whole = "; ".join(kept).rstrip(".")
            if sentence[:1].isupper():
                whole = whole[:1].upper() + whole[1:]
            out.append(" ".join([*every[:n], f"{whole}.", *every[n + 1:]]))
        if len(every) > 1:
            out.append(" ".join(every[:n] + every[n + 1:]))
    return [f"{label}{part}" for part in out]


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
        """At most so many entries. No point tells what another one tells, and no news what stands further up."""
        said: list[Said] = []
        for s in self.points:
            if not any(repeats(s.text, p.text) for p in said):
                said.append(s)
        told = {n for place, s in self.sentences() if place != "news" for n in s.news}
        others = []
        for s in self.news:
            if not told & set(s.news):
                others.append(s)
                told |= set(s.news)
        return replace(self, points=said[:points], news=others[:news])
