"""The questions about the single signals, one per signal, once per report.

Asked are the signals that need reading. Those that follow from figures are
decided in signals.py by code alone: an answer could only contradict them.

The small model reads the evidence of a signal. If its answer would change the
status, the large model checks this one change and has to copy the words that
prove it. A change holds only if both go the same way and the copied words stand
in the item they are said to come from. Unless that is a document or a story of
the first group in publishers.py, a second publisher has to say the same, again
word for word. A step back also needs a cited reversal. So a quiet week, a source
that failed, a thought that no source states or the invention of one website can
never change a status, and a signal without any new evidence need not be asked
about at all.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, Optional

import json_repair

from src.analysis.computed_verdicts import LATCHED_UP_ONLY_IDS
from src.analysis.signal_reasoner import REASONER_SYSTEM_PROMPT
from src.config import HAIKU_MODEL, INDICATORS, LLM_TEMPERATURE, SONNET_MODEL, Indicator
from src.fast_tier import _T4_GATE_MEMORY_TERMS as MEMORY_WORK
from src.weekly import publishers
from src.weekly.catalog import BY_CODE, CATALOG
from src.weekly.catalog import PLATEAU          # asked for figures; its status follows from the guidance ledger
from src.weekly.cost import Meter, text_of
from src.weekly.figures import exact, figures, unknown
from src.weekly.layout import day_text
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, RANK
from src.weekly.period import Period
from src.weekly.stories import Story

logger = logging.getLogger(__name__)

ASKED = [i for i in INDICATORS if i.id in CATALOG and i.id not in BY_CODE]
ARTICLES, DOCUMENTS = 40, 20        # per question; the daily report shows 20 and 10
FACTS = 6000                        # characters per document
MAX_TOKENS = 2000
BRIEFLY = 1000                      # the same in the check of a change, for documents the change does not rest on
CHECK_TOKENS = 600
QUOTED = 3                          # words a proof must have at least
RESTS = 5                           # articles an assessment is traced back to

WEEKLY = """

THIS RUN COVERS A WHOLE PERIOD, {after} TO {end}, NOT ONE DAY
- Read "today" and "today's news" above as the whole period, and "yesterday" as the last report ({after}). \
Everything listed belongs to the period.
- Every item has a number and a date. Weigh the period as a whole. If items contradict each other, the \
later and better source counts, and you say so.
- "deciding" is the number of the item that decided a status different from PRIOR STATUS, otherwise 0. \
Without such an item the prior status stays, up or down.
- For every signal, a status lower than the prior one also needs "REVERSAL:" in \
evidence_for_change_vs_yesterday, followed in plain words by what has ended.
- A figure on file may have been revised since. Never write that it still stands because the period brings no newer one.
- Your sentences go to a reader who knows none of these rules. Write plain English: no signal ids, rule \
names, version numbers or persistence categories. Give dates, never "today" or "yesterday"."""

QUESTION = """SIGNAL: {name} (id {id}, tier {tier})
What to look for: {what}
Typical wording: {patterns}
Numbers: {numbers}
Rhythm: {cadence}
Both sides needed: {stitching}

PRIOR STATUS (last report): {prior}

INDICATOR EVIDENCE STORE, why the signal stands where it stands, and what would reverse it:
{store}

EVIDENCE OF THE PERIOD (number | date | source | what it says)
{items}"""

CHECK = """You are the last check before a private investor is told that a signal on the memory chip cycle has \
changed. A first reader has read the evidence and proposes the change. That reader often goes wrong: it takes an \
opinion for a fact, adds a figure that no source gives, or reads bad news as good news. Decide from <on_file> and \
<evidence> alone which status is right.

Statuses
- Fired: a fact meets "On when" in full.
- Partially fired: a fact meets it in part, for example one of two sides, or a figure just short of the limit.
- Not fired: nothing meets it, or what fired it has been reversed.

Rules
- Every item in <evidence> was collected from the source it names. One item is enough if it reports a fact: an \
event, a figure, the announcement of a company or the forecast of a research firm. A title counts like a text.
- If items contradict each other, the later one counts. On one and the same event, a company, a news agency or a \
research firm counts more than a website that retells it.
- The last status stays unless one item states the fact that changes it. What is only likely, implied or missing \
changes nothing.
- If the figure that counts is not given, for example by how much results beat the estimates, the status stays.
- A step down needs a fact that meets "Off when" or the reversal condition on file. A quiet week, a share price or \
a mixed picture is none, and news that fit the signal confirm it.
- Do not mix up what only sounds alike. The end of a shortage or an expected glut is not a return of demand. A \
forecast counts only where "On when" speaks of one. What analysts expect is not what a company announces. Other parts \
of Samsung are not its memory business.
- What is on file already is nothing new. A figure on file may have been revised since: never write that it still stands.

