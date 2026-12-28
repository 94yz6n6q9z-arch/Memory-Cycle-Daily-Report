"""The one step that writes sentences.

By now every status, date, figure and link is final. The writer gets them as
plain material, answers with text only, and refers to news by number.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Optional

import json_repair

from src.config import LLM_TEMPERATURE, SONNET_MODEL
from src.weekly import layout
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, LABEL, WATCH_ONLY
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import Report, Signal
from src.weekly.words import Said, Words

MAX_TOKENS = 5000

RULES = """You write the sentences of a weekly report on the memory chip cycle for one private \
investor. They read it on a phone on Saturday morning. In one minute they want to know what is new \
and whether it matters.

What is already fixed. The program has set every status, date, price, figure and link, and prints \
them next to your text. You cannot change them.

How to write
- Short. The limits below are upper limits, and most texts need fewer words. Leave out what the \
program prints beside your text and what the reader would not miss.
- Plain English, common words, one thought per sentence. Avoid technical terms, or explain them in \
two or three words.
- Tell each story once, in the place where it matters most. Only the line of a signal may name it \
again in a few words, because it says what was new on that signal.
- Say what is new this week. Do not present old facts as news.
- Use only facts from the material. Every figure you write must appear there. Do not calculate new ones.
- Put the number of the news item in "news" when a sentence rests on it. Never write a source, a \
link or a news number inside the text.
- Use dates or weekdays. Never write today, yesterday, tomorrow, overnight or daily.
- Do not write signal ids, matrix codes or other internal terms. Put the names of signals in quotes: \
“Guidance cuts”.
- Leave status words (fired, partially fired, not fired) to the program, except in "moves", "stands" \
and "lines", where they must match the material.
- If news items contradict each other, name both sides; the newer one counts. If a claim comes from \
one unconfirmed report, say "reportedly". A summary of older results is not news, and only what a \
company says about its own future is guidance.
- Say how facts hang together if the material holds both ends, for example: makers move lines to HBM, \
so there is less DDR5 and its spot price rises; cloud CapEx leads HBM sales by one or two quarters; new \
Chinese plants press on DDR5; costly memory makes device makers use less of it, later profit estimates \
fall. Never invent a cause, least of all for a price, and give no move of the whole market a reason of \
one company.
- Of a signal that is "watched, not counted" say that the indicator changed, not that a signal fired.
- A calm week is a fine result. Then say so and write less.

