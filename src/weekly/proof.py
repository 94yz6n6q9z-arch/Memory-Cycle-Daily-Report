"""The third look: every text alone, with nothing but its sources.

The second reading has the whole report before it. In the silent builds of 2 January 2027 it let pass that “CXMT began HBM4E
production”, which SK Hynix had done. A headline is short and may name two companies in one line. So each text that rests on
news is looked at once more by itself: who does it in the text, and who in the sources? Beside them stand older headlines
about the same thing from the list of src/weekly/seen.py. They often say plainly what a single one leaves open.
"""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from typing import Any, Iterable, Optional

import json_repair

from src.config import SONNET_MODEL
from src.weekly import seen
from src.weekly.editor import TEXT, _list, _object, backed, places
from src.weekly.figures import exact
from src.weekly.layout import day_text
from src.weekly.model import News, Report
from src.weekly.words import Said, Words, dated, plain, stems, undated

logger = logging.getLogger(__name__)

MAX_TOKENS = 1200
SAID, OPEN, WRONG = "said", "open", "wrong"
MOST, MEASURED = 10, 5              # sources of one text, and lines of what the program has measured
LONGER = 8                          # words by which a correction may be longer

RULES = """You are the last check of one text in a weekly report on the memory chip cycle. It goes to a private investor, \
who must not read anything that its sources do not say.

You get the text and its sources: headlines with date and publisher, some with the first words of the article, and lines \
that the program has measured. What the program has measured is true. There may also be other headlines on the same matter, \
in small letters and without signs. They can show who did it or what an amount is for. You know nothing else. A headline is \
short: it drops words, names two companies in one line, and its subject can stand far from its verb.

1. Take the text apart into statements with one subject each: who does what, how much, when, why.
2. For each statement find out who does it in the sources, as they mean it. In "Shares of X fall as rival Y wins an order, \
despite a record quarter" the record quarter is X's. In "Bank cuts estimates for X" the bank cuts them, not X. In "X hit by \
lower target" nobody at X has lowered anything. What a broker forecasts for a company is not what the company forecasts. \
Words like "this stock" or "this town" hide who it is. Then the source does not say it, and the companies named beside it \
are not meant.
3. Judge each statement:
- said: a source, a measured line or another headline says it of the same subject, with the same figure for the same thing, \
and as sure. Other words for the same are fine ("the IT industry does not buy" and "device makers do not buy"), and so is \
less than the sources say. A rounded figure is fine, and so is a year in place of "next year": in a headline of December \
2026 that is 2027.
- open: the sources leave open what the text states, for example what an amount is for, how many months in a row, in how \
many papers it stood, or why it happened.
- wrong: they say something else, or say it of somebody else, or only as a forecast, a wish, a question or an upper limit.
A statement is open or wrong only if a reader who then looks at the sources would feel misled.
4. Write the text again with nothing in it but what is said. If every statement is said, give it back letter by letter. Else \
change as little as possible and keep all that is said. Put a statement right if the sources or the other headlines say in \
so many words what is right ("may have bought ahead", "up to 284"), and take it out only if they do not. Add nothing else. \
Keep the years of the text, and never write "next year" or "this year". If nothing is left, the text is empty.

Answer:
- statements: for each one the statement in a few words, who (the subject in the text), source_who (who does it in the \
sources, empty if they do not say), verdict, and proof: the words of one line that show it, empty if there are none
- text: the text after step 4"""

FORM = _object(statements=_list(_object(statement=TEXT, who=TEXT, source_who=TEXT,
                                        verdict={"type": "string", "enum": [SAID, OPEN, WRONG]}, proof=TEXT)), text=TEXT)


def resting(words: Words) -> dict[str, Said]:
    """The texts that rest on news, each under its name. The headline, the outlook and a new text on where a signal stands
    name none, but the latter is printed for weeks."""
    return {place: said for place, said in places(words).items()
            if said.news or place in ("headline", "next") or place.startswith("stands/")}


def measured(proven: str) -> list[str]:
    """What the program has measured, line by line. Of a signal only what is printed beside it."""
    cells = [line.split(" | ") for line in proven.splitlines()]
    return [f"{c[1]}: {c[5]}" if c[0].startswith("- t") and len(c) > 9 else " | ".join(c).lstrip("- ")
            for c in cells if len(c) < 10 or c[0].startswith("- t") and c[5] != "—"]


def sources(said: Said, news: list[News], lines: Iterable[str] = ()) -> list[str]:
    """What a text may rest on: its news, and what the program has measured and the text speaks of."""
    own = stems(said.text)
    named = [n for n in news if n.number in said.news]
    told = [f"{day_text(n.day, year=True)} | {n.source} | {dated(n.title, n.day.year)}" + (f" | {n.own}" if n.own else "")
            for n in named[:MOST]]
    close = sorted(((len(own & stems(line)) + 3 * bool(exact(said.text) & exact(line)), line) for line in lines), reverse=True)
    return told + [f"measured by the program | {line}" for weight, line in close[:MEASURED] if weight > 2]


