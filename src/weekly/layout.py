"""The weekly page: the daily email its owner knows, cut down to what a week needs.

Same order of sections, same boxes, tables, colours and pictures (see look.py and
charts.py). A story stands in one place only. Every signal says what we look for,
where it stands and what the week brought, even if that is nothing: the names
alone do not explain themselves.

All figures, dates, statuses and links come from the report. The words only add
sentences.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from html import escape
from typing import Optional

from src.analysis import parabola_circuit_breaker as parabola
from src.analysis.tape_circuit_breaker import ACTION_LABELS
from src.config import CYCLE_PHASE_DURATIONS_MONTHS
from src.email_module.template import _CATEGORY_TINTS, TIER_COLORS
from src.weekly import look
from src.weekly.catalog import (
    BOOM, CAPTIVE, CATALOG, CUT, DEEP, DRAM, ESTIMATES, INSIDERS, LABEL, LEADERS, MANY, PLATEAU, RIVALS, TIER, TIERS,
    WATCH_ONLY,
)
from src.weekly.look import badge, banner, table, trigger
from src.weekly.model import (
    FIRED, NOT_FIRED, PARTIAL, RANK, Captive, Crowd, Event, Move, Parabola, Price, Report, Research, Signal,
)
from src.weekly.words import Said, Words, apart, repeats

PHASES = ("Trough", "Recovery", "Expansion", "Boom", "Decline")
SPANS = (("1D", "session"), ("1W", "week"), ("1M", "month"), ("3M", "quarter"), ("6M", "half"), ("1Y", "year"))
STOCKS = 11             # rows of the price table before the indices
HOUSES = 6              # steps of analyst houses with a line of their own
FAILED = 5              # sources that failed, by name
LINKS = 3               # sources behind one sentence
SILENT = timedelta(weeks=3)             # from the first to the fourth report in a row in which a source is empty
LARGEST = 95_000        # bytes of the page; Gmail cuts off everything after 102 KB
HEALTH = ("ok", "warn", "fail", "quiet", "skipped")
SALES = "share sales at Micron"         # as a source that could not be read
AT_THE_PEAK = ("The tiers say how ripe the cycle is. On 22 Jun 2026, the day of SK Hynix's record, 4 of the 6 signals of Tier "
               "1 and 5 of the 7 of Tier 2 were fired, and none of Tier 3 or 4. When to leave is said by the analyst "
               "houses (5b) and the tape alarm.")
# Score, colour, memory type, moat of SK Hynix. The zones of the daily spectrum.
SPECTRUM = (
    (80, "#A6D89B", "HBM dominant", "(R4/C5, R5/C4-C5)", "Strongest moat",
     "Sold-out HBM peak — ~60% share, Samsung gaining"),
    (65, "#C9E5BC", "HBM-leaning", "(R3/C5, R4/C4, R5/C3)", "Strong moat",
     "HBM majority — Samsung + Micron contest at margin"),
    (50, "#FCE38A", "HBM-GDDR / hybrid", "(R1/C5, R3/C3-C4, R4/C2-C3, R5/C1-C2)", "Partial moat",
     "Duopoly with Samsung — architecture transition zone"),
    (30, "#F8A55C", "LPDDR-led", "(R1/C3-C4, R2/C2-C4, R3/C1-C2, R4/C1)", "Weak moat",
     "Samsung-advantaged on LPDDR"),
    (0, "#E0775F", "DDR commodity", "(R1/C1-C2, R2/C1)", "No moat",
     "Compete on margin — Samsung\u00a0/ Micron\u00a0/ CXMT"))


# --------------------------------------------------------------- shared wording

def day_text(day: Optional[date], year: bool = False, weekday: bool = True) -> str:
    if day is None:
        return "—"
    return f"{f'{day:%a} ' if weekday else ''}{day.day} {day:%b}{f' {day.year}' if year else ''}"


def number(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace("-", "−")


def signed(value: Optional[float], digits: int = 1, unit: str = "%") -> str:
    if value is None:
        return "—"
    value = round(value, digits) + 0.0
    return f"{'+' if value > 0 else '−' if value < 0 else '±'}{abs(value):,.{digits}f}{unit}"


def money(value: Optional[float], currency: str = "₩") -> str:
    if value is None:
        return "—"
    return f"{currency}{number(value, 0 if value >= 1000 else 2)}"


def short_money(value: float, currency: str = "₩") -> str:
    """Price targets: ₩4.2M, ₩550K, $1,700, $950."""
    for size, letter in ((1e6, "M"), (1e3, "K")):
        if currency == "₩" and value >= size:
            return f"₩{f'{value / size:.2f}'.rstrip('0').rstrip('.')}{letter}"
    return money(value, currency).removesuffix(".00")


def tokens(count: float) -> str:
    """The length of a request: 8.5K, 200K, 1M tokens."""
    size, letter, digits = (1e6, "M", 1) if count >= 1e6 else (1e3, "K", 1 if count < 1e4 else 0)
    return f"{f'{count / size:.{digits}f}'.removesuffix('.0')}{letter}"


def phase_text(phase: int) -> str:
    return f"{phase} · {PHASES[phase - 1]}"


def alarm_text(level: int) -> str:
    return ("0 · Clear", "1 · Alert", "2 · De-risk", "3 · SELL")[level]


# ----------------------------------------------------------- parabola mode
# One circuit breaker, two modes. From the day SK Hynix is branded a parabola candidate until that run is over, the
# Parabola Circuit Breaker decides in place of the tape alarm. Every figure of the rule comes from its module, so a
# changed rule changes the text. The headings are those of the daily email.
PARABOLA_LIVE = "📈 PARABOLA CIRCUIT BREAKER — RUN LIVE: holding above the stop"
PARABOLA_SELL = "🛑 PARABOLA CIRCUIT BREAKER — SELL: parabola stopped out"


def parabola_until(run: Parabola) -> str:
    """What ends this state of the parabola mode."""
    rule = parabola.CONFIG
    if run.state == "live":
        return f"A close below {money(run.stop)} on the next session is the exit. The stop moves every session."
    over = (run.run_high or run.high) * (1 - rule["run_end_fall"])
    return (f"The SELL stands until the run is over: a close at or below {money(over)}, "
            f"{number(rule['run_end_fall'] * 100)}% below its highest close, or {rule['lapse_sessions']} sessions "
            f"(about {round(rule['lapse_sessions'] / 21)} months) without a new high. Then the tape alarm decides again.")


def parabola_box(run: Parabola) -> str:
    """The text of the box on top while the circuit breaker is in parabola mode. Fixed words, no AI."""
    rule = parabola.CONFIG
    if run.state == "exited":
        again = "The price has made a new high since; the rule does not go back in. " if run.new_high else ""
        return (f"<strong>SK Hynix closed at {money(run.exit_price)} on {day_text(run.exit_day)}, below the stop of "
                f"{money(run.stop)}.</strong> That is {number(run.exit_price / run.high * 100)}% of the highest close of "
                f"the run, {money(run.high)} on {day_text(run.high_day, weekday=False)}, and "
                f"{number(run.exit_price / run.entry, 2)} times the close of the brand day, {money(run.entry)} on "
                f"{day_text(run.brand, weekday=False)}. {again}{parabola_until(run)} By itself the tape alarm reads "
                f"{alarm_text(run.alarm)}.")
    own = f"The tape alarm itself reads {alarm_text(run.alarm)}; it decides again when the run is over."
    below = number((1 - run.stop / run.close) * 100, 1)
    speed = (f"The highest close had doubled the brand close by {day_text(run.doubled, weekday=False)}. Since then the "
             f"stop closes {number(rule['doubled_speed'] * 100)}% of its gap to the highest close every session. "
             if run.doubled else
             f"The first stop was {money(run.first_stop)}, {number(rule['first_stop'] * 100)}% below the brand close. ")
    excused = ("Closes below the stop that did not count, on market-wide shock days: "
               f"{', '.join(day_text(d, weekday=False) for d in run.excused)}. " if run.excused else "")
    return (f"Parabola mode since {day_text(run.brand, weekday=False, year=True)}, when SK Hynix closed at "
            f"{money(run.entry)}: at least {number(rule['brand_gain'])} times its close of six months before and within "
            f"{number((1 - rule['near_high']) * 100)}% of its 3-year high. Highest close since: {money(run.high)} on "
            f"{day_text(run.high_day, weekday=False)}. <strong>Stop for the next session: {money(run.stop)}</strong>, "
            f"{below}% below the last close of {money(run.close)}. {speed}{excused}A close below the stop is the exit. "
            "The stop moves every session and this report comes once a week: the daily report follows it day by day. "
            f"{own}")


def title(report: Report) -> str:
    """Also the subject of the email. It begins like that of the daily one."""
    signals = len(report.signal_moves)
    watched = len(report.last_moves) - signals
    what = ("no signal changed" if not signals else f"{signals} signal{'s' if signals > 1 else ''} changed")
    what += f", {watched} watched indicator{'s' if watched > 1 else ''} moved" if watched else ""
    alarm = f", tape alarm now {alarm_text(report.alarm_level)}" if report.alarm_level != report.alarm_before else ""
    run = report.parabola
    if run and run.state == "exited" and report.period.contains(run.exit_day):
        alarm = ", parabola stop hit: SELL"
    elif run and report.period.contains(run.brand):
        alarm = ", parabola mode begins"
    phase = f", phase {report.phase} begins" if report.phase != report.phase_before else ""
    return f"Memory Cycle Brief — week to {day_text(report.period.end)}: {what}{phase}{alarm}"


def headline(report: Report) -> str:
    """Stands in when the writer has no headline that fits: the change that weighs most, in the words of the program."""
    signals = sorted(report.signal_moves, key=lambda m: (m.up, RANK[m.after], TIER[m.id]), reverse=True)
    watched = [LABEL[m.id] for m in report.last_moves if m.id in WATCH_ONLY]
    if signals:
        first, more = signals[0], len(signals) - 1
        now = {FIRED: "has fired", PARTIAL: "has begun to fire" if first.up else "fires only in part"}.get(first.after, "is off")
        said = f"“{LABEL[first.id]}” {now}" + (f": {first.reason.rstrip('.')}." if first.reason else ".")
        said += f" {more} other signal{'s' if more > 1 else ''} changed." if more else ""
    else:
        said = "No signal changed this week."
    return said + (f" Among the watched indicators moved: {', '.join(watched)}." if watched else "")


def closed_days(period) -> list[str]:
    kr, us = period.closed("KR"), period.closed("US")
    both = [d for d in kr if d in us]
    out = []
    for days, who in ((both, "Korea and the US were"), ([d for d in kr if d not in both], "Korea was"),
                      ([d for d in us if d not in both], "The US was")):
        if days:
            out.append(f"{who} closed on {', '.join(day_text(d) for d in days)}.")
    return out


# ------------------------------------------------------------------------ page

class Page:
    def __init__(self, report: Report, words: Words, images: dict[str, str]):
        self.r, self.w, self.images = report, words, images
        self.news = {n.number: n for n in report.news}
        self.main = next(p for p in report.prices if p.name == "SK Hynix")

    def html(self) -> str:
        parts = [self.header(), self.banners(), self.summary(), self.performance(), self.cycle(), self.tiers(),
                 self.deep_dives(), self.others(), self.revisions(), self.calendar(), self.sources()]
        return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
                f"<title>{escape(title(self.r))}</title><style>{look.STYLE}</style></head>"
                f"<body>{''.join(parts)}<div class='footer'>Memory Cycle Brief, weekly edition. Not investment "
                "advice.</div></body></html>")

    # -- texts ---------------------------------------------------------------

    def _links(self, numbers: list[int]) -> str:
        """The sources behind a sentence, each with its day. The first ones are enough."""
        found: dict[tuple, News] = {}
        for n in (self.news[x] for x in numbers if x in self.news):
            found.setdefault((n.source, n.day), n)
        links = "; ".join(f"<a href='{escape(n.url, quote=True)}'>{escape(n.source)}, {day_text(n.day, weekday=False)}</a>"
                          for n in [*found.values()][:LINKS])
        return f" <span class='g'>({links})</span>" if links else ""

    def said(self, said: Said, lead: bool = False) -> str:
        """A sentence with its sources. `lead`: its first words, up to the colon, name the subject.

        If the check has removed the sentence, the title of its story stands in.
        """
        head, colon, rest = said.text.partition(": ")
        story = next((self.news[n] for n in said.news if n in self.news), None)
        text = (f"<strong>{escape(head)}:</strong> {_sentence(rest)}" if lead and colon and len(head.split()) <= 5
                else _sentence(said.text or (story.title if story else "")))
        return text + self._links(said.news)

    def _image(self, name: str, text: str) -> str:
        return (f"<img src='{self.images[name]}' alt='{escape(text, quote=True)}' class='chart' width='640'/>"
                if name in self.images else "")

    # -- top -----------------------------------------------------------------

    def header(self) -> str:
        r, p = self.r, self.r.period
        prices = (f"prices of {day_text(p.us_day)}" if p.kr_day == p.us_day else
                  f"prices of {day_text(p.kr_day)} in Korea and {day_text(p.us_day)} in the US")
        lines = [f"Week ending {p.end:%A, %B} {p.end.day}, {p.end.year} · {prices}", *closed_days(p)]
        if p.missed:
            lines.append(f"This report covers {p.missed + 1} weeks, because the one before did not go out.")
        away = [name for name in r.down if name != SALES]       # “Insider sales” names that one
        if away:
            lines.append(f"Not reachable this week: {', '.join(away)}.")
        if r.sample:
            lines.append(r.sample)
        return ("<h1>Memory Cycle Weekly Brief</h1>"
                f"<div class='subtitle'>{'<br/>'.join(escape(line) for line in lines)}</div>")

    def banners(self) -> str:
        """The circuit breaker as long as it is on or in parabola mode, and a new phase in the week it begins."""
        r, level = self.r, self.r.alarm_level
        icon, colors = look.ALARM[level]
        moved = level != r.alarm_before
        out = []
        if r.parabola:                  # parabola mode: its own box, also while no alarm is on
            live = r.parabola.state == "live"
            out.append(banner(look.RUN if live else look.SELL, PARABOLA_LIVE if live else PARABOLA_SELL,
                              parabola_box(r.parabola)))
        elif level:
            since = (f"Moved from {alarm_text(r.alarm_before)} on {day_text(r.alarm_since)}." if moved else
                     f"Level held since {day_text(r.alarm_since, weekday=False)}.")
            below = number((1 - self.main.close / r.high) * 100, 1)
            why = escape(r.alarm_reason) if moved and r.alarm_reason else (
                f"SK Hynix is <strong>{below}% below</strong> its peak of {day_text(r.high_day, weekday=False)}.")
            out.append(banner(colors, f"{icon} TAPE CIRCUIT BREAKER — LEVEL {level}: {ACTION_LABELS[level]}",
                              f"{since} {why} {escape(r.alarm_until)}" if moved else f"{why} {since} {escape(r.alarm_until)}"))
        elif moved:
            out.append(banner(colors, f"{icon} TAPE CIRCUIT BREAKER — CLEARED",
                              f"Stepped down from {alarm_text(r.alarm_before)} on {day_text(r.alarm_since)}."))
        if r.phase != r.phase_before:
            colors, call = (look.SELL, "🛑 GET OUT") if r.phase == 5 else (look.STAGE, "⏭ PHASE CHANGE")
            out.append(banner(
                colors, f"{call} — PHASE {r.phase} ({PHASES[r.phase - 1].upper()}) BEGINS",
                f"Phase {r.phase_before} ({PHASES[r.phase_before - 1]}) → Phase {r.phase} "
                f"({PHASES[r.phase - 1]}) on {day_text(r.phase_since)}. {escape(r.phase_reason)}"))
        elif r.warned and r.phase != 5:
            out.append(banner(
                look.ALERT, "⚠️ PEAK WARNING", f"The cycle is ripe, and since {day_text(r.warned, weekday=False)} analyst "
                f"houses have begun to turn. {escape(r.signal(ESTIMATES).reading)}."))
        return "".join(out)

    # -- executive summary ---------------------------------------------------

    def summary(self) -> str:
        r = self.r
        since = (f" since the peak of {day_text(r.high_day, weekday=False)}" if r.phase == 5 else
                 f" since {day_text(r.phase_since, weekday=False)}" if r.phase_since else "")
        points = "".join(f"<li>{self.said(s, lead=True)}</li>" for s in self.w.points)
        if self.w.next.text:
            points += f"<li><strong>Next:</strong> {self.said(self.w.next)}</li>"
        return ("<div class='exec-summary'><h2>Executive summary</h2><div class='exec-line'><strong>We are currently in "
                f"Phase <span class='phase-tag'>{r.phase}</span> ({PHASES[r.phase - 1]}{since}).</strong> "
                f"{' | '.join(map(self._tier, TIERS))}</div>{self._triggers()}"
                f"<div class='exec-brief'><strong>{escape(self.w.headline)}</strong><ul class='li'>{points}</ul></div></div>")

    def _tier(self, tier: int) -> str:
        now, before = self.r.tier_count(tier), self.r.tier_count(tier, True)

        def text(count: tuple[int, int, int], word: str = "") -> str:
            return f"{count[0]}/{count[2]}{word}" + (f" ({count[1]} partial)" if count[1] else "")
        return f"T{tier}: {text(now, ' fired')}" + (f", was {text(before)}" if now != before else "")

    def _triggers(self) -> str:
        """Every change of the week that still stands, then what came and went."""
        r, out = self.r, []
        for m in r.last_moves:
            words = self.w.moves.get(m.id) or Said(m.reason)
            links = self._links(m.news + words.news)
            back = f" <strong>Stepped back because:</strong> {_sentence(m.reversal)}" if m.reversal and not m.up else ""
            colors, label, meaning = self._kind(m)
            out.append(trigger(colors, label, f"<strong>{escape(LABEL[m.id])}</strong> — {m.before} → {m.after} on "
                                              f"{day_text(m.day)}. {_sentence(words.text)}{links}{back}{meaning}"))
        if not out:
            known = [s for s in r.signals if s.since]
            last = max(known, key=lambda s: s.since) if known else None
            out.append("<div class='exec-line' style='color:#5F5E5A'><em>No new trigger events this week.</em>"
                       + (f" Last change: {day_text(last.since, weekday=False)}, {escape(last.name)} → {last.status}."
                          if last else "") + "</div>")
        undone = [m for m in r.moves if m.undone]
        for signal_id in dict.fromkeys(m.id for m in undone):
            steps = [m for m in undone if m.id == signal_id]
            path = "; ".join(f"{day_text(m.day)} {m.before} → {m.after}" for m in steps)
            out.append(f"<div class='exec-line'><strong>Changed and changed back:</strong> "
                       f"{escape(LABEL[signal_id])}: {path}. {_sentence(steps[-1].reason)}</div>")
        return "".join(out)

    def _kind(self, m: Move) -> tuple[tuple[str, ...], str, str]:
        """Colours and heading of a change, and what it means if the heading could mislead."""
        colors, tier, plateau = look.CHANGE[m.after], f"TIER {self.r.signal(m.id).tier}", self.r.signal(PLATEAU).status
        if m.id in WATCH_ONLY:
            return colors, "INDICATOR CHANGED STATUS — WATCH ONLY", ""
        if m.up:
            return colors, f"NEW TRIGGER EVENT — {tier}", ""
        if m.id == BOOM and plateau != NOT_FIRED:       # as in the daily email never green or amber
            box, border, _, text = look.STAGE
            return ((box, border, text), f"⏭ STAGE PROGRESSION — {tier}",
                    f" The signal “{LABEL[PLATEAU]}” is {plateau}: a later stage of the cycle, not an improvement.")
        return colors, f"SIGNAL DOWNGRADE — {tier}", ""

    # -- 1 performance -------------------------------------------------------

    def performance(self) -> str:
        r, p = self.r, self.r.period
        head = "".join(f"<th>{name}</th>" for name, _ in SPANS)
        days = (day_text(p.us_day) if p.kr_day == p.us_day else
                f"{day_text(p.kr_day)} in Korea, {day_text(p.us_day)} in the US")
        out = ["<h2>1. Performance overview</h2>",
               f"<table class='tg'><thead><tr><th style='width:21%'>Ticker</th><th class='wide' style='width:14%'>Last</th>"
               f"{head}</tr></thead>"
               f"<tbody>{''.join(map(self._price, r.prices[:STOCKS]))}<tr class='gr'><td colspan='7'>Indices</td>"
               f"<td class='wide'></td></tr>{''.join(map(self._price, r.prices[STOCKS:]))}</tbody></table>",
               f"<p class='nt'>1D: the last session ({days}) against the one before. 1W: since the last report, "
               f"{day_text(p.after)}."]
        if r.swing:
            (first, start), (last, stop) = r.swing
            out.append(f" Within the week SK Hynix went from {money(start)} on {day_text(first)} to {money(stop)} on "
                       f"{day_text(last)}, {signed((stop / start - 1) * 100)}.")
        return "".join(out) + "</p>"

    def _price(self, p: Price) -> str:
        last = escape(p.note or "—") if p.close is None else _last(p)
        changes = "".join(f"<td class='n nb'>{_change(getattr(p, key), 2 if key == 'session' else 1)}</td>"
                          for _, key in SPANS)
        return (f"<tr><td><strong>{escape(p.name)}</strong> <span class='g wide'>{escape(p.ticker)}</span>"
                f"<div class='ph g'>{last}</div></td><td class='wide n'>{last}</td>{changes}</tr>")

    # -- 2 cycle -------------------------------------------------------------

    def cycle(self) -> str:
        r = self.r
        typical = list(CYCLE_PHASE_DURATIONS_MONTHS.values())[4]
        gone = round((r.period.end - r.high_day).days / 30.44)
        begun = (f"Phase 5 began at the highest close, {money(r.high)} on {day_text(r.high_day, weekday=False, year=True)} "
                 f"(adjusted for dividends). It is {gone} month{'' if gone == 1 else 's'} old and typically lasts about "
                 f"{typical}. {r.phase_called} " if r.phase == 5 else "")
        return ("<h2>2. Where we stand in the cycle</h2>"
                + self._image("cycle", "SK Hynix price in the five phases of the cycle, with the peak at the end of phase 4")
                + f"<p class='nt'>{escape(begun + r.phase_next)}</p>")

    # -- 3 tiers -------------------------------------------------------------

    def tiers(self) -> str:
        out = ["<h2>3. Tier indicators — weekly status</h2>", f"<p class='nt'>{AT_THE_PEAK}</p>"]
        for tier, name in TIERS.items():
            rows = [self._row(s) for s in self.r.signals if s.tier == tier and s.counted]
            out.append(f"<h3 style='background:{TIER_COLORS[tier]};padding:6px 10px;border-radius:3px'>"
                       f"{escape(name)}</h3>"
                       + table([("Indicator", 18), ("What we look for", 25), ("Where we stand", 29), ("New this week", 28)],
                               rows))
        return "".join(out)

    def _row(self, s: Signal) -> str:
        """The name of each column stands before its text as well, for a phone, where the row becomes a block. What we
        look for is the same every week, so it is printed a little lighter."""
        text = (self.w.stands.get(s.id) or Said(s.stand)).text or next(     # no text passed the check: why it changed
            (m.reason for m in self.r.last_moves if m.id == s.id), "")
        stand = _sentence(s.reading or apart(text, (self.w.lines.get(s.id) or Said("")).text)) or _grey("No assessment yet.")
        cells = ((" class='lf'", "Look for", _sentence(CATALOG[s.id].fires)), ("", "Now", stand), ("", "New", self._new(s)))
        return (f"<tr><td><strong>{escape(s.name)}</strong> {self._status(s)}</td>" + "".join(
            f"<td{look}><span class='lb'>{name}:</span> {text}</td>" for look, name, text in cells) + "</tr>")

    def _status(self, s: Signal) -> str:
        since = " · ".join([f"since {day_text(s.since, weekday=False)}"] * bool(s.since) + [f"was {s.before}"] * s.moved)
        return badge(s.status) + (f" {_grey(since)}" if since else "")

    def _new(self, s: Signal, card: bool = False) -> str:
        """What the week brought: the change of the figure, then the writer's line. `card`: for section 4."""
        r, code = self.r, s.fresh
        if s.id == ESTIMATES and r.steps_count:
            code = r.steps_count
        if s.id == CAPTIVE and r.captive and r.captive.research and r.captive.research.day > r.period.after:
            code = f"{_sentence(code)} The half-yearly research is new".strip()
        said, stand = self.w.lines.get(s.id) or Said(""), (self.w.stands.get(s.id) or Said("")).text
        if not s.reading and repeats(said.text, stand) and apart(stand, said.text) == stand:
            said = replace(said, text="That is this week's news.")      # the column beside it tells the same
        line = self.said(said) if card or s.id not in DEEP else "More in section 4."
        text = " ".join(x for x in (_sentence(code), line) if x)
        if not text and s.moved:
            text = "Changed this week, see the executive summary."
        if not text and s.id == INSIDERS and SALES in r.down:
            text = "Micron's share sales could not be read this week."
        return text or _grey("No news that matters." if r.news_on(s) else "Nothing new.")

    # -- 4 deep dives --------------------------------------------------------

    def deep_dives(self) -> str:
        """DRAM has its row in section 3 as well. The two others are only watched and stand here alone."""
        out = ["<h2>4. Deep dive</h2>"]
        for signal_id, card in ((DRAM, self._dram), (CAPTIVE, self._captive), (RIVALS, self._rivals)):
            s, (texts, rest) = self.r.signal(signal_id), card()
            if not s.counted:
                texts = {"What we look for": _sentence(CATALOG[signal_id].fires), **texts}
            out.append(f"<h3>{escape(s.name)} &nbsp;{self._status(s)}</h3>" + "".join(
                f"<p class='p'><strong>{head}:</strong> {text}</p>"
                for head, text in {**texts, "New this week": self._new(s, card=True)}.items() if text) + rest)
        return "".join(out)

    def _dram(self) -> tuple[dict[str, str], str]:
        d = self.r.dram
        return {"Where we stand": " ".join(x for x in (
            f"DDR5 16Gb costs <strong>{money(d.spot, '$')}</strong> on the spot market. The weekly average, "
            f"{money(d.average, '$')}, is {signed(d.fall)} from its 12-week high. The contract price was "
            f"<strong>{money(d.contract.usd, '$')}</strong> in {d.contract.month:%B}, <strong>{signed(d.contract.growth)}"
            f"</strong> in three months and {signed(d.contract.in_a_month)} in the last one.", escape(d.note)) if x)}, self._pictures(
                44, "matrix", "Cycle matrix with the position now and at the last report",
                self._image("spot", "DDR5 spot price, contract price and contract growth over time"))

    def _captive(self) -> tuple[dict[str, str], str]:
        c = self.r.captive
        if c is None:
            return {"Where we stand": "Not computed this week."}, ""
        _, _, kind, _, moat, _ = next(zone for zone in SPECTRUM if c.score >= zone[0])
        ahead = c.cell[0] - c.needed[0]
        market = (f"The market buys {'one row' if ahead == 1 else f'{ahead} rows'} above that need" if ahead else
                  "The market buys the same")
        sales = (f" AI sales of the large cloud companies run at <strong>${number(c.sales)}B</strong> a year"
                 f"{f', {signed(c.growth, 0)}' if c.growth is not None else ''}{_quarter(c.quarter)}." if c.sales else "")
        return {
            "Where we stand": (
                f"<strong>{c.score} of 100</strong>: {escape(kind)}, {escape(moat.lower())} for SK Hynix. The most "
                f"efficient large AI model, {escape(c.model)}, needs {number(c.memory, 1)} GB of memory for 1M tokens, and "
                f"an average request has {tokens(c.context)} tokens: field R{c.needed[0]}/C{c.needed[1]}. {market}: "
                f"R{c.cell[0]}/C{c.cell[1]}.{sales}"),
            "What would move it": _sentence(c.ahead), "Cross-check": _signs(c),
        }, self._pictures(
            50, "captive", "Matrix of memory need per token and length of context",
            self._image("spectrum", f"SK Hynix HBM captive-ratio spectrum, {c.score} of 100")) + (
            _research(c.research) if c.research else "")

    def _rivals(self) -> tuple[dict[str, str], str]:
        return {"Where we stand": _sentence(self.r.signal(RIVALS).reading)}, ""

    def _pictures(self, width: int, name: str, text: str, second: str) -> str:
        """Two pictures side by side, one below the other on a phone."""
        return (f"<table><tbody><tr><td class='pic' style='width:{width}%'>{self._image(name, text)}</td>"
                f"<td class='pic' style='width:{100 - width}%'>{second}</td></tr></tbody></table>")

    # -- 5 news --------------------------------------------------------------

    def others(self) -> str:
        return "<h2>5. Other news of the week</h2>" + (
            "".join(f"<div class='news-item p'>{self.said(s, lead=True)}</div>" for s in self.w.news)
            or "<p class='p'>Nothing else worth your time.</p>")

    # -- 5b analysts ---------------------------------------------------------

    def revisions(self) -> str:
        """How many houses have turned, in a year's picture and per stock, and the steps of the week."""
        r, signal = self.r, self.r.signal(ESTIMATES)
        out = ["<h2>5b. Analyst sentiment</h2>",
               f"<p class='p'>{self._status(signal)} {_sentence(signal.reading)}</p>",
               self._image("analysts", "Share of the analyst houses that have turned on memory, over one year")]
        if r.crowds[1:]:
            out.append(table([("Stock", 28), ("Houses turned", 16), *((house, 28) for house in LEADERS)],
                             list(map(self._crowd, r.crowds[1:])), "tg"))
        out += [f"<p class='p'><strong>{escape(house)}</strong> {escape(did)}, {day_text(day)}.</p>"
                for house, day, did in r.steps[:HOUSES]]
        if len(r.steps) > HOUSES:
            out.append(f"<p class='p'>All steps of the week: {_sentence(r.steps_count)}</p>")
        if not r.steps:
            out.append("<p class='p'>No house changed its view this week, as far as our sources show.</p>")
        return "".join(out) + (
            f"<p class='nt'>A house has turned if within a year its rating fell below its best, its price target or profit "
            f"estimate fell {CUT}% or more, or it warned investors to sell or that the peak is near. Only a better rating or "
            f"a higher target takes that back. Partially fired: {' or '.join(LEADERS)}, or {MANY:.0%} of all houses. Fired: "
            f"both of them, one of them and {MANY:.0%} of the others, or a third of all. If within three months the average "
            f"profit estimate falls {CUT}% or the share of Buy ratings {CUT} points, that counts like {MANY:.0%} of the "
            f"houses.</p>")

    def _crowd(self, c: Crowd) -> str:
        leaders = "".join(f"<td class='tx'>{escape(c.leaders.get(house, '')) or _grey('not turned')}</td>" for house in LEADERS)
        return (f"<tr><td><strong>{escape(c.stock)}</strong><br/>{badge(c.status)}</td>"
                f"<td class='n'>{len(c.turned)} of {c.known}</td>{leaders}</tr>")

    # -- 6 calendar ----------------------------------------------------------

    def calendar(self) -> str:
        rows = [self._event(e) for e in self.r.events]
        return "<h2>6. Calendar — next five weeks</h2>" + (
            table([("Date", 22), ("Event", 78)], rows, "tg") if rows else "<p class='p'>No major events.</p>")

    def _event(self, e: Event) -> str:
        tint, signals = _CATEGORY_TINTS.get(e.kind, "#ffffff"), ", ".join(LABEL[i] for i in e.signals)
        moves = f" <span class='g'>{escape(signals)}</span>" if signals else ""
        return (f"<tr><td class='n nb' style='background:{tint}'>{'' if e.exact else 'about '}"
                f"{day_text(e.day, weekday=False)}</td><td class='tx'>{escape(e.title)}{moves}</td></tr>")

    # -- 7 sources -----------------------------------------------------------

    def sources(self) -> str:
        r, out = self.r, ["<h2>7. Data sources</h2>"]
        if r.sources:
            counts = {kind: sum(s.health == kind for s in r.sources) for kind in HEALTH}
            pills = " ".join(f"<span class='validation-pill validation-{kind}'>{kind.upper()} {n}</span>"
                            for kind, n in counts.items() if n)
            out.append(f"<div class='validation-summary'>{pills}</div>")
        failed = [s.name + (f" (since {day_text(s.since, weekday=False)})" if s.since else "")
                  for s in r.sources if s.health == "fail"]
        silent = [s.name for s in r.sources if s.health == "warn" and s.since and r.period.end - s.since >= SILENT]
        lines = [*_named("Failed", failed), *_named("Nothing new for four weeks or more, please check", silent), *r.health]
        if not lines and not r.down:
            lines = ["All sources answered."]
        if r.cost_usd is not None:
            month = f", weekly reports of the last 30 days ${r.cost_month:.2f}" if r.cost_month else ""
            lines.append(f"AI cost: this report ${r.cost_usd:.2f}{month}.")
        return "".join(out) + "".join(f"<p class='p'>{escape(line)}</p>" for line in lines) + (
            "<p class='nt'>WARN: answered, but had nothing new. QUIET: the same, and normal for that source.</p>"
            if any(s.health in ("warn", "quiet") for s in r.sources) else "")


