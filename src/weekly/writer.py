"""The one step that writes sentences.

By now every status, date, figure and link is final. The writer gets them as
plain material, answers with text only, and refers to news by number. Its
chances for the three scenarios are a proposal: code settles them within the
limits that the changed signals allow.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Optional

import json_repair

from src.config import LLM_TEMPERATURE, SONNET_MODEL
from src.weekly import layout
from src.weekly.catalog import CATALOG, TIER_NAMES, WATCH_ONLY
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import CASES, Report, allowed_chances, settle_chances, window_start
from src.weekly.words import Card, Said, Theme, Words

MAX_TOKENS = 11000
MAX_NEWS = 80
QUARTER_DAYS = 92

RULES = """You write the sentences of a weekly report on the memory chip cycle for one private \
investor. They read it on a phone on Saturday morning and want to know in two minutes what \
changed this week and whether it matters.

What is already fixed. The program has set every status, date, price, figure and link, and \
prints them next to your text. You cannot change them. Your text explains them.

How to write
- Plain English, short sentences, common words. Explain a technical term once, in a few words.
- Say what is new this week and what was already known. Do not present old facts as news.
- Use only facts from the material. Every figure you write must appear there. Do not calculate new ones.
- Put the number of the news item in "news" when a sentence rests on it. Never write a source, a \
link or a news number inside the text.
- Use dates or weekdays. Never write today, yesterday, tomorrow, overnight or daily.
- Do not write signal ids, matrix codes or other internal terms. Use the names of the signals.
- Leave status words (fired, partially fired, not fired) to the program, except in "moves" and \
"cards", where they must match the material.
- If news items contradict each other, name both sides; the newer one counts. If a claim comes from \
one unconfirmed report, say "reportedly". A summary of older results is not news, and only what a \
company says about its own future is guidance.
- Say how facts hang together if the material holds both ends, for example: makers move lines to HBM, \
so there is less DDR5 and its spot price rises; cloud CapEx leads HBM sales by one or two quarters; new \
Chinese plants press on DDR5; costly memory makes device makers use less of it, later profit estimates \
fall. Never invent a cause, least of all for a price, and give no move of the whole market a reason of \
one company.
- Of a signal that is "watched, not counted" say that the indicator changed, not that a signal fired.
- A calm week is a fine result. Then say so, and keep everything short.

