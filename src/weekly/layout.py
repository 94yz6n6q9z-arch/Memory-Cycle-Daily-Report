"""The weekly page: the daily email its owner knows, with the content of a week.

Same order, same boxes, tables and colours (see look.py). What differs is meant
for a week: "since the last report" in place of "today", what a figure was a
week ago next to it, and tables that turn into blocks on a phone.

All figures, dates, statuses and links come from the report. The words only add
sentences.
"""
from __future__ import annotations

from datetime import date
from html import escape
from typing import Optional

from src.analysis.dhcr import CONTEXT_BANDS, lookup_zone
from src.analysis.tape_circuit_breaker import ACTION_LABELS
from src.email_module.template import _CATEGORY_TINTS, _SOURCE_TYPE_LABELS, TIER_COLORS, TIER_LABELS
from src.config import EPS_SCORING_THRESHOLDS
from src.weekly import look
from src.weekly.catalog import CAPTIVE, CATALOG, DEEP, LABEL, LISTING, NAME, PLATEAU, RIVALS, TIER, TITLE, WATCH_ONLY
from src.weekly.look import badge, banner, group, inline, label, table, trigger
from src.weekly.model import (FIRED, NOT_FIRED, PARTIAL, Analyst, Event, Move, Part, Price, Report,
                              Scenario, Signal, months_away, window_over)
from src.weekly.words import Card, Said, Words

PHASES = ("Trough", "Recovery", "Expansion", "Boom", "Decline")
SPANS = (("1W", "week"), ("1M", "month"), ("3M", "quarter"), ("6M", "half"), ("1Y", "year"))
STOCKS = 11             # rows of the price table before the indices
BANNERS = 4             # changes that get a box of their own on top of the page
FIRST = ("t3_relative_strength", "t2_eps_revisions")      # their boxes have a text of their own and come first
TITLED = 80             # letters of a news title in a list of links
MOVES = 10              # broker actions with a row of their own
DETAIL = 90             # letters of an error text
LARGEST = 95_000        # bytes of the page; Gmail cuts off everything after 102 KB
# From the full page to the shortest one: how many links a signal without news from the writer lists, whether the
# sources that brought nothing are named, and whether section 3 repeats the links of section 4.
SHAPES = ((2, True, True), (1, True, True), (0, True, True), (0, False, True), (0, False, False))
ON = -EPS_SCORING_THRESHOLDS["rolling_30d_fire_threshold"]              # points of cuts in 30 days
EARLY = -EPS_SCORING_THRESHOLDS["rolling_7d_early_warning"]             # points of cuts in 7 days
STRENGTH = {"red": -10.0, "yellow": -5.0}               # points behind the S&P 500
HEALTH = ("ok", "warn", "fail", "quiet", "skipped")
KINDS = ("edgar", "rss", "google_news", "scraper", "yfinance", "fmp", "llm")        # of sources, in this order
MEANINGS = {"ok": "reached and returned items", "warn": "reached, but nothing where items were expected",
            "quiet": "reached, and nothing is normal here", "fail": "not reached or not readable",
            "skipped": "not asked, for example without a key"}
AHEAD = ((7, "Imminent (≤7 days)"), (14, "Next 2 weeks"), (28, "In 2-4 weeks"), (60, "In 1-2 months"),
         (999, "In 2-3 months"))
BOXES = (("Tier 1 fired", (1,), "#A04030", "#FDF0EC"), ("Tier 2 fired", (2,), "#B5760A", "#FBF3E1"),
         ("Tier 3 and 4 fired", (3, 4), "#791F1F", "#FCEBEB"))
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
    """Price targets: ₩4.2M, ₩550K, $1,700."""
    for size, letter in ((1e6, "M"), (1e3, "K")):
        if currency == "₩" and value >= size:
            return f"₩{f'{value / size:.2f}'.rstrip('0').rstrip('.')}{letter}"
    return money(value, currency)


def phase_text(phase: int) -> str:
    return f"{phase} · {PHASES[phase - 1]}"


def alarm_text(level: int) -> str:
    return ("0 · Clear", "1 · Alert", "2 · De-risk", "3 · SELL")[level]


def title(report: Report) -> str:
    """Also the subject of the email. It begins like that of the daily one."""
    signals = len(report.signal_moves)
    watched = len(report.last_moves) - signals
    what = ("no signal changed" if not signals else f"{signals} signal{'s' if signals > 1 else ''} changed")
    what += f", {watched} watched indicator{'s' if watched > 1 else ''} moved" if watched else ""
    alarm = f", tape alarm now {alarm_text(report.alarm_level)}" if report.alarm_level != report.alarm_before else ""
    phase = f", phase {report.phase} begins" if report.phase != report.phase_before else ""
    return f"Memory Cycle Brief — week to {day_text(report.period.end)}: {what}{phase}{alarm}"


