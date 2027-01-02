"""The second reading: every sentence against the news it names.

The writer has all the facts and still says more than they do now and then. In the fourth preview (28 December 2026) one
private author on Seeking Alpha became “two sell-side downgrades”, with a reason that no source gave. Code finds a wrong
figure, not a wrong claim. So the large model reads the texts again and corrects them. For each claim it has to copy the
words that prove it: asked only for a verdict, it let “fell 4% on the news” pass, where the source said “despite” (fifth
preview). In the sixth it named claims without proof and left some of them in, so `backed` takes them out. In the seventh
it put a new story in place of a repeated one, so a correction has to stay with the story of its text. The second reading
stands in place of a second version of the whole text, which was as likely to bring new mistakes.

It sees what the sources say themselves, not what the sorting step noted about them. In the second trial (1 January 2027)
a headline about a town that lives on the taxes of both companies had become “Samsung, SK Hynix lose government grants”
in such a note, and the second reading took the note for a proof.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import replace
from typing import Any

import json_repair

from src.config import SONNET_MODEL
from src.weekly.layout import day_text
from src.weekly.model import Report
from src.weekly.names import unknown
from src.weekly.words import TAIL, Said, Words, plain, sentences, stems

logger = logging.getLogger(__name__)

MAX_TOKENS = 10000
RIGHT, CHANGED, DROP = "right", "changed", "drop"
JOINT = re.compile(r"(; |, | — | – )")
YEAR = re.compile(r"\b20[1-4]\d\b")
ABOUT_SOURCE = re.compile(r"\b(?:sources?|articles?|items?) (?:do|does|did) not\b", re.I)

RULES = """You are the second reader of a weekly report on the memory chip cycle, before it goes to one private investor. \
A writer has written the <texts> from the <material>. The writer had short notes on the news, and some of them are wrong. \
You have the titles and the words of the sources themselves. The writer also says more than the sources do now and then: it \
adds a reason that no source gives, turns a private author into a broker, counts one event twice, puts the figure of one \
article beside the number of another, mixes up who did something, or tells a possibility as a fact.

Take every text apart into its claims: who, what, how much, when, why. For each one copy the words that prove it.

What proves a claim
- The news items the text names. They are listed below it.
- What the program has printed: PERIOD, SIGNALS THAT CHANGED, the figures "printed beside it", PRICES, DRAM, LAST RESULTS, \
ANALYST HOUSES and COMING EVENTS.
- A note "on file before" proves nothing about this week. Only a text under "stands" may rest on it.
- If another news item of the material says it, the claim stays and that item is named as well or instead.
- The proof says the same as the claim, of the same company. "Falls 4% despite the new product" is no proof for "fell 4% \
on the news", "This town will lose grants" none for a company, and a bank that cuts its estimates for a company none for \
"the company cuts".

What is wrong
- A claim that nothing proves, above all a cause, a motive or a judgement such as "confirms", "consistent with", "despite" \
or "as evidence of".
- A gap that the text has filled. A title is short, and what it leaves open stays open. "Micron Just Locked In $172 Billion" \
does not say whether that is orders of its customers or spending of its own, and "First Drop In Months" not in how many.
- "Multiple outlets" or "several reports" if they are one paper or two.
- An old story as news. The date of an item is the day it was published, and websites print old stories again under a new \
date. A result or an outlook of a company that does not fit LAST RESULTS is from an older quarter.
- A rating of SK Hynix, Samsung or Micron or an advice to sell that ANALYST HOUSES does not list with the same house and \
the same share. A target or another call of an analyst without the name of the house, or with a name its news item does \
not give. The website that reports a call is not the house, authors on Seeking Alpha, The Motley Fool and similar sites \
are private persons, and an article about a call is no second one. Take such a call out and keep the rest of the text.
- Two articles about one event told as two events, or facts of two items told as cause and effect.
- "could", "may", "reportedly" or a question in the source, but a plain fact in the text.
- A move of a share price after the day of the prices (see PERIOD) without its date.
- A second figure for what the program prints beside the text, such as another P/E.
- Results of a company from before the PERIOD, retold by an article of this week. They are known (see LAST RESULTS). \
A rating or a target that stayed the same is no news either.
- A word on what a source does not say.
- Under "stands": the limit from "on when" in place of the figure that was measured or forecast, a word on this week, or a \
story of this week although the fact the status rests on is "on file before". For a partially fired signal also no word on \
what fired it. A text that replaces the one of the last report without a newer figure for the same thing: drop it, the old \
one stays.
- Under "lines": what the line of another signal tells already, or a text without a news item. If "stands" tells the \
story of the line as well, leave both: the page prints it once.
- Under "points": what a text under "moves" or a reason under SIGNALS THAT CHANGED tells already. Both are printed right \
above the points.
- What <faults> lists. The program has found these. "has no text" means that a text is missing: write it.

How to correct
- Leave a text that is right exactly as it is. Style is no reason for a change.
- Take out what is not proven, or say what the source says. Add nothing that the reader does not need.
- The new text is no longer than the old one, in plain English, and begins the same way. Limits in words: headline 20, \
points 28, next 30, moves 35, stands 20, lines 16 (30 for t1_spot_decline, t1_decode_hbm_captive_ratio and \
t1_competitor_dynamics), news 20. No status words in headline, points, next and news. No today, yesterday, tomorrow, \
overnight or daily. No source, link or news number inside the text.
- If nothing worth saying is left, or another text tells it already, drop the text. Never put another story in its place.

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
    items = {n.number: f"{n.number} | {day_text(n.day)} | {n.source} | {n.title}" + (f" | {n.own}" if n.own else "")
             for n in report.news}
    texts = [f"[{place}] {said.text}" + "".join(f"\n   news {items[n]}" for n in said.news if n in items)
             for place, said in places(words).items()]
    listed = lambda name, lines: f"<{name}>\n" + "\n".join(lines or ["none"]) + f"\n</{name}>"
    return {
        "model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES,
        "messages": [{"role": "user", "content": "\n\n".join([
            f"<material>\n{given}\n</material>", listed("texts", texts), listed("faults", faults),
            "Check every text."])}],
        "output_config": {"format": {"type": "json_schema", "schema": FORM}}}