The parts
- headline: one sentence, at most 25 words. The most important thing about the week.
- changed: 1 to 3 sentences, what changed. matters: 1 to 2, what it means for the cycle and for \
SK Hynix. same: 1 to 2, what did not change. Each at most 40 words. The page prints the headline and \
these as one paragraph of 5 to 8 sentences and at most 250 words, so they must read well one after \
the other.
- moves: one entry for every signal in the list "Signals that changed": what happened, why the \
status changed, and how solid the evidence is. At most 70 words.
- cards: one entry for each of the 26 signals. For a signal marked "card": stand says where it \
stands and what is missing to the next step, at most 45 words; week says what this week added, at \
most 40 words. For a signal marked "short": stand is one sentence of at most 25 words with the \
facts behind its status; week is at most 25 words. Leave the text of week empty if the week \
brought nothing about that signal.
- chances: your chances for the base, bull and bear case, inside the allowed range. They add up \
to 100. chance_reason: at most 50 words, why they moved or stayed.
- windows: first and last quarter in which the turning point is expected, for example "Q3 2027". \
Keep them unless a signal changed or the window has passed. At most two quarters of change.
- themes: 3 to 5 themes with 2 to 4 sentences each, at most 40 words per sentence. Only what \
matters for memory supply, demand, prices, spending or competition. Every sentence cites news.
- analysts: 1 or 2 sentences about the analyst moves of the week.
- next: 2 or 3 sentences, which coming event could move which signal, and how."""


def _object(**fields: Any) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _list(of: dict) -> dict:
    return {"type": "array", "items": of}


TEXT = {"type": "string"}
SAID = _object(text=TEXT, news=_list({"type": "integer"}))
SCHEMA = _object(
    headline=TEXT, changed=_list(SAID), matters=_list(SAID), same=_list(SAID),
    moves=_list(_object(signal=TEXT, text=TEXT, news=_list({"type": "integer"}))),
    cards=_list(_object(signal=TEXT, stand=SAID, week=SAID)),
    chances=_object(**{c: {"type": "integer"} for c in CASES}), chance_reason=TEXT,
    windows=_object(**{c: _object(first=TEXT, last=TEXT) for c in CASES}),
    themes=_list(_object(title=TEXT, items=_list(SAID))),
    analysts=TEXT, next=_list(SAID))


@dataclass
class Note:
    """What the signal step wrote about one signal."""
    stand: str
    latest: str = ""


@dataclass
class Answer:
    words: Words
    chances: dict[str, int] = field(default_factory=dict)
    windows: dict[str, tuple[str, str]] = field(default_factory=dict)


# ------------------------------------------------------------------ material

def material(report: Report, notes: dict[str, Note], last_brief: str = "") -> str:
    """Everything the writer may use, as plain text."""
    r, p = report, report.period
    main = next(x for x in r.prices if x.name == "SK Hynix")
    out = [
        f"PERIOD: {day_text(p.after)} (last report) to {day_text(p.end, year=True)}. "
        f"Prices as of {day_text(p.kr_day)} in Korea, {day_text(p.us_day)} in the US.",
        *layout.closed_days(p),
        f"Cycle phase: {layout.phase_text(r.phase)}, last report {layout.phase_text(r.phase_before)}, "
        f"since {day_text(r.phase_since, year=True)}.",
        f"Tape alarm: {layout.alarm_text(r.alarm_level)}, last report "
        f"{layout.alarm_text(r.alarm_before)}, since {day_text(r.alarm_since, year=True)}.",
        f"SK Hynix: {money(main.close)}, {signed(main.week)} since the last report, "
        f"{signed((main.close / r.high - 1) * 100)} from the high of {money(r.high)} on "
        f"{day_text(r.high_day, year=True)}."]
    if r.swing:
        (first, start), (last, stop) = r.swing
        out.append(f"Within the period SK Hynix went from {money(start)} on {day_text(first)} to "
                   f"{money(stop)} on {day_text(last)}, {signed((stop / start - 1) * 100)}.")
    out += [f"{name}: {why}" for name, why, new in (
        ("Why the phase changed", r.phase_reason, r.phase != r.phase_before),
        ("Why the alarm changed", r.alarm_reason, r.alarm_level != r.alarm_before)) if new and why]
    out += ["", "SIGNALS THAT CHANGED"]
    for m in r.last_moves:
        out.append(f"- {m.id} | {CATALOG[m.id].name}{' (watched, not counted)' if m.id in WATCH_ONLY else ''} | "
                   f"{day_text(m.day)} | {m.before} → {m.after} | {m.reason}" + (f" | stepped back because: {m.reversal}" if m.reversal else "")
                   + (f" | decided by news {m.news[0]}" if m.news else ""))
    for m in (m for m in r.moves if m.undone):
        out.append(f"- changed and changed back: {CATALOG[m.id].name} | {day_text(m.day)} | "
                   f"{m.before} → {m.after} | {m.reason}")
    if not r.moves:
        out.append("None.")

    out += ["", "ALL SIGNALS (id | name | tier | status | since | figure | assessment | latest)"]
    carded = {s.id for s in r.carded}
    for s in r.signals:
        note = notes.get(s.id, Note(""))
        tier = f"Tier {s.tier}, {TIER_NAMES[s.tier]}" if s.counted else "watched, not counted"
        out.append(f"- {s.id} | {s.name} | {tier} | {s.status} | {day_text(s.since, year=True)} | "
                   f"{s.reading or '—'} | {note.stand} | {note.latest}"
                   + (" | card" if s.id in carded else " | short"))

    out += ["", "RULES OF THE SIGNALS MARKED “card”"]
    out += [f"- {s.name}: {CATALOG[s.id].rule}" for s in r.carded]
    near = [f"- {s.name}: {s.near}" for s in r.signals if s.near]
    if near:
        out += ["", "CLOSEST TO A CHANGE", *near]

    out += ["", "PRICES (since last report, 1 month, 3 months, 6 months, 1 year)"]
    out += [f"- {x.name}: {money(x.close, x.currency)} | " + " | ".join(
        signed(v) for v in (x.week, x.month, x.quarter, x.half, x.year)) for x in r.prices]
    out += ["Days of 4% or more:"] + [
        f"- {day_text(m['day'])}: {m['name']} {signed(m['pct'])}" for m in r.big_days]
    d = r.dram
    out += ["", f"DRAM: DDR5 16Gb spot {money(d.spot, '$')} on {day_text(d.spot_day)}, last report "
            f"{money(d.spot_before, '$')} ({signed((d.spot / d.spot_before - 1) * 100)}). Weekly average "
            f"{money(d.average, '$')}, {signed(d.fall)} from its 12-week high of {money(d.high, '$')} "
            f"(last report {signed(d.fall_before)}). Contract growth about {signed(d.growth)} per "
            f"quarter, from {d.contract_source}, {d.contract_age_days} days old."]

    limits = allowed_chances({s.case: s.chance_before for s in r.scenarios}, r.moves,
                             r.alarm_level - r.alarm_before)
    out += ["", "SCENARIOS for SK Hynix (chance in the last report | allowed now | window | expected low)"]
    for s in r.scenarios:
        allowed = ("the rest up to 100" if s.case == "base" else
                   "{}% to {}%".format(*limits[s.case]))
        where = "already passed" if s.from_here >= 0 else f"{signed(s.from_here)} from here"
        out.append(f"- {s.case}: {s.chance_before}% | {allowed} | {' to '.join(s.window_before or s.window)}"
                   f" | {money(round(s.level, -3))}, {signed(s.from_high)} from the high, {where}")

    out += ["", "NEWS (number | date | source | title | what it says | signals)"]
    out += [f"{n.number} | {day_text(n.day)} | {n.source} | {n.title} | {n.why} | "
            f"{', '.join(CATALOG[i].name for i in n.signals)}" for n in r.news]
    out += ["", "ANALYST MOVES (date | broker | stock | target before → after | what | points)"]
    out += [f"- {day_text(a.day)} | {a.broker} | {a.stock} | {money(a.before, a.currency)} → "
            f"{money(a.after, a.currency)}"
            + (f" ({signed((a.after / a.before - 1) * 100, 0)})" if a.before and a.after else "")
            + f" | {a.label} | {signed(a.points, 1, '')}" for a in r.analysts]
    if r.target_changes:
        out.append(f"Price targets changed: {r.target_changes}")
    out += ["Points in 30 days, on above 15 points of cuts: " + ", ".join(
        f"{stock} cuts {number(abs(cuts), 1)}"
        + (f" (last report {number(abs(r.scores_before[stock][0]), 1)})" if stock in r.scores_before else "")
        + f", raises {number(raises, 1)}" for stock, (cuts, raises) in r.scores.items())]
    out += ["", "COMING EVENTS (date: event | why | signals it can move)"]
    out += [f"- {'' if e.exact else 'about '}{day_text(e.day, year=True)}: {e.title} | {e.why} | "
            f"{', '.join(CATALOG[i].name for i in e.signals) or '—'}" for e in r.events]
    out += ["", "NEXT STEPS OF THE RULES"] + [f"- {x}" for x in r.distances]
    if last_brief:
        out += ["", "THE LAST REPORT SAID (known to the reader, not news)", last_brief]
    return "\n".join(out)


def request(given: str, wrong: Optional[list[str]] = None) -> dict[str, Any]:
    """The question. On a second try it lists what was wrong with the first."""
    text = f"<material>\n{given}\n</material>\n\nWrite the report."
    if wrong:
        text += ("\n\nA first version failed these checks. Avoid them:\n"
                 + "\n".join(f"- {w}" for w in wrong))
    return {
        "model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": LLM_TEMPERATURE,
        "system": RULES, "messages": [{"role": "user", "content": text}],
        "output_config": {"format": {"type": "json_schema", "schema": SCHEMA}},
    }


# -------------------------------------------------------------------- answer

def read(text: str) -> Answer:
    """The writer's JSON as words. Raises ValueError if it is no answer at all."""
    try:
        raw = json.loads(text)
    except ValueError:
        raw = json_repair.loads(text)
    if not isinstance(raw, dict) or not raw.get("headline"):
        raise ValueError("the writer's answer has no headline")

    def said(item: Any) -> Said:
        if isinstance(item, str):
            return Said(item.strip())
        numbers = [int(n) for n in item.get("news") or []]
        return Said(str(item.get("text") or "").strip(), list(dict.fromkeys(numbers)))

    def many(key: str) -> list[Said]:
        return [s for s in map(said, raw.get(key) or []) if s.text]

    themes = [Theme(str(t["title"]).strip(), [said(s) for s in t.get("items") or []])
              for t in raw.get("themes") or []]
    words = Words(
        headline=str(raw["headline"]).strip(),
        changed=many("changed"), matters=many("matters"), same=many("same"),
        moves={m["signal"]: said(m) for m in raw.get("moves") or []},
        cards={c["signal"]: Card(said(c.get("stand") or ""), said(c.get("week") or ""))
               for c in raw.get("cards") or []},
        chance_reason=str(raw.get("chance_reason") or "").strip(),
        themes=themes, analysts=str(raw.get("analysts") or "").strip(), next=many("next"))
    windows = {case: (str(w.get("first", "")).strip(), str(w.get("last", "")).strip())
               for case, w in (raw.get("windows") or {}).items() if case in CASES}
    return Answer(words, dict(raw.get("chances") or {}), windows)