def headline(report: Report) -> str:
    """Stands in when the writer has no headline that fits."""
    signals = [CATALOG[m.id].short for m in report.signal_moves]
    watched = [CATALOG[m.id].short for m in report.last_moves if m.id in WATCH_ONLY]
    said = (f"{len(signals)} signal{'s' if len(signals) > 1 else ''} changed: {', '.join(signals)}." if signals
            else "No signal changed this week.")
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
    """`links`, `empty` and `repeat`: see SHAPES."""

    def __init__(self, report: Report, words: Words, images: dict[str, str], links: int = 2, empty: bool = True,
                 repeat: bool = True):
        self.r, self.w, self.images = report, words, images
        self.links, self.empty, self.repeat = links, empty, repeat
        self.news = {n.number: n for n in report.news}
        self.main = next(p for p in report.prices if p.name == "SK Hynix")

    def html(self) -> str:
        parts = [self.header(), self.banners(), self.summary(), self.performance(), self.cycle(),
                 self.tiers(), self.deep_dives(), self.themes(), self.revisions(), self.calendar(),
                 self.sources(), self.footer()]
        return ("<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
                f"<title>{escape(title(self.r))}</title><style>{look.STYLE}</style></head>"
                f"<body>{''.join(parts)}</body></html>")

    # -- links ---------------------------------------------------------------

    def _link(self, number_: int, kind: str = "", titled: bool = False) -> str:
        """A news item by its source and day, or by its title with both behind it."""
        n = self.news[number_]
        text = f"{n.source}, {day_text(n.day, weekday=False)}"
        if titled:
            head = n.title if len(n.title) <= TITLED else n.title[:TITLED].rsplit(" ", 1)[0] + " …"
            text = f"{head} ({text})"
        return f"<a href='{escape(n.url, quote=True)}'{kind}>{escape(text)}</a>"

    def said(self, said: Said, kind: str = "") -> str:
        """A sentence with its dated sources behind it."""
        links = "; ".join(self._link(n, kind) for n in said.news)
        return escape(said.text) + (f" ({links})" if links else "")

    def _titles(self, numbers: list[int], most: int) -> str:
        """The list of links below a signal, as in the daily email."""
        links = " · ".join(self._link(n, titled=True) for n in list(dict.fromkeys(numbers))[:most])
        return f"<div class='links-list'>{links}</div>" if links else ""

    # -- header --------------------------------------------------------------

    def header(self) -> str:
        r, p = self.r, self.r.period
        prices = (f"prices as of {day_text(p.kr_day)}" if p.kr_day == p.us_day else
                  f"prices as of {day_text(p.kr_day)} in Korea and {day_text(p.us_day)} in the US")
        lines = [f"Week ending {p.end:%A, %B} {p.end.day}, {p.end.year} · since the last report of "
                 f"{day_text(p.after)} · {prices}", *closed_days(p)]
        if p.missed:
            lines.append(f"This report covers {p.missed + 1} weeks, because the one before did not go out.")
        out = ["<h1>Memory Cycle Weekly Brief</h1>", f"<div class='subtitle'>{'<br/>'.join(lines)}</div>"]
        if r.sample:
            out.append("<div class='market-summary' style='background:#FFF6DC;border-left-color:#C68A2A'>"
                       f"{escape(r.sample)}</div>")
        if r.down:
            out.append(f"<div class='market-summary'><strong>Not reachable this week:</strong> "
                       f"{escape(', '.join(r.down))}.</div>")
        return "".join(out)

    # -- banners -------------------------------------------------------------

    def banners(self) -> str:
        r = self.r
        out = [self._alarm()]
        if r.phase != r.phase_before:
            out.append(banner(
                look.STAGE, f"⏭ PHASE CHANGE — PHASE {r.phase} ({PHASES[r.phase - 1].upper()}) BEGINS",
                f"Phase {r.phase_before} ({PHASES[r.phase_before - 1]}) → Phase {r.phase} "
                f"({PHASES[r.phase - 1]}) on {day_text(r.phase_since)}.", escape(r.phase_reason)))
        moves = sorted(r.last_moves, key=lambda m: FIRST.index(m.id) if m.id in FIRST else len(FIRST))
        out += [self._changed(m) for m in moves[:BANNERS]]
        if len(r.last_moves) > BANNERS:
            out.append(f"<p class='p'>+{len(r.last_moves) - BANNERS} further trigger event(s) — see the "
                       "executive summary.</p>")
        return "".join(out)

    def _alarm(self) -> str:
        r, level = self.r, self.r.alarm_level
        if not level:
            return "" if not r.alarm_before else banner(
                look.BANNER[NOT_FIRED], "✅ TAPE CIRCUIT BREAKER — CLEARED",
                f"The tape alarm stepped down from {alarm_text(r.alarm_before)} on {day_text(r.alarm_since)}.")
        icon, colors = look.ALARM[level]
        fall = (self.main.close / r.high - 1) * 100
        text = (f"Cycle peak {money(r.high)} on {day_text(r.high_day, weekday=False)}; last close "
                f"{money(self.main.close)} ({day_text(self.main.day, weekday=False)}) = "
                f"<strong>{signed(fall)}</strong> from peak.")
        if level >= 2:
            text = f"<strong>Post-peak confirmed by the tape.</strong> {text}"
        if r.alarm_now:
            text += f" Components fired: {escape(r.alarm_now)}."
        was = (f"Moved this week from {alarm_text(r.alarm_before)} to {alarm_text(level)}. "
               if level != r.alarm_before else "")
        return banner(colors, f"{icon} TAPE CIRCUIT BREAKER — LEVEL {level}: {ACTION_LABELS[level]}", text,
                      f"{was}Level held since {day_text(r.alarm_since, year=True)}. {escape(r.alarm_until)}")

    def _changed(self, m: Move) -> str:
        """The box of one change, in the words of the daily email."""
        name, tier = TITLE[m.id], TIER[m.id]
        status = f"Status: {m.before} → {m.after} on {day_text(m.day)}"
        if self._progress(m):
            return banner(
                look.STAGE, "⏭ STAGE PROGRESSION — CapEx boom signal superseded by plateau",
                "CapEx acceleration signal de-escalated while the CapEx PLATEAU signal is "
                f"{self.r.signal(PLATEAU).status} — hyperscalers keep spending at scale but have stopped "
                "accelerating. This is late-cycle progression, not an improvement.", f"{status}. {_sentence(m.reason)}")
        own = self._own_box(m)
        if own:
            colors, head, text, lines, rest = own
            if not lines:
                return banner(colors, head, text, f"{status}. {_sentence(m.reason)}")
            figures = "".join(f"<li>{line}</li>" for line in lines)
            return banner(colors, head, text,
                          f"<ul style='margin:2px 0 6px;padding-left:18px'>{figures}</ul>{status}; {rest}")
        icon = "🚨" if m.after == FIRED else "⚠️" if m.after == PARTIAL else "✅"
        if m.id in WATCH_ONLY:
            head = f"{icon} INDICATOR CHANGED STATUS — {name} (watched, not counted)"
        elif m.up:
            head = f"{icon} NEW TIER {tier} TRIGGER{' (PARTIAL)' if m.after == PARTIAL else ''} — {name}"
        else:
            head = f"{icon} SIGNAL DOWNGRADE — {name} (Tier {tier})"
        return banner(look.BANNER[m.after], head, f"{status}.", _sentence(m.reason))

    def _progress(self, m: Move) -> bool:
        """The spending boom ends because the companies hold their plans: a later stage, no relief."""
        return m.id == "t2_capex_parabolic" and not m.up and self.r.signal(PLATEAU).status != NOT_FIRED

    def _own_box(self, m: Move) -> Optional[tuple[tuple[str, str, str, str], str, str, list[str], str]]:
        """The two boxes that say more than which signal it is: colours, heading, text, the figures of single
        stocks, and of which day they are."""
        r = self.r
        end = f"figures of {day_text(r.period.end)}. {_sentence(m.reason)}"
        if m.id == "t3_relative_strength" and m.after == FIRED:
            behind = [f"{escape(stock)} vs S&amp;P 500: 5d {signed(five, 1, 'pp')} / 20d {signed(twenty, 1, 'pp')}"
                      for stock, (five, twenty) in r.gaps_fired.items()
                      if None not in (five, twenty) and max(five, twenty) <= STRENGTH["red"]]
            return (look.ALERT, "🚨 RELATIVE STRENGTH RED FIRE",
                    "Memory pure-plays underperforming the market (S&amp;P 500) on both the 5d and 20d windows — "
                    "Tier 3 signal active (sticky: releases only after 5 recovery sessions)", behind,
                    "figures of that day.")
        if m.id == "t2_eps_revisions" and m.up:
            week = {stock: r.scores_week.get(stock, (0.0, 0.0))[0] for stock in r.scores}
            cuts = [f"<strong>{escape(stock)}</strong>: 30d bearish={signed(month, 1, '')} / "
                    f"7d bearish={signed(week[stock], 1, '')}" for stock, (month, _) in r.scores.items()
                    if month < -ON or week[stock] < -EARLY]
            if m.after == FIRED:
                return (look.ALERT, "🚨 EPS REVISIONS FIRED",
                        f"Canonical Tier 2 signal: 30d weighted score &lt; −{ON:g}", cuts, end)
            if min(week.values(), default=0) < -EARLY:
                return (look.WARNING, "⚠️ EPS REVISIONS EARLY WARNING",
                        f"7d weighted score &lt; −{EARLY:g} — approaching trigger", cuts, end)
        return None

    # -- executive summary ---------------------------------------------------

    def summary(self) -> str:
        r = self.r
        before = (f", last report Phase {r.phase_before}" if r.phase != r.phase_before else
                  f" since {day_text(r.phase_since, weekday=False)}" if r.phase_since else "")
        line = (f"<div class='exec-line'><strong>We are currently in Phase <span class='phase-tag'>{r.phase}"
                f"</span> ({PHASES[r.phase - 1]}{before}).</strong> "
                f"{' | '.join(self._tier(t) for t in TIER_LABELS)}.</div>")
        return (f"<div class='exec-summary'><h2>Executive summary</h2>{line}{self._triggers()}"
                f"{self._cases()}{self._brief()}</div>")

    def _tier(self, tier: int) -> str:
        now, before = self.r.tier_count(tier), self.r.tier_count(tier, True)

        def text(count: tuple[int, int, int], word: str = "") -> str:
            return f"{count[0]}/{count[2]}{word}" + (f" ({count[1]} partial)" if count[1] else "")
        return f"T{tier}: {text(now, ' fired')}" + (f", was {text(before)}" if now != before else "")

    def _triggers(self) -> str:
        """Every change of the week in the colour of its new status."""
        r, out = self.r, []
        for m in r.last_moves:
            words = self.w.moves.get(m.id) or Said(m.reason)
            numbers = list(dict.fromkeys(m.news + words.news))
            links = "; ".join(self._link(n, " style='color:inherit;text-decoration:underline'") for n in numbers)
            back = f" <strong>Stepped back because:</strong> {_sentence(m.reversal)}" if m.reversal and not m.up else ""
            out.append(trigger(look.PROGRESS if self._progress(m) else look.TRIGGER[m.after],
                               "INDICATOR CHANGED STATUS — WATCH ONLY" if m.id in WATCH_ONLY else
                               f"NEW TRIGGER EVENT — TIER {TIER[m.id]}",
                               f"<strong>{escape(TITLE[m.id])}</strong> — {m.before} → {m.after}. "
                               f"{_sentence(words.text)}{f' ({links})' if links else ''}{back}"))
        if not out:
            out.append("<div class='exec-line' style='color:#5F5E5A'><em>No new trigger events this week.</em> "
                       f"{escape(_last_change(r))}</div>")
        undone = [m for m in r.moves if m.undone]
        for signal_id in dict.fromkeys(m.id for m in undone):
            steps = [m for m in undone if m.id == signal_id]
            path = "; ".join(f"{day_text(m.day)} {m.before} → {m.after}" for m in steps)
            out.append(f"<div class='exec-line'><strong>Changed and changed back:</strong> "
                       f"{escape(NAME[signal_id])}: {path}. {_sentence(steps[-1].reason)}</div>")
        return "".join(out)

    def _cases(self) -> str:
        r, out = self.r, []
        cases = {s.case: s for s in r.scenarios}
        base, fall = cases["base"], (self.main.close / r.high - 1) * 100
        if r.phase < 5 and r.alarm_level >= 2:
            out.append("<div class='exec-line' style='margin-top:14px;padding:8px 12px;background:#F6E0E0;"
                       "border-left:4px solid #7A1212;color:#5A0E0E'><strong>TAPE STATE: POST-PEAK (Circuit "
                       f"Breaker L{r.alarm_level}).</strong> The highest close, {money(r.high)} on "
                       f"{day_text(r.high_day, weekday=False)}, is behind us; drawdown {signed(fall)}. The "
                       "scenarios below show how low the price may go from here.</div>")
        out.append("<div class='exec-line' style='margin-top:14px'>Based on latest information, our <strong>base "
                   f"case (prob {base.chance}%)</strong> {self._when(base)} {self._depth(base)}</div>")
        out.append("<div class='exec-line'>" + "".join(self._chip(cases[c]) for c in ("bear", "base", "bull"))
                   + "</div>")
        turn = "trough" if r.phase >= 5 else "peak"
        lows = ", ".join(f"{c} {signed(cases[c].from_high)} ({money(round(cases[c].level, -3))})"
                         for c in ("bear", "base", "bull"))
        when = ", ".join(f"{c} {self._window(cases[c])}" for c in ("bear", "base", "bull"))
        passed = (" “Low already passed” means the price is below that level, so this case no longer says how "
                  "far it can fall." if any(s.from_here >= 0 for s in r.scenarios) else "")
        out.append(f"<div class='exec-line' style='font-size:12px;color:#5F5E5A'>Scenario anchor: SK Hynix "
                   f"{money(self.main.close)} vs cycle peak {money(r.high)} (<strong>{signed(fall, 0)}</strong> from "
                   f"peak already). Lows measured from the peak: {lows}. Time of the {turn}: {when}.{passed}</div>")
        if self.w.chance_reason:
            out.append(f"<div class='exec-line'><strong>Why these chances:</strong> {escape(self.w.chance_reason)}</div>")
        return "".join(out)

    def _when(self, s: Scenario) -> str:
        """When the turn comes. Counted from the window's own dates, so the two cannot disagree."""
        turn, day = "trough" if self.r.phase >= 5 else "peak", self.r.period.end
        months, (first, last) = months_away(s.window, day), s.window
        if window_over(s.window, day):
            return f"places the {turn} of the cycle in <strong>{_window(s.window)}</strong>, so it is behind us."
        between = (f"placing it in <strong>{escape(first)}</strong>" if first == last or not last else
                   f"placing it between <strong>{escape(first)}</strong> and <strong>{escape(last)}</strong>")
        if months is None:
            return f"estimates the {turn} for <strong>{_window(s.window)}</strong>."
        return (f"estimates the {turn} is <strong>{months} month{'' if months == 1 else 's'} away</strong>, "
                f"{between}.")

    def _depth(self, s: Scenario) -> str:
        level = money(round(s.level, -3))
        if s.from_here >= 0:
            return (f"SK Hynix is already below the low this case expects, <strong>{level}</strong>.")
        return f"On our base case the downside to trough is estimated at <strong>{signed(s.from_here)}</strong> ({level})."

    def _chip(self, s: Scenario) -> str:
        turn, day = "trough" if self.r.phase >= 5 else "peak", self.r.period.end
        months = months_away(s.window, day)
        when = (f"{turn} {_window(s.window)}" if months is None or window_over(s.window, day)
                else f"{turn} in {months}mo")
        was = f", was {s.chance_before}%" if s.chance_before not in (None, s.chance) else ""
        low = "low already passed" if s.from_here >= 0 else f"downside {signed(s.from_here, 0)}"
        return (f"<span class='case-block case-{s.case}'>{s.case.title()} case ({s.chance}%{was}): "
                f"{when}, {low}</span>")

    def _window(self, s: Scenario) -> str:
        was = f" (was {_window(s.window_before)})" if s.window_before and s.window_before != s.window else ""
        return _window(s.window) + was

    def _brief(self) -> str:
        """One paragraph, as in the daily email, with links to the sections below."""
        kind = " class='anchor-link'"
        parts = [f"<strong>{escape(self.w.headline)}</strong>"]
        for said in (*self.w.changed, *self.w.matters, *self.w.same):
            place = self._place(said)
            links = [self._link(n, kind) for n in said.news]
            links.append(f"<a href='#section-{place}'{kind}>§{place}</a>")
            parts.append(f"{escape(said.text)} <span class='g'>({'; '.join(links)})</span>")
        return f"<div class='exec-brief'>{' '.join(parts)}</div>"

    def _place(self, said: Said) -> str:
        text = said.text.lower()
        about = [i for i, entry in CATALOG.items() if entry.name.lower() in text or entry.short.lower() in text]
        if about:
            return "4" if about[0] in DEEP else "3"
        if said.news:
            return "5"
        for words, place in ((("target", "broker", "analyst"), "5b"), (("spot price", "contract price"), "4"),
                             (("signal", "tier "), "3"),
                             (("phase", "alarm", "chance", "scenario", "case", "low"), "2")):
            if any(w in text for w in words):
                return place
        return "1"

    # -- 1 performance -------------------------------------------------------

    def performance(self) -> str:
        r = self.r
        rows = [self._price(p) for p in r.prices[:STOCKS]]
        if r.prices[STOCKS:]:
            rows += [group("Indices and funds", 7, 1)] + [self._price(p) for p in r.prices[STOCKS:]]
        head = "".join(f"<th>{name}</th>" for name, _ in SPANS)
        out = ["<h2 id='section-1'>1. Performance overview</h2>",
               f"<table class='tg'><thead><tr><th style='width:26%'>Ticker</th><th class='wide'>Last</th>{head}</tr>"
               f"</thead><tbody>{''.join(rows)}</tbody></table>"]
        extra = []
        if r.swing:
            (first, start), (last, stop) = r.swing
            extra.append(f"<strong>SK Hynix within the week:</strong> {money(start)} on {day_text(first)}, "
                         f"{money(stop)} on {day_text(last)}, {_change((stop / start - 1) * 100)}.")
        by_day: dict[date, list[dict]] = {}
        for move in r.big_days:
            by_day.setdefault(move["day"], []).append(move)
        if by_day:
            extra.append("<strong>Largest single days (4% or more):</strong><br/>" + "<br/>".join(
                f"{day_text(day)}: " + ", ".join(f"{escape(m['name'])} {_change(m['pct'], 1)}" for m in by_day[day])
                for day in sorted(by_day)))
        if extra:
            out.append(f"<div class='big-movers'>{'<br/>'.join(extra)}</div>")
        return "".join(out)

    def _price(self, p: Price) -> str:
        last = escape(p.note or "—") if p.close is None else _last(p)
        return (f"<tr><td><strong>{escape(p.name)}</strong><br/><span class='g'>{escape(p.ticker)}</span>"
                f"<div class='ph g'>{last}</div></td><td class='wide n'>{last}</td>"
                + "".join(f"<td class='n nb'>{_tight(getattr(p, key))}</td>" for _, key in SPANS) + "</tr>")

    # -- 2 cycle -------------------------------------------------------------

    def cycle(self) -> str:
        r = self.r
        peak = "the peak the base case expects" if r.peak_ahead else "the highest close"
        out = ["<h2 id='section-2'>2. Where we stand in the cycle</h2>",
               "<p class='nt'>SK Hynix mapped against the universal 5-phase memory-supercycle framework. Phases 1 to 4 "
               f"share the time from the low of the cycle to {peak}, where Phase 5 begins. The bars mark how low each "
               f"scenario expects the price to go{', and when' if r.phase >= 5 else ''}. The boxes below list the fired "
               "signals and those not yet fired.</p>",
               self._image("cycle", "SK Hynix price in the five phases of the cycle, with the expected low of each case",
                           " class='chart' width='880'"), self._boxes()]
        near = [f"<strong>{escape(NAME[s.id])}:</strong> {_sentence(s.near)}" for s in r.signals if s.near]
        for head, lines in (("Closest to a change", near), ("Distance to the next step", map(escape, r.distances))):
            lines = list(lines)
            if lines:
                out.append(f"<div class='market-summary'><strong>{head}</strong><br/>{'<br/>'.join(lines)}</div>")
        return "".join(out)

    def _boxes(self) -> str:
        counted = [s for s in self.r.signals if s.counted]
        cells = []
        for head, tiers, ink, back in (*BOXES, ("Not yet fired", (1, 2, 3, 4), "#534AB7", "#F0EEF7")):
            own = [s for s in counted if s.tier in tiers]
            shown = [s for s in own if (s.status == NOT_FIRED) == (head == "Not yet fired")]
            names = "<br/>".join("• " + escape(LABEL[s.id]) + (" (partial)" if s.status == PARTIAL else "")
                                 for s in shown) or "none"
            cells.append(f"<td class='bx' style='background:{back}'><strong style='color:{ink}'>{head} "
                         f"({len(shown)}/{len(own)})</strong><br/>{names}</td>")
        return f"<table class='st'><tbody><tr>{''.join(cells)}</tr></tbody></table>"

    def _image(self, name: str, text: str, kind: str = "") -> str:
        if name not in self.images:
            return ""
        kind = kind or (" style='width:100%;box-sizing:border-box;height:auto;display:block;border:1px solid #e0ddd4;"
                        "border-radius:4px'")
        return f"<img src='{self.images[name]}' alt='{escape(text, quote=True)}'{kind}/>"

    # -- 3 tiers -------------------------------------------------------------

    def tiers(self) -> str:
        out = ["<h2 id='section-3'>3. Tier indicators — weekly status</h2>"]
        columns = [("Indicator", 16), ("What we're looking for", 22), ("Status", 10), ("Where we stand", 27),
                   ("Latest developments", 25)]
        for tier, name in TIER_LABELS.items():
            rows = [self._row(s, columns) for s in self.r.signals if s.tier == tier and s.counted]
            out.append(f"<h3 style='background:{TIER_COLORS[tier]};padding:6px 10px;border-radius:3px'>{name}</h3>"
                       + table(columns, rows, "st ic"))
        return "".join(out)

    def _row(self, s: Signal, columns: list[tuple[str, int]]) -> str:
        entry, card = CATALOG[s.id], self.w.cards.get(s.id) or Card(Said(""), Said(""))
        since = f"<span class='g'>since {day_text(s.since, weekday=False)}</span>" if s.since else ""
        steps = [m for m in self.r.last_moves if m.id == s.id]
        changed = "".join(f"<div class='g' style='margin-top:6px'><strong>CHANGED:</strong> {m.before} → {m.after} "
                          f"on {day_text(m.day)}.</div>" for m in steps)
        stand = [self._gaps() if s.id == "t3_relative_strength" else _sentence(s.reading), escape(card.stand.text)]
        if s.id in DEEP:
            stand[1] = ("" if stand[0] else stand[1] + " ") + "<a href='#section-4' class='anchor-link'>More in §4</a>"
        status = badge(s.status) + (f"<br/>{since}" if since else "") + changed
        week, links = self._latest(s, card, 3)
        if s.id in DEEP and not self.repeat:
            week, links = week or "See §4.", ""
        cells = [("", f"<strong>{escape(TITLE[s.id])}</strong><br/><span class='g'>{escape(entry.name)}</span>"
                      f"<div class='ph'>{badge(s.status)} {since}{changed}</div>"),
                 ("", label(columns[1][0]) + escape(CATALOG[s.id].rule)), (" class='wide'", status),
                 ("", label(columns[3][0]) + ("<br/>".join(x for x in stand if x) or "Nothing new on record.")),
                 ("", label(columns[4][0]) + week + links)]
        return "<tr>" + "".join(f"<td{kind}>{c}</td>" for kind, c in cells) + "</tr>"

    def _latest(self, s: Signal, card: Card, most: int) -> tuple[str, str]:
        """What the week brought, and its links. Without a sentence the titles speak for themselves."""
        own = card.week.news + card.stand.news
        links = self._titles(own or [n.number for n in self.r.news if s.id in n.signals], most if own else self.links)
        return escape(card.week.text) or ("" if links else "No news this week."), links

    def _gaps(self) -> str:
        """The four figures of the daily email, coloured by the limits of the signal."""
        out = []
        for stock, gaps in self.r.gaps.items():
            for days, gap in zip((5, 20), gaps):
                like = (None if gap is None else FIRED if gap <= STRENGTH["red"] else
                        PARTIAL if gap <= STRENGTH["yellow"] else NOT_FIRED)
                back = look.STATUS_COLORS.get(like, "#888888")
                shown = "(not computed)" if gap is None else signed(gap, 2, "pp")
                out.append(f"<span style='display:inline-block;background:{back};color:"
                           f"{'#fff' if like == FIRED else '#1a1a1a'};padding:2px 8px;border-radius:3px;font-weight:600;"
                           f"margin:0 6px 3px 0'>{escape(stock)} {days}d vs S&amp;P 500: {shown}</span>")
        return "".join(out) + ("<br/><span class='g'>Thresholds: red ≤ −10pp (Fired) | yellow ≤ −5pp (Partially "
                               "fired) | green &gt; −5pp (Not fired)</span>" if out else "")

    # -- 4 deep dives --------------------------------------------------------

    def deep_dives(self) -> str:
        out = ["<h2 id='section-4'>4. Top 8 indicators — deep dive</h2>"]
        extra = {"t1_spot_decline": self._dram, CAPTIVE: self._captive, RIVALS: self._rivals, LISTING: self._listing}
        none = ("", "")
        for signal_id in DEEP:
            s = self.r.signal(signal_id)
            card = self.w.cards.get(signal_id) or Card(Said(""), Said(""))
            since = f" since {day_text(s.since, weekday=False)}" if s.since else ""
            place = "" if s.counted else " · watched, not counted in the tiers"
            figures, below = extra.get(signal_id, lambda: none)()
            stand = " ".join(x for x in (_sentence(s.reading), escape(card.stand.text)) if x)
            stand = "<br/>".join(x for x in (stand, figures) if x) or "Nothing new on record."
            week, links = self._latest(s, card, 5)
            if signal_id == CAPTIVE:
                week = " ".join(x for x in (week, self._sanity()) if x)
            out.append(
                f"<h3>{escape(TITLE[signal_id])} &nbsp;{badge(s.status)}</h3>"
                f"<div class='g'>{escape(CATALOG[signal_id].name)} · {s.status}{since}{place}</div>"
                f"<p class='p'><strong>What we're looking for:</strong> {escape(CATALOG[signal_id].rule)}</p>"
                f"<p class='p'><strong>Where we stand:</strong> {stand}</p>"
                f"<p class='p'><strong>Latest developments:</strong> {week or 'See the links.'}</p>{links}{below}")
        return "".join(out)

    # What a card adds: figures for "where we stand", and what stands below the text.

    def _dram(self) -> tuple[str, str]:
        d = self.r.dram
        rows = [("DDR5 16Gb spot", money(d.spot, "$"), money(d.spot_before, "$"),
                 _change((d.spot / d.spot_before - 1) * 100)),
                ("Weekly average, from its 12-week high", signed(d.fall), signed(d.fall_before), ""),
                ("Contract growth per quarter (estimate)", signed(d.growth), signed(d.growth_before), "")]
        body = [f"<tr><td>{name}</td>" + "".join(f"<td class='n'>{v}</td>" for v in values) + "</tr>"
                for name, *values in rows]
        return "", (
            "<div class='card'><div style='font-size:13px;font-weight:700;color:#534AB7'>Cycle matrix snapshot "
            f"&nbsp;{badge(self.r.signal('t1_spot_decline').status)}</div>"
            + table([("", 46), ("Now", 18), ("Last report", 18), ("Change", 18)], body, "tg")
            + f"<div class='g'>The contract figure rests on {escape(d.contract_source)}, {d.contract_age_days} days "
              f"old. {escape(d.note)}</div>"
            + self._pictures(40, "matrix", "Cycle matrix with the position now and at the last report",
                             self._image("spot", "DDR5 spot price and the estimate of contract growth over time"))
            + "</div>")

    def _pictures(self, width: int, name: str, text: str, second: str) -> str:
        """Two things side by side, one below the other on a phone."""
        return (f"<table><tbody><tr><td class='pic' style='width:{width}%'>{self._image(name, text)}</td>"
                f"<td class='pic' style='width:{100 - width}%'>{second}</td></tr></tbody></table>")

    def _captive(self) -> tuple[str, str]:
        c = self.r.captive
        if c is None:
            return "", ""
        before = f" (last report {c.before})" if c.before is not None else ""
        source = f" ({escape(c.model)})" if c.model else ""
        lines = [f"<strong>COMPUTED METRICS:</strong> Position score <strong>{c.score}/100</strong>{before}, "
                 f"market-deployed cell {_cell(c.cell)}. Frontier KV efficiency <strong>{number(c.memory, 1)} GB per 1M "
                 f"tokens</strong>{source}, operative context <strong>~{_tokens(c.context)} tokens</strong>."]
        if c.needed and c.cell[0] > c.needed[0]:
            ahead = c.cell[0] - c.needed[0]
            lines.append(f"Anticipation gap <strong>+{ahead} Y-band{'s' if ahead > 1 else ''}</strong>: the market buys "
                         f"ahead of what the AI models in use need, {_cell(c.needed)}.")
        if c.volume:
            growth = f" ({signed(c.growth, 0)} YoY)" if c.growth is not None else ""
            lines.append(f"Volume layer: enterprise AI run-rate <strong>${number(c.volume)}B</strong> a year{growth}, "
                         f"HBM bit demand index <strong>{number(c.demand)}</strong>.")
        return " ".join(lines) + self._context(), self._pictures(
            50, "captive", "Matrix of memory need per token and length of context", self._image(
                "spectrum", f"SK Hynix HBM captive-ratio spectrum: {c.score} of 100, {_zone(c.score)}"))

    def _context(self) -> str:
        """Where the length of context comes from and when it changes the cell."""
        c = self.r.captive
        if not (c.context_before and c.context_since):
            return ""
        days, now, before = (self.r.period.end - c.context_since).days, _band(c.context), _band(c.context_before)
        limit = (f" At about {_tokens(CONTEXT_BANDS[now]['max_tok'])} the cell moves from C{now + 1} to C{now + 2}."
                 if now + 1 < len(CONTEXT_BANDS) else "")
        return (f"<br/><strong>Operative context trend:</strong> over the last {'quarter' if days >= 60 else f'{days} days'} "
                f"operative context has moved <strong>{signed((c.context / c.context_before - 1) * 100, 0)}</strong> "
                f"({_tokens(c.context_before)} C{before + 1} → {_tokens(c.context)} C{now + 1}).{limit}")

    def _sanity(self) -> str:
        """Two signs that speak for or against the pull to HBM. The daily email names a third one, the number of
        news items about other chips, but nothing counts them there: it always shows 0."""
        c = self.r.captive
        if c is None or not (c.others and c.trend):
            return ""
        small = all(share.startswith("<") for _, share in c.others)
        chips = ", ".join(f"{name} {share}" for name, share in c.others)
        signs = [(small, f"chips that work without it have {'almost no' if small else 'gained a'} share of AI "
                         f"computing ({chips})"), (c.trend == "rising", f"DRAM prices of the last 90 days are {c.trend}")]
        yes = sum(ok for ok, _ in signs)
        return escape(f"Sanity check: {yes} of 2 signs back{'s' if yes == 1 else ''} the pull to HBM. "
                      + " ".join(f"{'Yes' if ok else 'No'}: {text}." for ok, text in signs))

    def _rivals(self) -> tuple[str, str]:
        parts = self.r.rivals
        if not parts:
            return "", ""
        total = sum(p.share or 0 for p in parts)
        on, partly = (sum(p.status == status for p in parts) for status in (FIRED, PARTIAL))
        return _parts(parts, f"Cumulative EPS impact across all four parts <strong>~{number(total, 1)}%</strong>; {on} of "
                             f"{len(parts)} fired, {partly} partially fired. One part fires above 20% EPS impact and "
                             "partially above 5%."), ""

    def _listing(self) -> tuple[str, str]:
        parts, rule = self.r.listing, "The worst part counts, and a listing at the peak of the cycle counts as fired."
        if self.r.signal(LISTING).status == FIRED and all(p.status != FIRED for p in parts):
            rule = ("<strong>⚠️ PEAK-COINCIDENCE ESCALATION ACTIVE</strong> — the listing landed at the peak of the cycle and "
                    "counts as Fired, whatever its parts say.")
        return _parts(parts, rule), ""

    # -- 5 news --------------------------------------------------------------

    def themes(self) -> str:
        out = ["<h2 id='section-5'>5. Latest news from the memory & semi market</h2>".replace("& ", "&amp; ")]
        for theme in self.w.themes:
            out.append(f"<h3>{escape(theme.title)}</h3>")
            for said in theme.items:
                first, *more = said.news or [None]
                links = self._link(first, titled=True) if first else ""
                more = "; ".join(self._link(n) for n in more)
                ids = dict.fromkeys(i for n in said.news for i in self.news[n].signals)
                touches = f"<div class='g'>Signals: {escape(' · '.join(LABEL[i] for i in list(ids)[:3]))}</div>" if ids else ""
                out.append(f"<div class='news-item'>{links}<div class='why-matters'>{escape(said.text)}"
                           f"{f' ({more})' if more else ''}</div>{touches}</div>")
        if not self.w.themes:
            out.append("<p style='color:#888'>No major news items selected for this week.</p>")
        return "".join(out)

    # -- 5b analysts ---------------------------------------------------------

    def revisions(self) -> str:
        r = self.r
        out = ["<h2 id='section-5b'>5b. EPS Revisions Watch — weighted scoring</h2>",
               "<p class='nt'>Each broker action is scored by direction × "
               "magnitude × authority tier (A=3×, B=2×, C=1×) and counts once. The trigger fires on "
               f"<strong>bearish only</strong>: Fired above {ON:.0f} points in 30 days for one stock, early warning "
               f"above {EARLY:.0f} points in 7 days. <strong>Tier A</strong>: Mirae Asset, Goldman, Morgan Stanley, "
               "JPMorgan, Mizuho. <strong>Tier B</strong>: Samsung Securities, NH, KIS, Bernstein, Susquehanna, "
               "BofA, Citi, UBS. <strong>Tier C</strong>: all others.</p>"]
        if self.w.analysts:
            out.append(f"<p class='p'>{escape(self.w.analysts)}</p>")
        rows = [self._score(stock, *points) for stock, points in r.scores.items()]
        if rows:
            out.append(table([("Ticker", 12), ("Status", 13), ("7d bearish", 11), ("30d bearish", 12),
                              ("30d bullish", 11), ("30d net", 9), ("Top impact actions (30d)", 32)], rows))
        moves = sorted(r.analysts, key=lambda a: -abs(a.points))
        if moves:
            out.append("<h3 style='margin-top:18px'>New broker actions this week</h3>" + table(
                [("Broker", 17), ("Tier", 7), ("Ticker", 11), ("Action", 21), ("PT change", 20), ("FY27 EPS", 9),
                 ("Score", 8), ("Date", 7)], [_action(a) for a in moves[:MOVES]]))
            more = [f"{len(moves) - MOVES} further actions with less weight."] if len(moves) > MOVES else []
            if r.target_changes:
                more.append(f"Price targets: {r.target_changes}.")
            if more:
                out.append(f"<p class='g'>{escape(' '.join(more))}</p>")
        else:
            out.append("<p class='p'>No new broker actions this week.</p>")
        return "".join(out)

    def _score(self, stock: str, cuts: float, raises: float) -> str:
        r = self.r
        week, before = r.scores_week.get(stock), r.scores_before.get(stock)
        status, tint = (("FIRED", "#FCEBEB") if cuts < -ON else
                        ("EARLY WARNING", "#FAEEDA") if week and week[0] < -EARLY else ("Not fired", "#ffffff"))
        was = (f"<br/><span class='g'>last report {signed(before[0], 1, '')}</span>"
               if before and round(before[0], 1) != round(cuts, 1) else "")
        top = "".join(f"<div style='font-size:11px;margin-bottom:3px'><strong>{escape(a.broker)}</strong> <span "
                      f"class='g'>(Tier {escape(a.grade or 'C')}, {day_text(a.day, weekday=False)})</span> "
                      f"score={signed(a.points, 1, '')} {_target(a) or escape(a.label)}"
                      f"{f', FY27 EPS {signed(a.estimate, 0)}' if a.estimate else ''}</div>"
                      for a in r.largest if a.stock == stock) or "<span class='g'>No actions</span>"
        cells = [(" in", "", f"<strong>{escape(stock)}</strong>"),
                 (" in br", f"background:{tint};font-weight:600;font-size:11px", status),
                 (" in", "color:#A32D2D", label("7d bearish") + (signed(week[0], 1, "") if week else "—")),
                 (" in", "color:#A32D2D;font-weight:600", label("30d bearish") + signed(cuts, 1, "") + was),
                 (" in", "color:#1D6F3D", label("30d bullish") + signed(raises, 1, "")),
                 (" in", "", label("30d net") + signed(cuts + raises, 1, "")),
                 ("", "", label("Top impact actions (30d)") + top)]
        return "<tr>" + "".join(f"<td class='n{kind}' style='{style}'>{cell}</td>" for kind, style, cell in cells) + "</tr>"

    # -- 6 calendar ----------------------------------------------------------

    def calendar(self) -> str:
        r = self.r
        out = ["<h2 id='section-6'>6. Calendar of events — next 90 days</h2>",
               "<p class='nt'>Earnings dates, TrendForce's monthly prices, Korean exports, conferences and macro events. Each "
               "entry shows why it matters and which signal it informs. “About” marks a date that is not confirmed yet.</p>"]
        if self.w.next:
            out.append("<div class='market-summary'><strong>What to watch</strong><br/>"
                       + "<br/>".join(self.said(s) for s in self.w.next) + "</div>")
        rows, start = [], 0
        for days, name in AHEAD:
            own = [e for e in r.events if start <= max(0, (e.day - r.period.end).days) <= days]
            start = days + 1
            if own:
                rows += [group(name, 6)] + [self._event(e) for e in own]
        out.append(table([("Date", 14), ("In", 7), ("Category", 13), ("Event", 27), ("Why it matters", 25),
                          ("Signal", 14)], rows) if rows else
                   "<p style='color:#888;font-size:12px'>No major events in the next 90 days.</p>")
        return "".join(out)

    def _event(self, e: Event) -> str:
        day = f"{'' if e.exact else 'about '}{e.day.day} {e.day:%b}{f' ({e.day:%a})' if e.exact else ''}"
        tint = _CATEGORY_TINTS.get(e.kind, "#ffffff")
        signals = " · ".join(LABEL[i] for i in e.signals)
        return (f"<tr><td class='in n'>{day}</td><td class='in n g'>+{(e.day - self.r.period.end).days}d</td>"
                f"<td class='in g' style='background:{tint}'>{escape(e.kind)}</td><td><strong>{escape(e.title)}</strong>"
                f"</td><td class='g'>{escape(e.why)}</td><td class='g' style='color:#534AB7'>{escape(signals)}</td></tr>")

    # -- 7 sources -----------------------------------------------------------

    def sources(self) -> str:
        r = self.r
        out = ["<h2 id='section-7'>7. Data source assessment</h2>"]
        listed = [s for s in r.sources if s.health == "fail" or s.health == "warn" and self.empty]
        if r.sources:
            out.append("<p class='nt'>Per-source diagnostics for this run. " + " ".join(
                f"<strong>{kind.upper()}</strong> = {meaning}." for kind, meaning in MEANINGS.items()
                if kind != "skipped" or any(s.health == kind for s in r.sources)) + (
                    f" Only sources that failed{' or came back empty' if self.empty else ''} are listed." if listed else "")
                       + "</p>")
            pills = "".join(f"<span class='validation-pill validation-{kind}'>{kind.upper()} {n}</span>" for kind, n in
                            ((k, sum(s.health == k for s in r.sources)) for k in HEALTH)
                            if n or kind in ("ok", "warn", "fail"))
            out.append(f"<div class='validation-summary'><strong>{len(r.sources)} sources queried for this report · "
                       f"</strong>{pills}</div>")
        rows, last, kinds = [], None, [*KINDS, *(s.kind for s in r.sources)]
        for s in sorted(listed, key=lambda s: (kinds.index(s.kind), s.health == "warn", s.name)):
            if s.kind != last:
                rows.append(group(_SOURCE_TYPE_LABELS.get(s.kind, s.kind), 5))
                last = s.kind
            kind = "error" if s.health == "fail" else "detail"
            rows.append(f"<tr class='source-row-{s.health}'><td class='in'><strong>{escape(s.name)}</strong></td><td class='in'>"
                        f"<span class='source-status-badge validation-{s.health}'>{s.health.upper()}</span></td>"
                        f"<td class='wide n'>{s.items}</td><td class='wide n g'>{_latency(s.milliseconds)}</td>"
                        f"<td class='source-{kind}{'' if s.detail else ' wide'}'>{escape(s.detail[:DETAIL])}</td></tr>")
        if rows:
            out.append(table([("Source", 34), ("Status", 11), ("Items", 9), ("Latency", 12), ("Detail / error", 34)], rows))
        lines = list(r.health)
        if not lines and not r.down and not rows:
            lines = ["All sources answered."]
        if r.cost_usd is not None:
            month = f" · weekly reports of the last 30 days ${r.cost_month:.2f}" if r.cost_month else ""
            lines.append(f"AI cost: this report ${r.cost_usd:.2f}{month}.")
        return "".join(out) + "".join(f"<p class='p'>{escape(line)}</p>" for line in lines)

    def footer(self) -> str:
        return ("<div class='footer'>Generated by the Memory Cycle Brief pipeline, weekly edition. Not investment advice. "
                "Data sources: Yahoo Finance, TrendForce, Korean financial press, SEC EDGAR, Google News. Indicator "
                "framework per the Memory Supercycle Analysis (May 2026).</div>")