The parts
- headline: one sentence of at most 20 words, the week in one line.
- points: 2 to 4 entries of at most 28 words, the most important first. Each begins with its subject \
in one to three words and a colon, for example "DRAM spot: ". What happened, and what it means for \
the cycle or for SK Hynix.
- next: at most 30 words, printed behind the word "Next:". Which coming events matter most, and which \
signal each of them could move.
- moves: one entry of at most 35 words for every signal in the list "SIGNALS THAT CHANGED": what \
happened, and how solid the evidence is. The program prints the name, the old and the new status \
before it.
- stands: one entry for every signal marked "stand": at most 20 words, printed under "Where we stand" \
beside "on when". The newest fact or figure that shows how near the signal is to it, with its date if it is \
older than this week. For a partially fired signal also what is still missing. It is printed again in the \
next reports until something changes, so write nothing that is true only this week.
- lines: one entry for every signal marked "line": at most 16 words, printed under "New this week". What \
the week brought on it, without repeating the text beside it. Also one for every signal marked "card": \
at most 30 words with what the week added to the figures the program prints. Leave the text empty if no \
story of the week matters to the signal; the program then says so.
- news: at most 5 entries of at most 20 words, begun like the points: other stories of the week that \
a holder should know. Only stories that fit no signal and that no other part of your text rests on. Fewer \
are fine."""


def _object(**fields: Any) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _list(of: dict) -> dict:
    return {"type": "array", "items": of}


TEXT, NUMBERS = {"type": "string"}, _list({"type": "integer"})
SAID = _object(text=TEXT, news=NUMBERS)
OF_SIGNAL = _object(signal=TEXT, text=TEXT, news=NUMBERS)
STAND = _object(signal=TEXT, text=TEXT)         # no news: later reports print it again, and their news have other numbers
SCHEMA = _object(headline=TEXT, points=_list(SAID), next=SAID, moves=_list(OF_SIGNAL), stands=_list(STAND),
                 lines=_list(OF_SIGNAL), news=_list(SAID))


@dataclass
class Note:
    """What the signal step wrote about one signal."""
    stand: str
    latest: str = ""


def wanted(report: Report, signal: Signal) -> list[str]:
    """The texts the writer adds to a signal.

    A figure says by itself where a signal stands. Without one, the sentence of the last report stays as long as
    the week brings nothing on the signal.
    """
    if signal.id in DEEP:
        return ["card"]
    news = report.news_on(signal)
    stand = signal.id not in BY_CODE and not signal.reading and (news or not signal.stand)
    return ["stand"] * stand + ["line"] * news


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
    out += [x for x in (r.phase_next, r.alarm_until and f"Tape alarm: {r.alarm_until}") if x]

    out += ["", "SIGNALS THAT CHANGED"]
    for m in r.last_moves:
        out.append(f"- {m.id} | {LABEL[m.id]}{' (watched, not counted)' if m.id in WATCH_ONLY else ''} | "
                   f"{day_text(m.day)} | {m.before} → {m.after} | {m.reason}"
                   + (f" | stepped back because: {m.reversal}" if m.reversal else "")
                   + (f" | decided by news {m.news[0]}" if m.news else ""))
    for m in (m for m in r.moves if m.undone):
        out.append(f"- changed and changed back: {LABEL[m.id]} | {day_text(m.day)} | "
                   f"{m.before} → {m.after} | {m.reason}")
    if not r.moves:
        out.append("None.")

    out += ["", "ALL SIGNALS (id | name | tier | status | since | printed beside it | assessment | latest | "
                "on when | off when | what you write)"]
    for s in r.signals:
        note, rule = notes.get(s.id, Note("")), CATALOG[s.id]
        printed = ". ".join(x for x in (s.reading or s.stand.rstrip("."), s.fresh) if x)
        out.append(f"- {s.id} | {s.name} | {f'Tier {s.tier}' if s.counted else 'watched, not counted'} | "
                   f"{s.status} | {day_text(s.since, year=True)} | {printed or '—'} | {note.stand or '—'} | "
                   f"{note.latest or '—'} | {rule.fires} | {rule.ends} | {' + '.join(wanted(r, s)) or 'nothing'}")

    out += ["", "PRICES (last day, since the last report, 1 month, 3 months, 6 months, 1 year)"]
    out += [f"- {x.name}: {money(x.close, x.currency)} | " + " | ".join(
        signed(v) for v in (x.session, x.week, x.month, x.quarter, x.half, x.year)) for x in r.prices]
    out += ["Days of 4% or more:"] + [
        f"- {day_text(m['day'])}: {m['name']} {signed(m['pct'])}" for m in r.big_days]
    d = r.dram
    out += ["", f"DRAM: DDR5 16Gb spot {money(d.spot, '$')} on {day_text(d.spot_day)}, last report "
            f"{money(d.spot_before, '$')} ({signed((d.spot / d.spot_before - 1) * 100)}). Weekly average "
            f"{money(d.average, '$')}, {signed(d.fall)} from its 12-week high of {money(d.high, '$')} "
            f"(last report {signed(d.fall_before)}). Contract growth about {signed(d.growth)} per "
            f"quarter, from {d.contract_source}, {d.contract_age_days} days old."]

    out += ["", "NEWS (number | date | source | title | what it says | signals)"]
    out += [f"{n.number} | {day_text(n.day)} | {n.source} | {n.title} | {n.why} | "
            f"{', '.join(LABEL[i] for i in n.signals)}" for n in r.news]
    out += ["", "ANALYST MOVES (date | broker | stock | target before → after | what | points)"]
    out += [f"- {day_text(a.day)} | {a.broker} | {a.stock} | {money(a.before, a.currency)} → "
            f"{money(a.after, a.currency)}"
            + (f" ({signed((a.after / a.before - 1) * 100, 0)})" if a.before and a.after else "")
            + f" | {a.label} | {signed(a.points, 1, '')}" for a in r.analysts]
    if r.target_changes:
        out.append(f"Price targets changed: {r.target_changes}")
    out += ["Points in 30 days: " + ", ".join(
        f"{stock} cuts {number(abs(cuts), 1)}, raises {number(raises, 1)}" for stock, (cuts, raises) in r.scores.items())]
    out += ["", "COMING EVENTS (date: event | why | signals it can move)"]
    out += [f"- {'' if e.exact else 'about '}{day_text(e.day, year=True)}: {e.title} | {e.why} | "
            f"{', '.join(LABEL[i] for i in e.signals) or '—'}" for e in r.events]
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

def read(text: str) -> Words:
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

    def by_signal(key: str) -> dict[str, Said]:
        return {item["signal"]: said(item) for item in raw.get(key) or [] if item.get("signal")}

    return Words(headline=str(raw["headline"]).strip(), points=many("points"), next=said(raw.get("next") or ""),
                 moves=by_signal("moves"), stands=by_signal("stands"), lines=by_signal("lines"), news=many("news"))
