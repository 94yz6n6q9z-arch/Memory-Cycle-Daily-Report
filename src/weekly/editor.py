"""The second reading: every sentence against the news it names.

The writer has all the facts and still says more than they do now and then. In the fourth preview (28 December 2026) one
private author on Seeking Alpha became “two sell-side downgrades”, with a reason that no source gave. Code finds a wrong
figure, not a wrong claim. So the large model reads the texts again and corrects them. For each claim it has to copy the
words that prove it: asked only for a verdict, it let “fell 4% on the news” pass, where the source said “despite” (fifth
preview). It takes the place of a second version of the whole text, which was as likely to bring new mistakes.
"""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from typing import Any

import json_repair

from src.config import SONNET_MODEL
from src.weekly.layout import day_text
from src.weekly.model import Report
from src.weekly.words import Said, Words, plain

logger = logging.getLogger(__name__)

MAX_TOKENS = 10000
RIGHT, CHANGED, DROP = "right", "changed", "drop"

RULES = """You are the second reader of a weekly report on the memory chip cycle, before it goes to one private investor. \
A writer has written the <texts> from the <material>. The material is right except for the assessments, which are the notes \
of a first reader. The writer sometimes says more than the sources do: it adds a reason that no source gives, turns a private \
author into a broker, counts one event twice, puts the figure of one article beside the number of another, or tells a \
possibility as a fact.

Take every text apart into its claims: who, what, how much, when, why. For each one copy the words that prove it.

What proves a claim
- The news items the text names. They are listed below it.
- What the program has printed: PERIOD, SIGNALS THAT CHANGED, the figures "printed beside it", PRICES, DRAM, LAST RESULTS, \
ANALYST MOVES and COMING EVENTS.
- An assessment and a note "on file before" prove nothing about this week. Only a text under "stands" may rest on them.
- If another news item of the material says it, the claim stays and that item is named as well or instead.
- The proof says the same as the claim. "Falls 4% despite the new product" is no proof for "fell 4% on the news".

What is wrong
- A claim that nothing proves, above all a cause, a motive or a judgement such as "confirms", "consistent with", "despite" \
or "as evidence of".
- An old story as news. The date of an item is the day it was published, and websites print old stories again under a new \
date. A result or an outlook of a company that does not fit LAST RESULTS is from an older quarter.
- A downgrade, a new target or another call of an analyst without the name of the firm. The website that reports a call is \
not the firm, authors on Seeking Alpha, The Motley Fool and similar sites are private persons, and an article about a call \
is no second one. Take such a call out and keep the rest of the text.
- Two articles about one event told as two events.
- "could", "may", "reportedly" or a question in the source, but a plain fact in the text.
- A move of a share price after the day of the prices (see PERIOD) without its date.
- A second figure for what the program prints beside the text, such as another P/E.
- Under "stands": the limit from "on when" in place of the figure that was measured or forecast, a word on this week, or a \
story of this week although the fact the status rests on is "on file before". For a partially fired signal also no word on \
what fired it.
- Under "lines": what "stands" says of the same signal already. Say what else the week brought, or drop the line.
- What <faults> lists. The program has found these. "has no text" means that a text is missing: write it.

How to correct
- Leave a text that is right exactly as it is. Style is no reason for a change.
- Take out what is not proven, or say what the source says. Add nothing that the reader does not need.
- The new text is no longer than the old one, in plain English, and begins the same way. No status words in headline, points, \
next and news. No today, yesterday, tomorrow, overnight or daily. No source, link or news number inside the text.
- If nothing worth saying is left, drop the text.

Answer with one entry per text, in the order given, and one for each missing text:
- place: as given, for example lines/t4_layoffs
- claims: each claim of the text in a few words, with its proof: 3 to 15 words copied letter by letter from an item or the \
material. If nothing proves it, the proof is empty
- verdict: right, changed or drop. A text with an empty proof is not right
- text: the whole new text if changed, else empty
- news: the numbers of the items the new text rests on if changed, else empty"""



