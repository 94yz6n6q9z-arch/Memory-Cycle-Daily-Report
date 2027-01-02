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
from src.weekly.words import Said, Words, plain, stems

logger = logging.getLogger(__name__)

MAX_TOKENS = 1200
SAID, OPEN, WRONG = "said", "open", "wrong"
MOST, MEASURED = 10, 5              # sources of one text, and lines of what the program has measured
LONGER = 4                          # words by which a correction may be longer

RULES = """You are the last check of one text in a weekly report on the memory chip cycle. It goes to a private investor, \
who must not read anything that its sources do not say.

You get the text and its sources: headlines with date and publisher, some with the first words of the article, and lines \
that the program has measured. There may also be other headlines on the same matter, in small letters and without signs. The \
text does not rest on those, but they can show who did it or what an amount is for. You know nothing else. A headline is \
short: it drops words, names two companies in one line, and its subject can stand far from its verb.

1. Take the text apart into statements with one subject each: who does what, how much, when, why.
2. For each statement find out who does it in the sources, as they mean it. In "Shares of X fall as rival Y wins an order, \
despite a record quarter" the record quarter is X's. In "Bank cuts estimates for X" the bank cuts them, not X. In "X hit by \
lower target" nobody at X has lowered anything. What a broker forecasts for a company is not what the company forecasts. \
Words like "this stock" or "this town" hide who it is. Then the source does not say it, and the companies named beside it \
are not meant.
3. Judge each statement:
- said: the sources say it of the same subject, with the same figure for the same thing, and just as sure. A forecast stays a \
forecast, "wants" is not "has", "up to" is not the figure itself. Other words for the same are fine, and so is less than the \
sources say.
- open: the sources leave open what the text states, for example what an amount is for, how many months in a row, in how \
many papers it stood, or why it happened.
- wrong: the sources or the other headlines say something else, or say it of somebody else.
4. Write the text again with nothing in it but what is said. If every statement is said, give it back letter by letter. Else \
change as little as possible: put a statement right if the sources or the other headlines say in so many words what is \
right, and take it out if not. Add nothing else. If nothing is left, the text is empty.

Answer:
- statements: for each one the statement in a few words, who (the subject in the text), source_who (who does it in the \
sources, empty if they do not say), verdict, and proof: the words that show it, 2 to 15 of them copied letter by letter from \
one line, empty if there are none
- text: the text after step 4"""

FORM = _object(statements=_list(_object(statement=TEXT, who=TEXT, source_who=TEXT,
                                        verdict={"type": "string", "enum": [SAID, OPEN, WRONG]}, proof=TEXT)), text=TEXT)


def resting(words: Words) -> dict[str, Said]:
    """The texts that rest on news, each under its name, with the headline and the outlook, which name none."""
    return {place: said for place, said in places(words).items()
            if said.news and not place.startswith("stands/") or place in ("headline", "next")}


def measured(proven: str) -> list[str]:
    """What the program has measured, line by line. Of a signal only what is printed beside it."""
    cells = [line.split(" | ") for line in proven.splitlines()]
    return [f"{c[1]}: {c[5]}" if c[0].startswith("- t") and len(c) > 9 else " | ".join(c).lstrip("- ")
            for c in cells if len(c) < 10 or c[0].startswith("- t") and c[5] != "—"]


def sources(said: Said, news: list[News], lines: Iterable[str] = ()) -> list[str]:
    """What a text may rest on: its news, and what the program has measured and the text speaks of."""
    own = stems(said.text)
    named = [n for n in news if n.number in said.news] if said.news else sorted(
        (n for n in news if len(own & stems(n.title)) > 2), key=lambda n: -len(own & stems(n.title)))
    told = [f"{day_text(n.day, year=True)} | {n.source} | {n.title}" + (f" | {n.own}" if n.own else "") for n in named[:MOST]]
    close = sorted(((len(own & stems(line)) + 3 * bool(exact(said.text) & exact(line)), line) for line in lines), reverse=True)
    return told + [f"measured by the program | {line}" for weight, line in close[:MEASURED] if weight > (3 if said.news else 2)]


def request(said: Said, given: list[str], others: Iterable[str] = (), model: str = SONNET_MODEL) -> dict[str, Any]:
    part = lambda name, lines: f"<{name}>\n" + "\n".join(lines or ["none"]) + f"\n</{name}>"
    return {"model": model, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES,
            "messages": [{"role": "user", "content": "\n\n".join(
                [part("text", [said.text]), part("sources", given), part("other_headlines", list(others))])}],
            "output_config": {"format": {"type": "json_schema", "schema": FORM}}}


def requests(words: Words, report: Report, proven: str, headlines: list[tuple[str, str]]) -> dict[str, tuple[dict, list[str]]]:
    """The question about each text, and the lines its proofs come from."""
    out, lines = {}, measured(proven)
    for place, said in resting(words).items():
        given = sources(said, report.news, lines)
        titles = {plain(n.title) for n in report.news if n.number in said.news}
        others = [f"{day} | {words}" for day, words in seen.about(said.text, headlines) if words not in titles]
        if given:                                       # else there is nothing to compare it with
            out[place] = request(said, given, others), given + others
    return out


def settled(old: str, answer: str, given: list[str]) -> str:
    """The text after the third look. Without a usable answer it stays, for the checks by code still hold."""
    try:
        raw = json.loads(answer)
    except ValueError:
        raw = json_repair.loads(answer)
    found = raw.get("statements") if isinstance(raw, dict) else None
    if not isinstance(found, list) or not found:
        logger.warning(f"third look: no usable answer: {answer[:200]!r}")
        return old
    whole = plain(" ".join(given))
    loose = [str(s.get("statement") or "") for s in found if isinstance(s, dict)
             and (s.get("verdict") != SAID or (plain(str(s.get("proof") or "")) or "—") not in whole)]
    if not loose:
        return old
    new = str(raw.get("text") or "").strip()
    if plain(new) == plain(old):                        # it found something and left it in
        new = backed(old, loose, old)
    fits = len(new.split()) <= len(old.split()) + LONGER and 3 * len(stems(new) & stems(old)) >= len(stems(new))
    logger.info(f"third look: “{old}” → “{new if fits else ''}” ({'; '.join(loose)})")
    return new if fits else ""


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
        moves=by_signal("moves"), lines=by_signal("lines"))