def _named(what: str, names: list[str]) -> list[str]:
    more = f" and {len(names) - FAILED} more" if len(names) > FAILED else ""
    return [f"{what}: {'; '.join(names[:FAILED])}{more}."] if names else []


# ------------------------------------------------------------- captive ratio

def _quarter(name: str) -> str:
    """"2026-Q1": the sales figures are only as new as the last one the research found."""
    if not name:
        return ""
    year, n = name.split("-Q")
    return f" (figures of the {('first', 'second', 'third', 'fourth')[int(n) - 1]} quarter of {year})"


def _signs(c: Captive) -> str:
    """Two signs that speak for or against the pull to HBM. The daily email names a third one, the number of
    news items about other chips, but nothing counts them there: it always shows 0."""
    if not (c.others and c.trend):
        return ""
    small = all(share.startswith("<") for _, share in c.others)
    chips = ", ".join(f"{name} {share}" for name, share in c.others)
    signs = [(small, f"chips that work without it have {'almost no' if small else 'gained a'} share of AI computing "
                     f"({chips})"), (c.trend == "rising", f"DRAM prices of the last 90 days are {c.trend}")]
    yes = sum(ok for ok, _ in signs)
    return escape(f"{yes} of 2 signs back{'s' if yes == 1 else ''} the pull to HBM. "
                  + " ".join(f"{'Yes' if ok else 'No'}: {text}." for ok, text in signs), quote=False)


