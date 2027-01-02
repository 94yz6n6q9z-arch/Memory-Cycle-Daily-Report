"""The one step that writes sentences.

By now every status, date, figure and link is final. The writer gets them as
plain material, answers with text only, and refers to news by number.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from typing import Any

import json_repair

from src.config import LLM_TEMPERATURE, SONNET_MODEL
from src.weekly import analysts, layout, names, readings
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, EARNINGS, LABEL, SPREAD, TOLD_BY_CODE, WATCH_ONLY
from src.weekly.figures import measured
from src.weekly.layout import day_text, money, signed
from src.weekly.model import News, Report, Signal
from src.weekly.stories import Story
from src.weekly.words import Said, Words, dated, stems

MAX_TOKENS = 5000

RULES = """You write the sentences of a weekly report on the memory chip cycle for one private \
investor. They read it on a phone on Saturday morning. In one minute they want to know what is new \
and whether it matters.

What is already fixed. The program has set every status, date, price, figure and link, and prints \
them next to your text. You cannot change them.

How to write
- Short. The limits below are upper limits, and most texts need fewer words. Leave out what the \
program prints beside your text and what the reader would not miss. Never give a second figure for what is \
printed there, such as another P/E.
- Plain English, common words, one thought per sentence. Avoid technical terms, or explain them in \
two or three words.
- Tell each story once, in the place where it matters most. Only the line of a signal may name it \
again in a few words, because it says what was new on that signal.
- Say what is new this week. Do not present old facts as news.
- Use only facts from the material. Every figure you write must appear there. Do not calculate new ones.
- Put the number of the news item in "news" when a sentence rests on it. Take every fact of this week from the \
items themselves: an assessment can be wrong. Never write a source, a link or a news number inside the text.
- The date of a news item is the day it was published, not the day of the event. Websites print old stories again \
under a new date. A result or an outlook of a company that does not fit LAST RESULTS is from an older quarter: leave \
it out. Results from before the PERIOD are known, even if an article of this week tells them again.
- Tell a rating of SK Hynix, Samsung or Micron and an advice to sell memory stocks only if ANALYST HOUSES lists it. If \
an article tells of a downgrade that is not listed there, leave it out: authors on Seeking Alpha, The Motley Fool and \
similar sites are private persons, and the website that reports a call is not the house. A price target, an estimate or \
another call may also rest on a news item whose title names the house. Always name the house, but never put a name to a \
call that gives none. Two articles about one event are one event.
- Use weekdays or dates like 22 Dec. Never write today, yesterday, tomorrow, overnight or daily.
- Do not write signal ids, matrix codes or other internal terms, such as reversal condition, firing evidence \
or Scenario B. Put the names of signals in quotes: “Guidance cuts”.
- Write “for the first time” only if a news item says so.
- Count months, rises or days in a row only if a news item or the program does.
- Leave status words (fired, firing, partially fired, not fired) to the program, except in "moves", "stands" \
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
- headline: at most 20 words, the week in one line: what weighs most, with its figure. A second event stands beside it after \
a semicolon. "As", "after" or "amid" between the two would tell a cause, and mostly no source gives one.
- points: 6 entries of at most 28 words, 3 in a calm week, the most important first; the first four that hold are \
printed. Each begins with its subject in one to three words and a colon, for example "Chip exports: ". What happened, and \
what it means for the cycle or for SK Hynix. Right above them stands every signal that changed, with the reason given \
under SIGNALS THAT CHANGED. No point tells one of those stories again: take the other big stories of the week, such as \
politics, orders, supply, demand, forecasts and what the analyst houses did.
- next: at most 30 words, printed behind the word "Next:". Which coming events matter most, and which \
signal each of them could move.
- moves, for the signals listed there: at most 35 words on what happened and how solid the evidence is. The \
program prints the name, the old and the new status before it.
- stands, for every signal marked "stand": at most 20 words, printed under "Where we stand" beside "on when". \
If "on file" gives the text of the last report, that one stays. Write a new one only if the week brings a newer figure for \
the same thing from the same source, and leave it empty otherwise. What to write if there is none yet: \
The fact or figure the status rests on, with its date if it is older than this week: a forecast that was cut, a stock \
that was measured, a plant that was stopped. It often stands "on file" and not in the news of this week. Give what was \
measured or forecast, not the limit from "on when". For a partially fired signal say what fired it and what is still \
missing. The next reports print it again until something changes, so never write "this week", and leave the story of \
the week to "lines".
- lines, for every signal marked "line": at most 16 words, printed under "New this week": the event that \
matters to the signal, not what its text in "stands" says already. For a signal marked "card" at most 30 words. \
Repeat no figure that is printed beside it. Leave the text empty if there was no such event; the program then says \
so. So never write that nothing happened or that something stays as it was.
- news: at most 5 entries of at most 20 words, begun like the points: other stories of the week that \
a holder should know, each with its number. Only stories that fit no signal and that no other part of your \
text rests on. A rating or a target that stayed the same is no news. Fewer are fine.