# ---------------------------------------------------------------- small pieces

def _sentence(text: str) -> str:
    text = text.strip()
    return escape(text if not text or text[-1] in ".!?" else f"{text}.")


def _change(value: Optional[float], digits: int = 2) -> str:
    """A change in percent, green or red as in the daily email."""
    if value is None:
        return "<span class='perf-flat'>n/a</span>"
    kind = "flat" if abs(value) <= 0.05 else "pos" if value > 0 else "neg"
    return f"<span class='perf-{kind}'>{signed(value, digits)}</span>"


def _tight(value: Optional[float]) -> str:
    """A change in the price table. From 100% up a phone shows one decimal, or two such figures would touch."""
    if value is None or abs(value) < 99.995:
        return _change(value)
    return (f"<span class='perf-{'pos' if value > 0 else 'neg'}'><span class='wide'>{signed(value, 2)}</span>"
            f"<span class='ph'>{signed(value)}</span></span>")


def _last(p: Price) -> str:
    return number(p.close, 0 if p.currency == "₩" else 2) + {"₩": " KRW", "$": " USD"}.get(p.currency, "")


def _window(window: tuple[str, str]) -> str:
    start, end = window
    if start == end or not end:
        return escape(start)
    a, b = start.split(), end.split()
    if len(a) == 2 and len(b) == 2 and a[1] == b[1]:
        return escape(f"{a[0]}–{b[0]} {b[1]}")
    return escape(f"{start} – {end}")


