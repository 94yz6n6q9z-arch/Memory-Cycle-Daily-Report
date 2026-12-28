"""The second reading: every sentence against the news it names.

The writer has all the facts and still says more than they do now and then. In the fourth preview (28 December 2026) one
private author on Seeking Alpha became “two sell-side downgrades”, with a reason that no source gave. Code finds a wrong
figure, not a wrong claim. So the large model reads the texts again, claim by claim, and corrects them. It takes the place
of a second version of the whole text, which was as likely to bring new mistakes.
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
from src.weekly.words import Said, Words

logger = logging.getLogger(__name__)

MAX_TOKENS = 6000
RIGHT, CHANGED, DROP = "right", "changed", "drop"

RULES = """You are the second reader of a weekly report on the memory chip cycle, before it goes to one private investor. \
A writer has written the <texts> from the <material>. The material is right except for the assessments, which are the notes \
of a first reader. The writer sometimes says more than the sources do: it adds a reason that no source gives, turns a private \
author into a broker, counts one event twice, puts the figure of one article beside the number of another, or tells a \
possibility as a fact.

Go through every text claim by claim: who, what, how much, when, why.

What proves a claim
- The news items the text names. They are listed below it.
- What the program has printed: PERIOD, SIGNALS THAT CHANGED, the figures "printed beside it", PRICES, DRAM, ANALYST MOVES \
and COMING EVENTS.
- An assessment proves nothing about this week. Only a text under "stands" may rest on the assessment of its signal.
- If another news item of the material says it, the claim stays and that item is named as well or instead.

What is wrong
- A claim that nothing proves, above all a cause, a motive or a judgement such as "confirms", "despite" or "as evidence of".
- A downgrade, a new target or another call of an analyst without the name of the firm. Authors on Seeking Alpha, The Motley \
Fool and similar sites are private persons, and an article about such a call is no second one.
- Two articles about one event told as two events.
- "could", "may", "reportedly" or a question in the source, but a plain fact in the text.
- Under "stands": the limit from "on when" in place of the figure that was measured or forecast, or a word on this week.
- What <faults> lists. The program has found these. "has no text" means that a text is missing: write it.

How to correct
- Leave a text that is right exactly as it is. Style is no reason for a change.
- Take out what is not proven, or say what the source says. Add nothing that the reader does not need.
- The new text is no longer than the old one, in plain English, and begins the same way. No status words in headline, points, \
next and news. No today, yesterday, tomorrow, overnight or daily. No source, link or news number inside the text.
- If nothing worth saying is left, drop the text.

Answer with one entry per text, in the order given, and one for each missing text:
- place: as given, for example lines/t4_layoffs
- unproven: the words that nothing proves, copied from the text, else empty
- verdict: right, changed or drop
- text: the whole new text if changed, else empty
- news: the numbers of the items the new text rests on if changed, else empty"""

TEXT = {"type": "string"}
FIELDS = {"place": TEXT, "unproven": TEXT, "verdict": {"type": "string", "enum": [RIGHT, CHANGED, DROP]}, "text": TEXT,
          "news": {"type": "array", "items": {"type": "integer"}}}
FORM = {"type": "object", "additionalProperties": False, "required": ["texts"], "properties": {"texts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(FIELDS),
                               "properties": FIELDS}}}}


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


def corrected(report: Report, words: Words, answer: str) -> Words:
    """The words with the corrections. Raises ValueError if the answer is none."""
    try:
        raw = json.loads(answer)
    except ValueError:                  # cut off at the end: the corrections before that still count
        raw = json_repair.loads(answer)
    if not isinstance(raw, dict) or not isinstance(raw.get("texts"), list):
        raise ValueError(f"no usable answer: {answer[:200]!r}")
    texts, signals = places(words), {s.id for s in report.signals}
    for entry in raw["texts"]:
        place, verdict = str(entry.get("place") or "").strip("[] "), entry.get("verdict")
        part, _, name = place.partition("/")
        if place not in texts and not (part in ("moves", "stands", "lines") and name in signals and verdict == CHANGED):
            continue
        old, text = texts.get(place, Said("")), str(entry.get("text") or "").strip()
        if verdict == CHANGED and text:
            news = [] if part in ("headline", "stands") else [int(n) for n in entry.get("news") or []]
            texts[place] = Said(text, list(dict.fromkeys(news)))
        elif verdict == DROP:
            texts[place] = Said("")
        if texts.get(place) not in (None, old):
            logger.info(f"second reading, {place}: “{old.text}” → “{texts[place].text}” "
                        f"(unproven: “{entry.get('unproven') or '—'}”)")

    def part_of(part: str) -> dict[str, Said]:
        return {place.partition("/")[2]: s for place, s in texts.items() if place.startswith(f"{part}/")}
    return replace(
        words, headline=texts.get("headline", Said("")).text, next=texts.get("next", Said("")),
        points=[s for s in part_of("points").values() if s.text], news=[s for s in part_of("news").values() if s.text],
        moves=part_of("moves"), stands=part_of("stands"), lines={**words.lines, **part_of("lines")})