Before you answer, go through your text once more: no status word in headline, points, next and news; no \
“this week” in stands; no figure that is not in the material; no story told twice; no text over its limit."""


def _object(**fields: Any) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def _list(of: dict) -> dict:
    return {"type": "array", "items": of}


TEXT, NUMBERS = {"type": "string"}, _list({"type": "integer"})
SAID = _object(text=TEXT, news=NUMBERS)


def per_signal(report: Report) -> dict[str, list[str]]:
    """The ids of the signals each part needs a text for."""
    return {"moves": [m.id for m in report.last_moves if m.id not in TOLD_BY_CODE],
            "stands": [s.id for s in report.signals if "stand" in wanted(report, s)],
            "lines": [s.id for s in report.signals if {"line", "card"} & set(wanted(report, s))]}


def schema(report: Report) -> dict:
    """The form of the answer: lists, so that it is as small in a busy week as in a calm one.

    With a place of its own for every text, the service refused it as too large (third preview, 28 December 2026).
    What is needed stands in the question, and the check finds what is missing.
    """
    def entries(ids: list[str], **fields: dict) -> dict:
        return {"type": "array", "items": _object(signal={"type": "string", "enum": ids}, **fields)}

    needed = per_signal(report)
    parts = {"moves": dict(text=TEXT, news=NUMBERS),
             "stands": dict(text=TEXT),         # no news: later reports print it again, and their news have other numbers
             "lines": dict(text=TEXT, news=NUMBERS)}
    return _object(headline=TEXT, points=_list(SAID), next=SAID,
                   **{part: entries(needed[part], **fields) for part, fields in parts.items() if needed[part]},
                   news=_list(SAID))


@dataclass
class Note:
    """What the signal step wrote about one signal, the articles it took that from, and the note it replaces."""
    stand: str
    latest: str = ""
    rests: list[Story] = field(default_factory=list)
    file: str = ""


CALL = re.compile(r": (?:earnings call$|results, )")        # how stories.from_document names one


def wanted(report: Report, signal: Signal) -> list[str]:
    """The texts the writer adds to a signal.

    A figure says by itself where a signal stands. Without one, the sentence of the last report stays until the status
    changes or the week brings a newer figure. Of the P/E and of spot against contract the figures are the news.
    """
    if signal.id in DEEP:
        return ["card"]
    stand = signal.id not in BY_CODE and not signal.reading and (
        not signal.stand or any(newer(n.says, signal.stand) or CALL.search(n.title) for n in _about(report, signal)))
    return ["stand"] * stand + ["line"] * (report.news_on(signal) and signal.id not in (EARNINGS, SPREAD))


def newer(text: str, old: str) -> bool:
    """Does a text give a figure that the old one has not, from somebody the old one names?

    In the second trial IDC's forecast for PCs made way for “consumers rejecting high specs; Samsung's worst quarter since
    2000”, and the fact behind the status was gone.
    """
    return bool(measured(text) - measured(old) and names.of(text) & names.of(old))


def _same_matter(text: str, old: str) -> bool:
    """Do they share more than names and figures? In the thirteenth preview a deal of ASML took the place of its bookings."""
    shared = stems(text) & stems(old) - stems(" ".join(names.of(text) & names.of(old)))
    return any(not word.isdigit() for word in shared)


def settled(report: Report, words: Words) -> Words:
    """Without the texts that are not the writer's: why a signal changed that follows from figures, and a text on where a
    signal stands that is not newer than the last one. The writer and the second reader are told so; this is the rule."""
    def holds(signal: Signal, text: str) -> bool:
        if not signal.stand or newer(text, signal.stand) and _same_matter(text, signal.stand):
            return True
        return bool(names.of(text) & names.of(signal.stand)) and any(CALL.search(n.title) for n in _about(report, signal))
    keep = {s.id for s in report.signals if s.id in words.stands and holds(s, words.stands[s.id].text)}
    return replace(words, stands={i: said for i, said in words.stands.items() if i in keep},
                   moves={i: said for i, said in words.moves.items() if i not in TOLD_BY_CODE})


def _about(report: Report, signal: Signal) -> list[News]:
    return [n for n in report.news if signal.id in n.signals]


# ------------------------------------------------------------------ material

def material(report: Report, notes: dict[str, Note], last_brief: str = "", news: bool = True, own: bool = False) -> str:
    """Everything the writer may use, as plain text.

    `own`: what the sources say themselves, in place of what the sorting step noted about them. For the second reading.
    """
    r, p = report, report.period
    numbers = {(n.title, n.url): n.number for n in r.news}
    main = next(x for x in r.prices if x.name == "SK Hynix")
    until = max((n.day for n in r.news), default=p.end)
    out = [
        f"PERIOD: {day_text(p.after)} (last report) to {day_text(p.end, year=True)}. "
        f"Prices as of {day_text(p.kr_day)} in Korea, {day_text(p.us_day)} in the US."
        + (f" The news go on until {day_text(until)}. All of them belong to this report." if until > p.end else ""),
        *layout.closed_days(p),
        f"Cycle phase: {layout.phase_text(r.phase)}, last report {layout.phase_text(r.phase_before)}, "
        f"since {day_text(r.phase_since, year=True)}. {r.phase_called}".strip(),
        f"{'Circuit breaker, in parabola mode' if r.parabola else 'Tape alarm'}: {layout.alarm_text(r.alarm_level)}, "
        f"last report {layout.alarm_text(r.alarm_before)}, since {day_text(r.alarm_since, year=True)}.",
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
    if r.parabola:      # one circuit breaker: in this mode the Parabola Circuit Breaker decides, not the tape alarm
        out += [r.phase_next, readings.parabola_line(r.parabola)]
    else:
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
                "on file before | on when | off when | what you write)"]
    for s in r.signals:
        note, rule, asked = notes.get(s.id, Note("")), CATALOG[s.id], wanted(r, s)
        last = s.stand if "stand" in asked else ""          # the text the writer now puts a new one in place of
        printed = ". ".join(x for x in (s.reading or (not last and s.stand.rstrip(".")), s.fresh) if x)
        file = " ".join(x for x in (note.file, last and f"In the last report: {last}") if x)
        rests = [str(numbers[k]) for k in ((x.title, x.url) for x in note.rests) if k in numbers]
        source = f" (from news {', '.join(rests)})" if rests else ""
        out.append(f"- {s.id} | {s.name} | {f'Tier {s.tier}' if s.counted else 'watched, not counted'} | "
                   f"{s.status} | {day_text(s.since, year=True)} | {printed or '—'} | {note.stand or '—'}{source} | "
                   f"{note.latest or '—'} | {file or '—'} | {rule.fires} | {rule.ends} | "
                   f"{' + '.join(asked) or 'nothing'}")

    out += ["", "PRICES (last day, since the last report, 1 month, 3 months, 6 months, 1 year)"]
    out += [f"- {x.name}: {money(x.close, x.currency)} | " + " | ".join(
        signed(v) for v in (x.session, x.week, x.month, x.quarter, x.half, x.year)) for x in r.prices]
    out += ["Days of 4% or more:"] + [
        f"- {day_text(m['day'])}: {m['name']} {signed(m['pct'])}" for m in r.big_days]
    d = r.dram
    out += ["", f"DRAM: DDR5 16Gb spot {money(d.spot, '$')} on {day_text(d.spot_day)}, last report "
            f"{money(d.spot_before, '$')} ({signed((d.spot / d.spot_before - 1) * 100)}). Weekly average "
            f"{money(d.average, '$')}, {signed(d.fall)} from its 12-week high of {money(d.high, '$')} "
            f"(last report {signed(d.fall_before)}). {readings.contract_price(d.contract)}."]
    if r.results:
        out += ["", "LAST RESULTS (each in the currency of the company)", *(f"- {x}" for x in r.results)]

    if news:
        out += ["", f"NEWS (number | date | source | title | {'its own words' if own else 'what it says'} | signals)"]
        year = lambda n, text: text if own else dated(text, n.day.year)      # a proof is copied letter by letter
        out += [f"{n.number} | {day_text(n.day)} | {n.source} | {year(n, n.title)} | {year(n, n.own if own else n.why) or '—'} | "
                f"{', '.join(LABEL[i] for i in n.signals)}" for n in r.news]
    out += ["", "ANALYST HOUSES"]
    if r.crowds:
        out.append(f"All three stocks together: {analysts.reason(r.crowds[0])}.")
        out += [f"{c.stock}: {c.status}. {analysts.reason(c)}." for c in r.crowds[1:]]
    out += ["What they did (date | house | step):"]
    out += [f"- {day_text(day)} | {house} | {house} {did}" for house, day, did in r.steps] or ["None."]
    if r.steps_count:
        out.append(f"As a count: {r.steps_count}")
    out += ["", "COMING EVENTS (date: event | why | signals it can move)"]
    out += [f"- {'' if e.exact else 'about '}{day_text(e.day, year=True)}: {e.title} | {e.why} | "
            f"{', '.join(LABEL[i] for i in e.signals) or '—'}" for e in r.events]
    if last_brief:
        out += ["", "THE LAST REPORT SAID (known to the reader, not news)", last_brief]
    return "\n".join(out)


def request(report: Report, given: str, wrong: str = "") -> dict[str, Any]:
    """The question. `wrong`: why the first answer could not be used."""
    text = f"<material>\n{given}\n</material>\n\nWrite the report. One entry for each of these signals:"
    text += "".join(f"\n- {part}: {', '.join(ids) or 'none'}" for part, ids in per_signal(report).items())
    if report.last_moves:
        text += "\n\nPrinted right above the points already, so no point may be about one of these:" + "".join(
            f"\n- {LABEL[m.id]}: {m.reason}" for m in report.last_moves)
    if wrong:
        text += f"\n\nA first answer could not be used: {wrong}"
    return {
        "model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": LLM_TEMPERATURE,
        "system": RULES, "messages": [{"role": "user", "content": text}],
        "output_config": {"format": {"type": "json_schema", "schema": schema(report)}},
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
        return {item["signal"]: said(item) for item in raw.get(key) or [] if isinstance(item, dict) and item.get("signal")}

    return Words(headline=str(raw["headline"]).strip(), points=many("points"), next=said(raw.get("next") or ""),
                 moves=by_signal("moves"), stands=by_signal("stands"), lines=by_signal("lines"), news=many("news"))