def _found(words: Words, said: Said, news: list[News]) -> Said:
    """A text that names no news, with those it seems to rest on: the news of the texts that tell the same, then others."""
    own = stems(said.text)
    near = [n for other in words.sentences() if other[1].news and len(own & stems(other[1].text)) > 1 for n in other[1].news]
    near += [n.number for n in sorted(news, key=lambda n: -len(own & stems(n.title))) if len(own & stems(n.title)) > 2]
    return replace(said, news=list(dict.fromkeys(near)))


def request(said: Said, given: list[str], others: Iterable[str] = (), model: str = SONNET_MODEL) -> dict[str, Any]:
    part = lambda name, lines: f"<{name}>\n" + "\n".join(lines or ["none"]) + f"\n</{name}>"
    return {"model": model, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES,
            "messages": [{"role": "user", "content": "\n\n".join(
                [part("text", [said.text]), part("sources", given), part("other_headlines", list(others))])}],
            "output_config": {"format": {"type": "json_schema", "schema": FORM}}}


def requests(words: Words, report: Report, proven: str, headlines: list[tuple[str, str]],
             file: str = "") -> dict[str, tuple[dict, list[str]]]:
    """The question about each text, and the lines it is compared with. `file`: the material with the notes on file."""
    out, lines = {}, measured(proven)
    for place, said in resting(words).items():
        if not said.news and place != "next":
            said = _found(words, said, report.news)
        given = sources(said, report.news, lines)
        if place.startswith("stands/"):
            given += [f"on file before | {cells[8]}" for cells in (line.split(" | ") for line in file.splitlines())
                      if cells[0] == f"- {place[7:]}" and len(cells) > 9 and cells[8] != "—"]
        titles = {plain(n.title) for n in report.news if n.number in said.news}
        others = [f"{day} | {dated(title, int(day[:4]))}" for day, title in seen.about(said.text, headlines) if title not in titles]
        if given:                                       # else there is nothing to compare it with
            out[place] = request(said, given, others), given + others
    return out


def settled(old: str, answer: str, given: list[str]) -> str:
    """The text after the third look. Without a usable answer it stays, for the checks by code still hold.

    The verdict counts. In the thirteenth preview the line on the contract price fell, although it was judged right: its
    proof was put together from two lines. And a correction that was too long took the whole text with it.
    """
    try:
        raw = json.loads(answer)
    except ValueError:
        raw = json_repair.loads(answer)
    found = [s for s in (raw.get("statements") or [] if isinstance(raw, dict) else []) if isinstance(s, dict)]
    if not found:
        logger.warning(f"third look: no usable answer: {answer[:200]!r}")
        return old
    loose = [str(s.get("statement") or "") for s in found if s.get("verdict") != SAID]
    whole = plain(" ".join(given))
    for s in found:
        if s.get("verdict") == SAID and plain(str(s.get("proof") or "")) not in whole:
            logger.info(f"third look: said, but not in these words: {s.get('statement')} ({s.get('proof')})")
    if not loose:
        return old
    told = new = undated(str(raw.get("text") or "").strip())
    if plain(new) == plain(old) or len(new.split()) > len(old.split()) + LONGER or 3 * len(stems(new) & stems(old)) < len(stems(new)):
        new = backed(old, loose, old)                   # left in, too long or another story: only what is wrong goes
        new = "" if new == old else new                 # and if that cannot be told apart, the whole text
    logger.info(f"third look: “{old}” → “{new}” ({'; '.join(loose)})" + (f", not taken: “{told}”" if told != new else ""))
    return new


def corrected(words: Words, texts: dict[str, str]) -> Words:
    """The words with these texts in place of the old ones, by name."""
    def part(name: str) -> dict[str, Optional[str]]:
        return {place.partition("/")[2]: text for place, text in texts.items() if place.startswith(f"{name}/")}

    def listed(name: str) -> list[Said]:
        new = part(name)
        every = [replace(s, text=new.get(str(n), s.text)) for n, s in enumerate(getattr(words, name), 1)]
        return [s for s in every if s.text]

    def by_signal(name: str) -> dict[str, Said]:
        new = part(name)
        return {i: replace(s, text=new.get(i, s.text)) for i, s in getattr(words, name).items()}
    return replace(words, headline=texts.get("headline", words.headline), next=replace(
        words.next, text=texts.get("next", words.next.text)), points=listed("points"), news=listed("news"),
        moves=by_signal("moves"), stands={i: s for i, s in by_signal("stands").items() if s.text}, lines=by_signal("lines"))