Answer
- status: the right one.
- item: the number of the item in <evidence> that proves a change, 0 if the last status stays.
- quote: the words of that item that prove it, copied letter by letter, 3 to 25 words. Empty if the last status stays.
- second: the number of an item from another publisher that reports the same fact, 0 if there is none. This is only \
for the file. That there is none is no reason for another status.
- second_quote: the words of that second item that report it, copied the same way. Empty if there is none.
- reason: at most 25 words for the investor, in plain English and with dates: what happened, or which fact is still \
missing. Write "On 23 December TrendForce reported that lower prices bring buyers back", not "The reversal condition \
is met". No item numbers, no thresholds, not a word about statuses, the first reader or how many sources there are."""

PROPOSAL = """<signal>
{name} (id {id}): {fires}
On when: {what}
Numbers: {numbers}
Both sides needed: {stitching}
Off when: {ends}
</signal>

<on_file>
Last status: {prior}
{store}
</on_file>

<evidence>
number | date | source | what it says
{items}
</evidence>

<first_reader>
Proposes "{proposed}" instead of "{prior}", resting on item {deciding}:
{reasons}
</first_reader>

Which status is right, and which item in <evidence> proves it?"""

TEXT, TEXTS = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
FIELDS = {
    "evidence_count": {"type": "integer"}, "evidence_sources": TEXTS, "consensus_direction": TEXT,
    "convergence": {"type": "string", "enum": ["high", "medium", "low", "conflicting"]},
    "fired_status": {"type": "string", "enum": [FIRED, PARTIAL, NOT_FIRED]},
    "fired_status_evidence": TEXTS, "evidence_for_change_vs_yesterday": TEXT, "deciding": {"type": "integer"},
    "key_quotes_consolidated": TEXTS, "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}
CHECKED = {"status": FIELDS["fired_status"], "item": {"type": "integer"}, "quote": TEXT,
           "second": {"type": "integer"}, "second_quote": TEXT, "reason": TEXT}


def _schema(fields: dict) -> dict:
    return {"format": {"type": "json_schema", "schema": {
        "type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}}


# Notes on who decided a rule and when, for example "(v3.44.0, Name Jul-31: …)". No matter for the
# question, and a name must not come back in an answer.
ASIDE = re.compile(r"\s*\((?:v\d[\w.]*, )?(?:per )?[A-Z][a-z]+ (?:[A-Z][a-z]{2}-\d+|\d{4}-\d{2}-\d{2})[^()]*\)")
# What the settings call "current" was so in spring 2026, for example "Currently Q2 2026 +58-63% QoQ projected."
OLD = re.compile(r"\s*\(current(?:ly)?\b[^()]*\)|\s*\bCurrently\b[^.]*\.(?=\s|$)")
# On file: "IDC PC shipments revised -2.4% to -11.3%". Read as a range, it came out wrong in the second preview.
REVISED = re.compile(r"\brevised (?=-?\d[\d.]*% to\b)")


@dataclass
class Verdict:
    """What the reading of one signal comes to."""
    status: str
    reasons: list[str] = field(default_factory=list)
    change: str = ""                    # what the period added or changed
    reversal: str = ""                  # step back only: what has ended
    decided_by: Optional[Story] = None
    summary: str = ""
    sources: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)      # every reading in full, for the guidance ledger
    asked: bool = True                  # False: nothing new, so the last assessment stands
    held: str = ""                      # why a change that was proposed did not hold
    doubt: Optional[Story] = None       # the story it came from, if no second publisher tells it
    rests: list[Story] = field(default_factory=list)    # the articles the reasons come from


# ---------------------------------------------------------------- questions

def evidence(indicator: Indicator, stories: list[Story]) -> list[Story]:
    """What this signal is judged on, in date order.

    An article counts if the sorting step linked it to the signal, or if it
    contains one of the signal's phrases, as in the daily report.
    """
    phrases = [p.lower() for p in indicator.trigger_patterns[:10]]

    def linked(s: Story) -> bool:
        return indicator.id in s.signals
    documents = [s for s in stories if s.facts and linked(s)]
    articles = [s for s in stories if not s.facts and (linked(s) or any(p in s.text for p in phrases))]
    articles.sort(key=lambda s: (linked(s), s.score, s.day), reverse=True)
    documents.sort(key=lambda s: s.day, reverse=True)
    return sorted(articles[:ARTICLES] + documents[:DOCUMENTS], key=lambda s: (s.day, s.title))


def _listed(items: list[Story], full: Iterable[int] = ()) -> str:
    """The evidence, numbered. `full`: numbers of the documents that are shown at length, all if there are none."""
    full = set(full)
    return "\n".join(
        f"[{n}] {s.day} | {s.source} | {s.title}" + (f" | {s.note}" if s.note else "")
        + (f" | {s.facts[:FACTS if not full or n in full else BRIEFLY]}" if s.facts else "")
        for n, s in enumerate(items, 1))


def _rule(indicator: Indicator, prior: Optional[str], store: Any, last: str) -> dict[str, Any]:
    """What both questions say about a signal.

    `last`: its text in the last report. The file of the daily report only grows when a status changes. In the tenth
    preview it still had IDC's forecast of April, and the check called it “unrevised” four weeks after IDC had lowered it.
    """
    file = REVISED.sub("revised from ", store.format_for_layer2_prompt()) if store else "(nothing on file)"
    return dict(
        name=indicator.name, id=indicator.id, what=OLD.sub("", indicator.what_to_look_for),
        numbers=json.dumps(indicator.trigger_numeric, ensure_ascii=False, default=str),
        stitching=indicator.stitching or "—", prior=prior or "unknown",
        store=file + (f"\nNewest, from the last report: {last}" if last else ""))


def question(indicator: Indicator, prior: Optional[str], store: Any, items: list[Story], last: str = "") -> str:
    text = QUESTION.format(
        **_rule(indicator, prior, store, last), tier=indicator.tier, cadence=indicator.cadence or "—",
        patterns=json.dumps(indicator.trigger_patterns[:15], ensure_ascii=False),
        items=_listed(items) or "None. Nothing in the period mentions this signal.")
    return ASIDE.sub("", text)


def proposal(indicator: Indicator, prior: str, store: Any, items: list[Story], reading: dict, last: str = "") -> str:
    """The question of the check: the change, what the first reader says for it, and the same evidence."""
    rule = CATALOG[indicator.id]
    return ASIDE.sub("", PROPOSAL.format(
        **_rule(indicator, prior, store, last), fires=rule.fires, ends=rule.ends, proposed=reading["fired_status"],
        deciding=reading.get("deciding") or "—", reasons=_texts_of(reading),
        items=_listed(items, [reading.get("deciding") or 0])))


def _request(name: str, text: str, period: Period, until: Optional[date] = None) -> dict:
    """`until`: the day of the newest story, if the report is late and has collected some after the period."""
    rules = REASONER_SYSTEM_PROMPT + WEEKLY.format(
        after=day_text(period.after, year=True), end=day_text(max(period.end, until or period.end), year=True))
    return {"custom_id": name, "params": {
        "model": HAIKU_MODEL, "max_tokens": MAX_TOKENS, "temperature": LLM_TEMPERATURE, "system": rules,
        "messages": [{"role": "user", "content": text}], "output_config": _schema(FIELDS)}}


def check_request(name: str, text: str) -> dict:
    return {"custom_id": name, "params": {
        "model": SONNET_MODEL, "max_tokens": CHECK_TOKENS, "temperature": 0, "system": CHECK,
        "messages": [{"role": "user", "content": text}], "output_config": _schema(CHECKED)}}


def _checked(answer: Any, prior: str) -> dict:
    """Without a usable answer nothing changes."""
    found = {"status": prior, "item": 0, "quote": "", "second": 0, "second_quote": "", "reason": ""}
    try:
        return {**found, **_read(answer, "status")}
    except ValueError as error:
        logger.warning(f"check of a change: {error}")
        return found


def _read(answer: Any, status: str = "fired_status") -> dict:
    """The fields of an answer. `status`: the name of the one that must not be missing."""
    text = text_of(answer)
    try:
        found = json.loads(text)
    except ValueError:                  # only possible when the answer was cut off
        found = json_repair.loads(text)
    if not isinstance(found, dict) or found.get(status) not in RANK:
        raise ValueError(f"no usable answer: {text[:200]!r}")
    return found


# ----------------------------------------------------------------- verdicts

def decide(signal_id: str, prior: str, reading: dict, check: dict, items: list[Story]) -> Verdict:
    """What becomes of a change the reading proposes. See the rules at the top of this file."""
    step, sure = (RANK[status] - RANK[prior] for status in (reading["fired_status"], check["status"]))
    item = _item(items, check["item"])
    reason, quote, doubt = check["reason"].strip(), check["quote"].strip(), None
    if step < 0 and signal_id in LATCHED_UP_ONLY_IDS:
        why = reason = "This signal stays on once it has fired."
    elif step * sure <= 0:
        why = "the check does not confirm it"
    elif item is None or not stated(item, quote):
        why, reason = f"the source does not say “{quote}”", "No source of the period states it clearly enough."
    elif not confirmed(item, _item(items, check["second"]), check["second_quote"]):
        why, doubt = f"only {item.source} says “{quote}”", item
        reason = "A change that only one website reports does not count until a second publisher confirms it."
    elif step < 0 and not REVERSAL.search(_texts_of(reading)):
        why, reason = "no reversal is cited", "Nothing that fired the signal has ended."
    elif step > 0 and signal_id == "t4_layoffs" and not any(
            w in f"{_texts_of(reading)} {reason} {quote} {item.text}".lower() for w in MEMORY_WORK):
        why = reason = "The reported cuts are not in memory operations."
    else:
        rank = RANK[prior] + min(step, sure, key=abs)       # of the two the smaller step counts
        logger.info(f"{signal_id}: {prior} → {reading['fired_status']} confirmed by “{quote}” ({item.source})")
        return Verdict(next(s for s, r in RANK.items() if r == rank), [f"The source says: “{quote}”"], reason,
                       reason if step < 0 else "", item, reason, [item.source])
    logger.warning(f"{signal_id}: {prior} → {reading['fired_status']} not accepted, {why}. {reason}")
    return Verdict(prior, held=reason or "The evidence of the period is not clear enough for a change.", doubt=doubt)


REVERSAL = re.compile(r"REVERSAL\s*:\s*(.+)", re.S)


def _item(items: list[Story], number: int) -> Optional[Story]:
    return items[number - 1] if 1 <= number <= len(items) else None


def confirmed(item: Story, second: Optional[Story], quote: str) -> bool:
    """A document or a publisher of the first group is enough. For all others a second publisher has to say the same."""
    if item.facts or publishers.sure(item.source):
        return True
    return second is not None and publishers.one(second.source) != publishers.one(item.source) and stated(second, quote)


def stated(item: Story, quote: str) -> bool:
    """Do the copied words stand in the item, whatever the punctuation? “…” may stand for words left out."""
    def words(text: str) -> str:
        return f" {' '.join(re.findall(r'[^\W_]+', text.lower()))} "

    given = words(f"{item.title} {item.note} {item.facts}".replace("\\n", " "))
    parts = [p for p in map(words, re.split(r"\.{3}|…", quote)) if p.strip()]
    return sum(len(p.split()) for p in parts) >= QUOTED and all(p in given for p in parts)


def _texts_of(reading: dict) -> str:
    return "\n".join(str(x) for x in (reading.get("consensus_direction"), *(reading.get("fired_status_evidence") or []),
                                      reading.get("evidence_for_change_vs_yesterday")) if x)


def _verdict(signal_id: str, reading: dict, asked: str, items: list[Story]) -> Verdict:
    """`asked` is the question: a reason with a figure that does not stand in it is left out, for the next reports
    would repeat it."""
    change = REVERSAL.sub(r"\1", str(reading.get("evidence_for_change_vs_yesterday") or "")).strip()
    known, reasons, rests = figures(asked), [], []
    for text in map(str, [reading.get("consensus_direction") or "", *(reading.get("fired_status_evidence") or [])]):
        lost = unknown(text, known)
        if lost:
            logger.warning(f"{signal_id}: left out, no source gives {', '.join(lost)}: “{text}”")
        rests += [s for s in sources_of(text, items) if s not in rests] if not lost else []
        reasons.append("" if lost else NUMBERED.sub("", text).strip(" :"))
    return Verdict(reading["fired_status"], [r for r in reasons[1:] if r],
                   "" if change.lower().rstrip(".") in ("none", "n/a", "") else change, summary=reasons[0],
                   sources=[str(s) for s in reading.get("evidence_sources") or []],
                   texts=[_texts_of(reading)], rests=rests[:RESTS])


# The reading names its items as “Evidence [14] (12-22): …” or “… (items 1, 2, 5)”. The reader has another list.
NUMBERED = re.compile(r"\s*\((?:items?|evidence)\s+\d[^()]*\)|\s*(?:\b(?:evidence|items?)\s*)?\[(?:items?\s*)?(\d[\d, ]*)\]"
                      r"(?:\s*\(\d\d-\d\d\))?", re.I)
ALIKE = 4                           # words a sentence and its source share at least


def sources_of(text: str, items: list[Story]) -> list[Story]:
    """The items a sentence comes from: those it numbers, else the one that shares its figures or most of its words."""
    def words(s: str) -> set[str]:
        return {w for w in re.findall(r"[^\W_]+", s.lower()) if len(w) > 2}

    mine, values = words(NUMBERED.sub("", text)), exact(NUMBERED.sub("", text))
    rated = [(len(values & exact(f"{s.text} {s.facts}")), len(mine & words(s.text)), s) for s in items]
    numbers = {int(n) for hit in NUMBERED.finditer(text) for n in re.findall(r"\d+", hit[1] or hit[0])}
    named = [r for n, r in enumerate(rated, 1) if n in numbers]
    if named and (not values or any(figure for figure, _, _ in named)):
        return [s for _, _, s in named]
    figure, shared, best = max(rated, key=lambda r: (r[0], r[1], r[2].day), default=(0, 0, None))
    return [best] if figure or shared >= ALIKE and shared * 2 >= len(mine) else []


def ask(stories: list[Story], prior: dict[str, str], store: dict[str, Any], period: Period, meter: Meter,
        calls: Iterable[Story] = (), last: Optional[dict[str, str]] = None) -> dict[str, Verdict]:
    """A verdict for every signal in ASKED.

    `last`: what the last report said where each signal stands.
    `calls`: the newest earnings calls of the four large cloud companies. The
    levelling-off question always sees them, so a call that came in during a
    week without a report is not lost.
    """
    last = last or {}
    items = {i.id: evidence(i, stories) for i in ASKED}
    items[PLATEAU] = sorted(items[PLATEAU] + [c for c in calls if c not in items[PLATEAU]],
                            key=lambda s: (s.day, s.title))
    until = max((s.day for s in stories), default=None)
    requests = {i.id: _request(i.id, question(i, prior.get(i.id), store.get(i.id), items[i.id], last.get(i.id, "")),
                               period, until)
                for i in ASKED if any(not s.standing for s in items[i.id]) or prior.get(i.id) not in RANK}

    answers = meter.ask("signals", list(requests.values()))
    first = {i: _read(answers[i]) for i in requests}
    new = [i for i in ASKED if i.id in first and i.id != PLATEAU and prior.get(i.id) in RANK
           and first[i.id]["fired_status"] != prior[i.id]]
    # The figures of spending plans go into the guidance ledger, so they are read twice.
    plans = [requests[i] for i in first if i == PLATEAU and "LEDGER_UPDATE" in _texts_of(first[i])]
    answers = meter.ask("signals", plans + [check_request(
        i.id, proposal(i, prior[i.id], store.get(i.id), items[i.id], first[i.id], last.get(i.id, ""))) for i in new])

    out = {i.id: Verdict(prior.get(i.id, NOT_FIRED), asked=False) for i in ASKED}
    out |= {i: _verdict(i, r, requests[i]["params"]["messages"][0]["content"], items[i]) for i, r in first.items()}
    out |= {i.id: decide(i.id, prior[i.id], first[i.id], _checked(answers[i.id], prior[i.id]), items[i.id]) for i in new}
    if plans:
        out[PLATEAU].texts.append(_texts_of(_read(answers[PLATEAU])))
    logger.info(f"signals: {len(requests)} asked, {len(ASKED) - len(requests)} without new evidence, {len(new)} changes "
                f"proposed, {sum(bool(v.held) for v in out.values())} of them not accepted")
    return out