def settle(report: Report, answer: Answer) -> list[str]:
    """Puts chances and windows into the report, corrected to what is allowed."""
    before = {s.case: s.chance_before for s in report.scenarios}
    chances, notes = settle_chances(answer.chances, before, report.moves,
                                    report.alarm_level - report.alarm_before)
    changed = bool(report.last_moves) or report.alarm_level != report.alarm_before \
        or report.phase != report.phase_before
    for n, s in enumerate(report.scenarios):
        old = s.window_before or s.window
        new = answer.windows.get(s.case, old)
        if new != old and not _window_allowed(old, new, changed, report.period.end):
            notes.append(f"{s.case} case: window {' to '.join(new)} not allowed, kept {' to '.join(old)}")
            new = old
        report.scenarios[n] = replace(s, chance=chances[s.case], window=new)
    return notes


def _window_allowed(old: tuple[str, str], new: tuple[str, str], changed: bool, today: date) -> bool:
    dates = [window_start(t) for t in (*old, *new)]
    if None in dates or dates[2] > dates[3] or not all(re.fullmatch(r"(Q[1-4]|[A-Z][a-z]+) 20\d\d", t)
                                                       for t in new):
        return False
    passed = (today - dates[1]).days > QUARTER_DAYS
    near = all(abs((b - a).days) <= 2 * QUARTER_DAYS + 2 for a, b in zip(dates[:2], dates[2:]))
    return passed or (changed and near)