def backed(text: str, loose: list[str], old: str = "") -> str:
    """The text without the parts that still tell a claim nobody proves.

    `loose`: those claims. `old`: the text before the correction. The end of a sentence is cut off. A claim that is the
    sentence itself takes the sentence with it, unless the second reader has put it in other words.
    """
    claims = [c for c in map(stems, loose) if len(c) > 1]

    def tells(part: str) -> bool:
        own = stems(part)
        return bool(ABOUT_SOURCE.search(part)) or len(own) > 1 and any(len(own & c) >= 0.6 * len(own) for c in claims)

    def is_one(part: str) -> bool:
        own = stems(part)
        return part in old and any(len(own & c) >= 0.8 * max(len(own), len(c)) for c in claims)

    for claim in loose:
        if TAIL.match(claim) and len(claim.split()) > 2:        # left in word for word
            text = re.sub(rf"(?:[;,]| —| –)? {re.escape(claim.rstrip('.'))}", "", text)
    kept = []
    for sentence in sentences(text):
        parts = JOINT.split(sentence)       # words, sign, words, sign, words
        for n in range(len(parts) - 1, 1, -2):
            if tells(parts[n]) and (TAIL.match(parts[n]) or parts[n - 1] != ", "):
                del parts[n - 1:n + 1]
        if is_one(parts[0].rstrip(".")):
            if parts[1:2] != ["; "]:
                continue
            parts = [parts[2][:1].upper() + parts[2][1:], *parts[3:]]
        whole = "".join(parts)
        kept.append(whole if whole == sentence or whole[-1] in ".!?”" else whole + ".")
    return " ".join(kept)


def _mixed(claim: str, proof: str, given: str) -> bool:
    """Does the claim name a year or somebody that the sentence around its proof does not?

    “HBM3E is sold out through 2027, per the CEO” was put together from two sentences (seventh preview).
    """
    around = ""
    for line in given.splitlines():
        if proof in plain(line):            # a news item counts as a whole, of an assessment only the sentence
            item = re.match(r"\d+ \| ", line)
            around += " ".join(s for p in ([line] if item else line.split(" | ")) for s in ([p] if item else sentences(p))
                               if proof in plain(s)) + " "
    return bool(set(YEAR.findall(claim)) - set(YEAR.findall(around)) or unknown(f"– {claim}", around)) if around.strip() else False


def _same_story(old: str, new: str) -> bool:
    """A missing text may tell anything, a correction only what it corrects."""
    return not old or 3 * len(stems(new) & stems(old)) >= len(stems(new))


def corrected(report: Report, words: Words, answer: str, given: str = "", file: str = "") -> Words:
    """The words with the corrections. Raises ValueError if the answer is none.

    `given`: what the proofs come from. `file`: the same with the notes on file, for where a signal stands.
    """
    try:
        raw = json.loads(answer)
    except ValueError:                  # cut off at the end: the corrections before that still count
        raw = json_repair.loads(answer)
    if not isinstance(raw, dict) or not isinstance(raw.get("texts"), list):
        raise ValueError(f"no usable answer: {answer[:200]!r}")
    texts, signals, sources = places(words), {s.id for s in report.signals}, (plain(given), plain(file or given))
    for entry in filter(lambda e: isinstance(e, dict), raw["texts"]):
        place, verdict = str(entry.get("place") or "").strip("[] "), entry.get("verdict")
        part, _, name = place.partition("/")
        if place not in texts and not (part in ("moves", "stands", "lines") and name in signals and verdict == CHANGED):
            continue
        old, text = texts.get(place, Said("")), str(entry.get("text") or "").strip()
        loose = []
        for c in entry.get("claims") or []:
            claim, proof = (str(c.get(k) or "") for k in ("claim", "proof")) if isinstance(c, dict) else ("", "")
            if claim and ((plain(proof) or "—") not in sources[part == "stands"]
                          or part == "stands" and _mixed(claim, plain(proof), file or given)):
                loose.append(claim)
        if verdict == CHANGED and text and _same_story(old.text, text):
            news = [] if part in ("headline", "stands") else [int(n) for n in entry.get("news") or []]
            texts[place] = Said(text, list(dict.fromkeys(news)))
        elif verdict == DROP:
            texts[place] = Said("")
        if place in texts:
            texts[place] = replace(texts[place], text=backed(texts[place].text, loose, old.text))
        if loose or texts.get(place) not in (None, old):
            logger.info(f"second reading, {place}: “{old.text}” → “{texts.get(place, old).text}” "
                        f"(without proof: {'; '.join(loose) or 'nothing'})")

    def part_of(part: str) -> dict[str, Said]:
        return {place.partition("/")[2]: s for place, s in texts.items() if place.startswith(f"{part}/")}
    return replace(
        words, headline=texts.get("headline", Said("")).text, next=texts.get("next", Said("")),
        points=[s for s in part_of("points").values() if s.text], news=[s for s in part_of("news").values() if s.text],
        moves=part_of("moves"), stands=part_of("stands"), lines={**words.lines, **part_of("lines")})