def _research(r: Research) -> str:
    """What the half-yearly research behind the captive ratio found."""
    def was(now: str, before: str) -> str:
        return f"{now} {_grey(f'(was {before})')}" if before != now else now

    rows = [(escape(u.name), was(f"{u.share:.0f}%", f"{u.share_before:.0f}%"), was(tokens(u.length), tokens(u.length_before)))
            for u in r.uses]
    rows.append(("<strong>Average request</strong>", "", was(tokens(r.average), tokens(r.average_before))))
    at_minimum = [u for u in r.uses if u.found is not None]
    note = (f"{len(at_minimum)} of the {len(r.uses)} lengths stand at a set minimum, because the research found shorter "
            f"requests. With the lengths as found, the average would be about {tokens(r.average_found)} tokens and the "
            f"score {r.score_found}. " if at_minimum else "")
    older = (f", was {number(r.memory_before, 1)} GB ({escape(r.model_before)})" if r.memory_before != r.memory else "")
    return (f"<p class='p'><strong>Half-yearly research of {day_text(r.day, year=True, weekday=False)}</strong>, "
            f"the next one on {day_text(r.next, year=True, weekday=False)}. Memory for 1M tokens: "
            f"{number(r.memory, 1)} GB ({escape(r.model)}){older}.</p>"
            + table([("AI use", 40), ("Share of tokens", 28), ("Tokens per request", 32)],
                    [f"<tr><td>{name}</td><td class='n'>{share}</td><td class='n'>{length}</td></tr>"
                     for name, share, length in rows], "tg")
            + (f"<p class='nt'>{note}</p>" if note else ""))


# ---------------------------------------------------------------- small pieces

def _grey(text: str) -> str:
    return f"<span class='g'>{text}</span>"


def _sentence(text: str) -> str:
    text = text.strip()
    return escape(text if not text or text[-1] in ".!?" else f"{text}.", quote=False)


def _change(value: Optional[float], digits: int) -> str:
    """A change in percent, green or red as in the daily email. Large ones have fewer digits, or a phone cuts them."""
    if value is None:
        return "<span class='perf-flat'>n/a</span>"
    digits = 0 if abs(value) >= 99.95 else min(digits, 1) if abs(value) >= 9.995 else digits
    kind = "flat" if abs(value) <= 0.05 else "pos" if value > 0 else "neg"
    return f"<span class='perf-{kind}'>{signed(value, digits)}</span>"


def _last(p: Price) -> str:
    return number(p.close, 0 if p.currency == "₩" else 2) + {"₩": " KRW", "$": " USD"}.get(p.currency, "")


def page(report: Report, words: Words, images: dict[str, str]) -> str:
    """The whole page. `images`: where each picture is found, for example "cid:cycle"."""
    return Page(report, words, images).html()