def _last_change(report: Report) -> str:
    known = [s for s in report.signals if s.since]
    if not known:
        return ""
    last = max(known, key=lambda s: s.since)
    return f"The last change was on {day_text(last.since)}: {NAME[last.id]} moved to “{last.status}”."


def _parts(parts: list[Part], total: str) -> str:
    """The parts of a composite signal. Their statuses stand in the text, like in the other cards, without badges."""
    if not parts:
        return ""
    lines = [f"<strong>COMPUTED METRICS:</strong> {total} Sub-indicators:"]
    for p in parts:
        share = f" (~{number(p.share, 1)}% EPS impact)" if p.share is not None else ""
        lines.append(f"<strong>{escape(p.key)} {escape(p.name)}</strong> — {escape(p.status)}{share}"
                     f"{f': {escape(p.fact)}' if p.fact else ''}.")
    return "<br/>".join(lines)


def _cell(cell: tuple[int, int]) -> str:
    return f"R{cell[0]}/C{cell[1]} ({lookup_zone(cell[0] - 1, cell[1] - 1)})"


def _band(tokens: int) -> int:
    """The column of the matrix, from 0."""
    return max(n for n, band in enumerate(CONTEXT_BANDS) if tokens >= band["min_tok"])


def _tokens(count: int) -> str:
    return f"{count / 1000:.0f}K" if count < 1_000_000 else f"{count / 1e6:.0f}M"


