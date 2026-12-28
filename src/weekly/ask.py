"""The questions about the single signals, one per signal, once per report.

Asked are the signals that need reading. Those that follow from figures are
decided in signals.py by code alone: an answer could only contradict them.

A status changes only if a second, independent reading of the same evidence
moves it the same way, and if one of the two names the piece of evidence that
decided it. A step back also needs a cited reversal. So a quiet week or a source
that failed can never change a status, and a signal without any new evidence
need not be asked about at all.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

import json_repair

from src.analysis.computed_verdicts import LATCHED_UP_ONLY_IDS
from src.analysis.signal_reasoner import REASONER_SYSTEM_PROMPT
from src.config import HAIKU_MODEL, INDICATORS, LLM_TEMPERATURE, Indicator
from src.fast_tier import _T4_GATE_MEMORY_TERMS as MEMORY_WORK
from src.weekly.catalog import BY_CODE, CATALOG
from src.weekly.catalog import PLATEAU          # asked for figures; its status follows from the guidance ledger
from src.weekly.cost import Meter, text_of
from src.weekly.layout import day_text
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, RANK
from src.weekly.period import Period
from src.weekly.stories import Story

logger = logging.getLogger(__name__)

ASKED = [i for i in INDICATORS if i.id in CATALOG and i.id not in BY_CODE]
ARTICLES, DOCUMENTS = 40, 20        # per question; the daily report shows 20 and 10
FACTS = 6000                        # characters per document
MAX_TOKENS = 2000

WEEKLY = """

THIS RUN COVERS A WHOLE PERIOD, {after} TO {end}, NOT ONE DAY
- Read "today" and "today's news" above as the whole period, and "yesterday" as the last report ({after}).
- Every item has a number and a date. Weigh the period as a whole. If items contradict each other, the \
later and better source counts, and you say so.
- "deciding" is the number of the item that decided a status different from PRIOR STATUS, otherwise 0. \
Without such an item the prior status stays, up or down.
- For every signal, a status lower than the prior one also needs "REVERSAL:" in \
evidence_for_change_vs_yesterday, followed in plain words by what has ended.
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

TEXT, TEXTS = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
FIELDS = {
    "evidence_count": {"type": "integer"}, "evidence_sources": TEXTS, "consensus_direction": TEXT,
    "convergence": {"type": "string", "enum": ["high", "medium", "low", "conflicting"]},
    "fired_status": {"type": "string", "enum": [FIRED, PARTIAL, NOT_FIRED]},
    "fired_status_evidence": TEXTS, "evidence_for_change_vs_yesterday": TEXT, "deciding": {"type": "integer"},
    "key_quotes_consolidated": TEXTS, "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}

# Notes on who decided a rule and when, for example "(v3.44.0, Name Jul-31: …)". No matter for the
# question, and a name must not come back in an answer.
ASIDE = re.compile(r"\s*\((?:v\d[\w.]*, )?(?:per )?[A-Z][a-z]+ (?:[A-Z][a-z]{2}-\d+|\d{4}-\d{2}-\d{2})[^()]*\)")
# What the settings call "current" was so in spring 2026, for example "Currently Q2 2026 +58-63% QoQ projected."
OLD = re.compile(r"\s*\(current(?:ly)?\b[^()]*\)|\s*\bCurrently\b[^.]*\.(?=\s|$)")


@dataclass
class Verdict:
    """What the readings of one signal come to."""
    status: str
    reasons: list[str] = field(default_factory=list)
    change: str = ""                    # what the period added or changed
    reversal: str = ""                  # step back only: what has ended
    decided_by: Optional[Story] = None
    summary: str = ""
    sources: list[str] = field(default_factory=list)
    texts: list[str] = field(default_factory=list)      # every reading in full, for the guidance ledger
    asked: bool = True                  # False: nothing new, so the last assessment stands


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


def question(indicator: Indicator, prior: Optional[str], store: Any, items: list[Story]) -> str:
    lines = [f"[{n}] {s.day} | {s.source} | {s.title}" + (f" | {s.note}" if s.note else "")
             + (f" | {s.facts[:FACTS]}" if s.facts else "") for n, s in enumerate(items, 1)]
    text = QUESTION.format(
        name=indicator.name, id=indicator.id, tier=indicator.tier, what=OLD.sub("", indicator.what_to_look_for),
        patterns=json.dumps(indicator.trigger_patterns[:15], ensure_ascii=False),
        numbers=json.dumps(indicator.trigger_numeric, ensure_ascii=False, default=str),
        cadence=indicator.cadence or "—", stitching=indicator.stitching or "—", prior=prior or "unknown",
        store=store.format_for_layer2_prompt() if store else "(nothing on file)",
        items="\n".join(lines) or "None. Nothing in the period mentions this signal.")
    return ASIDE.sub("", text)


def _request(name: str, text: str, period: Period) -> dict:
    rules = REASONER_SYSTEM_PROMPT + WEEKLY.format(after=day_text(period.after, year=True),
                                                   end=day_text(period.end, year=True))
    return {"custom_id": name, "params": {
        "model": HAIKU_MODEL, "max_tokens": MAX_TOKENS, "temperature": LLM_TEMPERATURE, "system": rules,
        "messages": [{"role": "user", "content": text}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}}}}