def _object(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _list(of: dict) -> dict:
    return {"type": "array", "items": of}


TEXT = {"type": "string"}
FORM = _object(texts=_list(_object(
    place=TEXT, claims=_list(_object(claim=TEXT, proof=TEXT)), verdict={"type": "string", "enum": [RIGHT, CHANGED, DROP]},
    text=TEXT, news=_list({"type": "integer"}))))


def places(words: Words) -> dict[str, Said]:
    """Every text under a name of its own."""
    out = {"headline": Said(words.headline)}
    for part in ("points", "news"):
        out |= {f"{part}/{n}": s for n, s in enumerate(getattr(words, part), 1)}
    out["next"] = words.next
    for part in ("moves", "stands", "lines"):
        out |= {f"{part}/{i}": s for i, s in getattr(words, part).items()}
    return {place: s for place, s in out.items() if s.text}


def request(report: Report, words: Words, given: str, faults: list[str]) -> dict[str, Any]:
    items = {n.number: f"{n.number} | {day_text(n.day)} | {n.source} | {n.title} | {n.why}" for n in report.news}
    texts = [f"[{place}] {said.text}" + "".join(f"\n   news {items[n]}" for n in said.news if n in items)
             for place, said in places(words).items()]
    listed = lambda name, lines: f"<{name}>\n" + "\n".join(lines or ["none"]) + f"\n</{name}>"
    return {
        "model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES,
        "messages": [{"role": "user", "content": "\n\n".join([
            f"<material>\n{given}\n</material>", listed("texts", texts), listed("faults", faults),
            "Check every text."])}],
        "output_config": {"format": {"type": "json_schema", "schema": FORM}}}


def corrected(report: Report, words: Words, answer: str, given: str = "") -> Words:
    """The words with the corrections. Raises ValueError if the answer is none. `given`: what the proofs come from."""
    try:
        raw = json.loads(answer)
    except ValueError:                  # cut off at the end: the corrections before that still count
        raw = json_repair.loads(answer)
    if not isinstance(raw, dict) or not isinstance(raw.get("texts"), list):
        raise ValueError(f"no usable answer: {answer[:200]!r}")
    texts, signals, source = places(words), {s.id for s in report.signals}, plain(given)
    for entry in filter(lambda e: isinstance(e, dict), raw["texts"]):
        place, verdict = str(entry.get("place") or "").strip("[] "), entry.get("verdict")
        part, _, name = place.partition("/")
        if place not in texts and not (part in ("moves", "stands", "lines") and name in signals and verdict == CHANGED):
            continue
        old, text = texts.get(place, Said("")), str(entry.get("text") or "").strip()
        loose = [str(c.get("claim")) for c in entry.get("claims") or [] if isinstance(c, dict)
                 and not (plain(str(c.get("proof") or "")) or "—") in source]
        if verdict == CHANGED and text:
            news = [] if part in ("headline", "stands") else [int(n) for n in entry.get("news") or []]
            texts[place] = Said(text, list(dict.fromkeys(news)))
        elif verdict == DROP:
            texts[place] = Said("")
        if loose or texts.get(place) not in (None, old):
            logger.info(f"second reading, {place}: “{old.text}” → “{texts.get(place, old).text}” "
                        f"(without proof: {'; '.join(loose) or 'nothing'})")

    def part_of(part: str) -> dict[str, Said]:
        return {place.partition("/")[2]: s for place, s in texts.items() if place.startswith(f"{part}/")}
    return replace(
        words, headline=texts.get("headline", Said("")).text, next=texts.get("next", Said("")),
        points=[s for s in part_of("points").values() if s.text], news=[s for s in part_of("news").values() if s.text],
        moves=part_of("moves"), stands=part_of("stands"), lines={**words.lines, **part_of("lines")})