def _zone(score: int) -> str:
    """The field of the spectrum in words, for readers who see no pictures."""
    _, _, kind, _, moat, _ = next(zone for zone in SPECTRUM if score >= zone[0])
    return f"{kind}, {moat.lower()}"


def _target(a: Analyst) -> str:
    """The price target before and after, if the broker named one."""
    if a.before and a.after and a.before != a.after:
        return (f"{short_money(a.before, a.currency)} → {short_money(a.after, a.currency)} "
                f"({signed((a.after / a.before - 1) * 100, 0)})")
    return short_money(a.after, a.currency) if a.after else ""


def _action(a: Analyst) -> str:
    """One broker action. On a phone the missing estimate is left out."""
    color = "#A32D2D" if a.points < -3 else "#1D6F3D" if a.points > 3 else "#5F5E5A"
    cells = [("in", f"<strong>{escape(a.broker)}</strong>"), ("in", f"{inline('Tier')}{escape(a.grade or 'C')}"),
             ("in", escape(a.stock)), ("in", escape(a.label) or "—"), ("in n", _target(a) or "—"),
             ("in n" if a.estimate is not None else "wide n",
              inline("FY27 EPS") + signed(a.estimate) if a.estimate is not None else "—"),
             ("in n", f"{inline('Score')}<span style='color:{color};font-weight:600'>{signed(a.points, 1, '')}</span>"),
             ("in n g", day_text(a.day, weekday=False))]
    return "<tr>" + "".join(f"<td class='{kind}'>{cell}</td>" for kind, cell in cells) + "</tr>"


def _latency(milliseconds: int) -> str:
    return f"{milliseconds} ms" if milliseconds else "—"


def page(report: Report, words: Words, images: dict[str, str]) -> str:
    """The whole page. Gmail cuts off what is too long, so what no sentence rests on goes first.

    `images`: where each picture is found, for example "cid:cycle". Pictures do not count as length.
    """
    sent = {name: f"cid:{name}" for name in images}
    for shape in SHAPES:
        if len(Page(report, words, sent, *shape).html().encode()) <= LARGEST:
            break
    return Page(report, words, images, *shape).html()