def _read(answer: Any) -> dict:
    text = text_of(answer)
    try:
        found = json.loads(text)
    except ValueError:                  # only possible when the answer was cut off
        found = json_repair.loads(text)
    if not isinstance(found, dict) or found.get("fired_status") not in RANK:
        raise ValueError(f"no usable answer: {text[:200]!r}")
    return found


# ----------------------------------------------------------------- verdicts

def decide(signal_id: str, prior: Optional[str], readings: list[dict], items: list[Story]) -> Verdict:
    """One verdict from one or two readings. See the rules at the top of this file."""
    if prior not in RANK or readings[0]["fired_status"] == prior or signal_id == PLATEAU:
        return _verdict(readings[0], readings)

    steps = [RANK[r["fired_status"]] - RANK[prior] for r in readings]
    named = [items[r["deciding"] - 1] for r in readings
             if isinstance(r.get("deciding"), int) and 1 <= r["deciding"] <= len(items)]
    ended = [m[1].strip() for m in (REVERSAL.search(str(r.get("evidence_for_change_vs_yesterday")))
                                    for r in readings) if m]
    written = " ".join(_texts_of(r) for r in readings)
    if steps[0] < 0 and signal_id in LATCHED_UP_ONLY_IDS:
        held = "This signal stays on once it has fired"
    elif steps[0] > 0 and signal_id == "t4_layoffs" and not any(
            w in f"{written} {' '.join(s.text for s in named)}".lower() for w in MEMORY_WORK):
        held = "The reported cuts are not in memory operations"
    elif len(steps) < 2 or steps[0] * steps[1] <= 0 or not named or (steps[0] < 0 and not ended):
        held = "The evidence of the period is not clear enough for a change"
    else:
        step = min(steps, key=abs)      # of two readings the smaller step counts
        out = _verdict(readings[steps.index(step)], readings)
        out.decided_by, out.reversal = named[0], ended[0] if step < 0 else ""
        return out
    logger.warning(f"{signal_id}: {prior} → {[r['fired_status'] for r in readings]} not accepted. {held}.")
    return Verdict(prior, [held], texts=[_texts_of(r) for r in readings])


REVERSAL = re.compile(r"REVERSAL\s*:\s*(.+)", re.S)


def _texts_of(reading: dict) -> str:
    return "\n".join(str(x) for x in (reading.get("consensus_direction"), *(reading.get("fired_status_evidence") or []),
                                      reading.get("evidence_for_change_vs_yesterday")) if x)


def _verdict(reading: dict, readings: list[dict]) -> Verdict:
    change = REVERSAL.sub(r"\1", str(reading.get("evidence_for_change_vs_yesterday") or "")).strip()
    return Verdict(reading["fired_status"], [str(r) for r in reading.get("fired_status_evidence") or []],
                   "" if change.lower().rstrip(".") in ("none", "n/a", "") else change,
                   summary=str(reading.get("consensus_direction") or ""),
                   sources=[str(s) for s in reading.get("evidence_sources") or []],
                   texts=[_texts_of(r) for r in readings])


def ask(stories: list[Story], prior: dict[str, str], store: dict[str, Any], period: Period, meter: Meter,
        calls: Iterable[Story] = ()) -> dict[str, Verdict]:
    """A verdict for every signal in ASKED.

    `calls`: the newest earnings calls of the four large cloud companies. The
    levelling-off question always sees them, so a call that came in during a
    week without a report is not lost.
    """
    items = {i.id: evidence(i, stories) for i in ASKED}
    items[PLATEAU] = sorted(items[PLATEAU] + [c for c in calls if c not in items[PLATEAU]],
                            key=lambda s: (s.day, s.title))
    requests = {i.id: _request(i.id, question(i, prior.get(i.id), store.get(i.id), items[i.id]), period)
                for i in ASKED if items[i.id] or prior.get(i.id) not in RANK}

    answers = meter.ask("signals", list(requests.values()))
    readings = {i: [_read(answers[i])] for i in requests}
    unsure = [i for i in requests if _moves(i, prior.get(i), readings[i][0])]
    answers = meter.ask("signals", [requests[i] for i in unsure])
    for i in unsure:
        readings[i].append(_read(answers[i]))
    logger.info(f"signals: {len(requests)} asked, {len(ASKED) - len(requests)} without new evidence, "
                f"{len(unsure)} read twice")
    return {i.id: decide(i.id, prior.get(i.id), readings[i.id], items[i.id]) if i.id in readings
            else Verdict(prior[i.id], asked=False) for i in ASKED}


def _moves(signal_id: str, prior: Optional[str], reading: dict) -> bool:
    """Would this reading change something? Then the evidence is read a second time."""
    if signal_id == PLATEAU:
        return "LEDGER_UPDATE" in _texts_of(reading)
    return prior in RANK and reading["fired_status"] != prior
