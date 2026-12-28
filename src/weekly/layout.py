"""The weekly page: one column, made for a phone, as an email without scripts.

All figures, dates, statuses and links come from the report. The words only add
sentences. Styles are written into each element because mail apps drop style
sheets.
"""
from __future__ import annotations

from datetime import date
from html import escape
from typing import Optional

from src.data.cycle_matrix import MATRIX
from src.weekly.catalog import CATALOG, TIER, TIER_NAMES, WATCH_ONLY
from src.weekly.model import (FIRED, NOT_FIRED, PARTIAL, Event, Move, Price, Report,
                              Scenario, Signal)
from src.weekly.words import Said, Words

PURPLE, INK, GREY, LINE, PAPER = "#534AB7", "#2c2c2a", "#6b6a66", "#e3e1d9", "#fafaf7"
UP, DOWN = "#0F6E56", "#A32D2D"
CHIP = {FIRED: ("#B91C1C", "#ffffff"), PARTIAL: ("#FAC775", INK), NOT_FIRED: ("#C0DD97", INK)}
CELL = {FIRED: "#F6CFCF", PARTIAL: "#FAE3BB", NOT_FIRED: "#E4F0D3"}
ALARM_CHIP = (NOT_FIRED, PARTIAL, PARTIAL, FIRED)       # colours of the four alarm levels
CASE_NAMES = {"base": "Base", "bull": "Bull", "bear": "Bear"}
# No quotes in here: styles stand in single quotes, a second one would end them early.
FONT = "-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Helvetica,Arial,sans-serif"
SPOT_LABELS = ("At high", "to −5%", "to −10%", "to −20%", "lower")
SOON = 17               # days: events up to here get a line of their own
LEAD = 6                # rows of the price table that also show the close
CONTRACT_LABELS = ("30%+", "20–30%", "10–20%", "5–10%", "under 5%")


# ---------------------------------------------------------------- small pieces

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


def _color(value: Optional[float]) -> str:
    return GREY if not value else UP if value > 0 else DOWN


def _pct(value: Optional[float], digits: int = 1) -> str:
    return f"<span style='color:{_color(value)};white-space:nowrap'>{signed(value, digits)}</span>"


def _chip(status: str, small: bool = False, like: str = "") -> str:
    back, front = CHIP[like or status]
    return (f"<span style='display:inline-block;background:{back};color:{front};border-radius:10px;"
            f"padding:{'1px 7px' if small else '2px 9px'};font-size:{12 if small else 13}px;"
            f"font-weight:600;white-space:nowrap'>{status}</span>")


def _h2(text: str) -> str:
    return (f"<h2 style='font-size:19px;line-height:1.3;color:{PURPLE};margin:34px 0 10px;"
            f"padding-top:14px;border-top:1px solid {LINE}'>{escape(text)}</h2>")


def _p(content: str, size: int = 16, color: str = INK, margin: str = "0 0 10px") -> str:
    return f"<p style='margin:{margin};font-size:{size}px;color:{color}'>{content}</p>"


def _small(content: str, margin: str = "6px 0 10px") -> str:
    return _p(content, 13, GREY, margin)


def _table(rows: list[list[str]], head: Optional[list[str]] = None, right: int = 99,
           size: int = 15) -> str:
    """Rows of ready HTML. Columns from `right` on are aligned to the right."""
    def line(cells, tag, extra):
        return "<tr>" + "".join(
            f"<{tag} style='padding:7px {0 if n == len(cells) - 1 else 6}px 7px 0;"
            f"text-align:{'right' if n >= right else 'left'};vertical-align:top;"
            f"border-bottom:1px solid {LINE};{extra}'>{cell}</{tag}>"
            for n, cell in enumerate(cells)) + "</tr>"
    top = line(head, "th", f"font-size:12px;color:{GREY};font-weight:600") if head else ""
    return (f"<table role='presentation' width='100%' cellspacing='0' cellpadding='0' "
            f"style='border-collapse:collapse;font-size:{size}px;line-height:1.35;margin:0 0 8px'>"
            f"{top}{''.join(line(r, 'td', '') for r in rows)}</table>")


# ---------------------------------------------------------------------- page

class Page:
    def __init__(self, report: Report, words: Words, images: dict[str, str]):
        self.r, self.w, self.images = report, words, images
        self.news = {n.number: n for n in report.news}

    def html(self) -> str:
        parts = [self.header(), self.brief(), self.scoreboard(), self.moved(), self.prices(),
                 self.dram(), self.cards(), self.themes(), self.analysts(), self.next(),
                 self.health()]
        return (
            "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{escape(title(self.r))}</title></head>"
            f"<body style='margin:0;padding:0;background:{PAPER}'>"
            f"<div style='max-width:640px;margin:0 auto;padding:18px 16px 36px;font-family:{FONT};"
            f"font-size:16px;line-height:1.4;color:{INK}'>{''.join(parts)}</div></body></html>")

    # -- links ---------------------------------------------------------------

    def said(self, said: Said) -> str:
        """A sentence with its dated sources behind it."""
        links = []
        for n in said.news:
            item = self.news[n]
            links.append(f"<a href='{escape(item.url, quote=True)}' style='color:{PURPLE};"
                         f"text-decoration:none;white-space:nowrap'>{escape(item.source)}, "
                         f"{day_text(item.day, weekday=False)}</a>")
        tail = f" <span style='font-size:13px;color:{GREY}'>({'; '.join(links)})</span>" if links else ""
        return escape(said.text) + tail

    def _bullets(self, items: list[Said]) -> str:
        return ("<ul style='margin:0 0 10px;padding-left:20px'>" + "".join(
            f"<li style='margin:0 0 7px'>{self.said(s)}</li>" for s in items) + "</ul>")

    # -- 1 header ------------------------------------------------------------

    def header(self) -> str:
        r, p = self.r, self.r.period
        out = [_p("MEMORY CYCLE WEEKLY", 13, PURPLE, "0 0 2px").replace("<p style='", "<p style='letter-spacing:.08em;font-weight:700;"),
               f"<h1 style='font-size:25px;line-height:1.25;margin:0 0 6px'>Week ending "
               f"{p.end:%A} {p.end.day} {p.end:%B %Y}</h1>"]
        if r.sample:
            out.append(f"<div style='background:#FFF6DC;border:1px solid #EBD48F;border-radius:8px;"
                       f"padding:9px 12px;margin:10px 0;font-size:14px'>{escape(r.sample)}</div>")
        same = p.kr_day == p.us_day
        prices = (f"Prices as of {day_text(p.kr_day)}" if same else
                  f"Prices as of {day_text(p.kr_day)} in Korea and {day_text(p.us_day)} in the US")
        first = f"Since the last report of {day_text(p.after)}"
        lines = [f"{first}. {prices}."] + closed_days(p)
        if p.missed:
            lines.append(f"This report covers {p.missed + 1} weeks, because the one before did not go out.")
        if r.down:
            lines.append(f"<b>Not reachable this week:</b> {escape(', '.join(r.down))}.")
        return "".join(out) + _p(" ".join(lines), 14, GREY)

    # -- 2 brief -------------------------------------------------------------

    def brief(self) -> str:
        out = [_h2("The week in brief"), _p(f"<b>{escape(self.w.headline)}</b>", 18)]
        for label, items in (("What changed", self.w.changed), ("Why it matters", self.w.matters),
                             ("What did not change", self.w.same)):
            if items:
                out.append(_p(f"<b>{label}</b>", margin="12px 0 4px") + self._bullets(items))
        return "".join(out)

    # -- 3 scoreboard --------------------------------------------------------

    def scoreboard(self) -> str:
        r = self.r
        rows = [
            _score("Cycle phase", phase_text(r.phase), phase_text(r.phase_before),
                   f"since {day_text(r.phase_since, weekday=False)}" if r.phase_since else ""),
            _score("Tape alarm", alarm_text(r.alarm_level), alarm_text(r.alarm_before),
                   f"since {day_text(r.alarm_since, weekday=False)}" if r.alarm_since and r.alarm_level else ""),
        ]
        for tier, name in TIER_NAMES.items():
            rows.append(_score(f"Tier {tier}", _tier(r.tier_count(tier)), _tier(r.tier_count(tier, True)), name))
        out = [_h2("Scoreboard"), _table(rows, ["", "Now", "Last report"])]
        out.append(_small("Tiers show how many signals are on, partially fired ones included."))
        out.append(self._scenarios())
        return "".join(out)

    def _scenarios(self) -> str:
        r = self.r
        close = next(p for p in r.prices if p.name == "SK Hynix")
        fall = (close.close / r.high - 1) * 100
        verb = "low" if r.phase >= 5 else "high"
        rows = []
        for s in r.scenarios:
            chance = f"<b>{s.chance}%</b>"
            if s.chance_before is not None and s.chance_before != s.chance:
                chance += f"<br><span style='font-size:12px;color:{GREY}'>was {s.chance_before}%</span>"
            when = _window(s.window)
            if s.window_before and s.window_before != s.window:
                when += f"<br><span style='font-size:12px;color:{GREY}'>was {_window(s.window_before)}</span>"
            rows.append([f"<b>{CASE_NAMES[s.case]}</b>", chance, _low(s), when])
        return (_p("<b>Three scenarios for SK Hynix</b>", margin="18px 0 4px")
                + _table(rows, ["", "Chance", "Expected low", f"Time of the {verb}"])
                + _small(f"Close {money(close.close)}, {signed(fall)} from the high of "
                         f"{money(r.high)} on {day_text(r.high_day, weekday=False)}. "
                         "Lows are fixed distances from that high: base −57.5%, bull −50%, bear −65%."
                         + (" A new high would lift them." if r.phase < 5 else "")
                         + (" “Already passed” means the price is below that level, so this case no "
                            "longer says how far it can fall." if any(s.from_here >= 0 for s in r.scenarios) else ""))
                + (_p(escape(self.w.chance_reason)) if self.w.chance_reason else ""))

    # -- 4 moved -------------------------------------------------------------

    def moved(self) -> str:
        r = self.r
        out = [_h2("Signals that moved")]
        if r.phase != r.phase_before:
            out.append(_change(r.phase > r.phase_before, day_text(r.phase_since), "Cycle phase",
                               phase_text(r.phase_before), phase_text(r.phase), "", escape(r.phase_reason)))
        if r.alarm_level != r.alarm_before:
            out.append(_change(r.alarm_level > r.alarm_before, day_text(r.alarm_since), "Tape alarm", *(
                _chip(alarm_text(a), True, ALARM_CHIP[a]) for a in (r.alarm_before, r.alarm_level)),
                "", escape(r.alarm_reason)))
        for move in r.last_moves:
            out.append(self._move(move))
        undone = [m for m in r.moves if m.undone]
        if undone:
            out.append(_p("<b>Changed and changed back within the week</b>", margin="14px 0 4px"))
            for signal_id in dict.fromkeys(m.id for m in undone):
                steps = [m for m in undone if m.id == signal_id]
                path = "; ".join(f"{day_text(m.day)} {m.before} → {m.after}" for m in steps)
                out.append(_p(f"{escape(CATALOG[signal_id].name)}: {path}. {escape(steps[-1].reason)}", 15))
        if r.quiet:
            out.append(_p("None. " + _last_change(r)))
        near = [s for s in r.signals if s.near]
        if near:
            out.append(_p("<b>Closest to a change</b>", margin="14px 0 4px"))
            out.append("<ul style='margin:0 0 10px;padding-left:20px'>" + "".join(
                f"<li style='margin:0 0 6px'>{escape(s.name)}: {escape(s.near)}</li>" for s in near) + "</ul>")
        return "".join(out)

    def _move(self, m: Move) -> str:
        """The sentence always links to the item that decided the change."""
        words = self.w.moves.get(m.id) or Said(m.reason)
        text = self.said(Said(words.text, list(dict.fromkeys(m.news + words.news))))
        back = (f"<div style='margin-top:5px;font-size:14px;color:{GREY}'><b>Stepped back because:</b> "
                f"{escape(m.reversal)}</div>") if m.reversal and not m.up else ""
        place = f"Tier {TIER[m.id]}" if m.id not in WATCH_ONLY else "Watched, not counted"
        return _change(m.up, day_text(m.day), CATALOG[m.id].name, _chip(m.before, True),
                       _chip(m.after, True), place, text + back)

    # -- 5 prices ------------------------------------------------------------

    def prices(self) -> str:
        r = self.r
        spans = [(name, key) for name, key in (("Week", "week"), ("1 month", "month"),
                                               ("3 months", "quarter"), ("1 year", "year"))
                 if any(getattr(p, key) is not None for p in r.prices)]
        rows = []
        for n, p in enumerate(r.prices):
            close = escape(f"{money(p.close, p.currency)}" if p.close is not None else p.note or "—")
            name = [escape(p.name), close] if len(spans) < 3 else [
                f"{escape(p.name)}<br><span style='font-size:12px;color:{GREY}'>{close}</span>"
                if n < LEAD or p.close is None else escape(p.name)]
            rows.append(name + [_pct(getattr(p, key)) for _, key in spans])
        out = [_h2("Prices"), self._image("price", "SK Hynix closing price with the three expected lows",
                                          "SK Hynix, closing price in won. Dashed: expected low of each scenario."),
               _table(rows, ([""] if len(spans) > 2 else ["", "Close"]) + [name for name, _ in spans],
                      right=1, size=14)]
        if r.swing:
            (first, start), (last, stop) = r.swing
            out.append(_p(f"<b>SK Hynix within the week:</b> {money(start)} on {day_text(first)}, "
                          f"{money(stop)} on {day_text(last)}, {_pct((stop / start - 1) * 100)}.", 15))
        if r.big_days:
            out.append(_p("<b>Largest single days (4% or more)</b>", margin="14px 0 4px"))
            by_day: dict[date, list[dict]] = {}
            for move in r.big_days:
                by_day.setdefault(move["day"], []).append(move)
            for day in sorted(by_day):
                names = ", ".join(f"{escape(m['name'])} {_pct(m['pct'])}" for m in by_day[day])
                out.append(_p(f"{day_text(day)}: {names}", 15, margin="0 0 5px"))
        return "".join(out)

    def _image(self, name: str, text: str, caption: str) -> str:
        if name not in self.images:
            return ""
        return (f"<img src='{self.images[name]}' alt='{escape(text, quote=True)}' width='608' "
                "style='display:block;width:100%;max-width:608px;height:auto;margin:4px 0 0;"
                f"border-radius:6px'>{_small(escape(caption), '4px 0 10px')}")

    # -- 6 dram --------------------------------------------------------------

    def dram(self) -> str:
        d = self.r.dram
        rows = [
            ["DDR5 16Gb spot", money(d.spot, "$"), money(d.spot_before, "$"),
             _pct((d.spot / d.spot_before - 1) * 100)],
            ["Weekly average, from its 12-week high", signed(d.fall), signed(d.fall_before), ""],
            ["Contract growth per quarter (estimate)", signed(d.growth, 0), signed(d.growth_before, 0), ""],
        ]
        age = (f"The contract figure rests on {escape(d.contract_source)}, "
               f"{d.contract_age_days} days old.")
        return "".join([
            _h2("DRAM spot and contract"),
            self._image("dram", "DDR5 spot price with the level that turns the signal fully on",
                        "DDR5 16Gb spot price in dollars. Dashed: 20% below the 12-week high. A weekly "
                        "average under this line turns the signal fully on."),
            _table(rows, ["", "Now", "Last report", "Change"], right=1, size=14),
            _matrix(d.cell, d.cell_before),
            _small(f"● now &nbsp; ○ last report. {age} {escape(d.note)}"),
        ])

    # -- 7 cards -------------------------------------------------------------

    def cards(self) -> str:
        carded = self.r.carded
        out = [_h2("Signals in detail")]
        for s in carded:
            out.append(self._card(s))
        out.append(_p("<b>All other signals</b>", margin="20px 0 4px"))
        rows, tier = [], None
        for s in (s for s in self.r.signals if s not in carded):
            group = s.tier if s.counted else 0
            if group != tier:
                rows.append([f"<span style='font-size:12px;font-weight:600;color:{GREY}'>"
                             f"{f'TIER {group}' if group else 'WATCHED, NOT COUNTED'}</span>", ""])
                tier = group
            facts = [f"Since {day_text(s.since, weekday=False)}." if s.since else "",
                     f"{escape(s.reading)}." if s.reading else "",
                     _off(s) if s.status != NOT_FIRED else ""]
            facts = " ".join(f for f in facts if f)
            rows.append([escape(s.name) + (f"<div style='font-size:12.5px;color:{GREY}'>{facts}</div>"
                                           if facts else ""), _chip(s.status, True)])
        out.append(_table(rows, right=1))
        return "".join(out)

    def _card(self, s: Signal) -> str:
        card = self.w.cards.get(s.id)
        entry = CATALOG[s.id]
        since = f"since {day_text(s.since, weekday=False)}" if s.since else ""
        body = []
        if s.reading:
            body.append(f"<div style='font-weight:600;margin:6px 0 0'>{escape(s.reading)}</div>")
        if card and card.stand.text:
            body.append(f"<div style='margin:6px 0 0'>{self.said(card.stand)}</div>")
        if card and card.week.text:
            body.append(f"<div style='margin:6px 0 0'><b>This week:</b> {self.said(card.week)}</div>")
        rule = " ".join(part for part in (
            f"<b>{'Fully on' if s.status == PARTIAL else 'On'} when:</b> {escape(entry.fires)}."
            if s.status != FIRED else "", _off(s) if s.status != NOT_FIRED else "") if part)
        body.append(f"<div style='margin:7px 0 0;font-size:13px;color:{GREY}'>{rule}</div>")
        return (f"<div style='background:#ffffff;border:1px solid {LINE};border-radius:10px;"
                f"padding:12px 14px;margin:0 0 12px;font-size:15px'>"
                f"<div style='font-size:12px;color:{GREY}'>{_place(s)}</div>"
                f"<div style='font-weight:700;font-size:16px;margin:1px 0 5px'>{escape(s.name)}</div>"
                f"{_chip(s.status)} <span style='font-size:13px;color:{GREY}'>{since}</span>"
                f"{''.join(body)}</div>")

    # -- 8 news --------------------------------------------------------------

    def themes(self) -> str:
        out = [_h2("News by theme")]
        for theme in self.w.themes:
            out.append(_p(f"<b>{escape(theme.title)}</b>", margin="14px 0 4px"))
            out.append("<ul style='margin:0 0 10px;padding-left:20px'>" + "".join(
                f"<li style='margin:0 0 8px'>{self.said(s)}{self._touches(s)}</li>"
                for s in theme.items) + "</ul>")
        return "".join(out)

    def _touches(self, said: Said) -> str:
        ids = dict.fromkeys(i for n in said.news for i in self.news[n].signals)
        if not ids:
            return ""
        return (f"<div style='font-size:12px;color:{GREY}'>→ "
                f"{escape(', '.join(CATALOG[i].short for i in list(ids)[:2]))}</div>")

    # -- 9 analysts ----------------------------------------------------------

    def analysts(self) -> str:
        r = self.r
        out = [_h2("Analyst moves")]
        changed = [a for a in r.analysts if a.before and a.after and a.before != a.after]
        if self.w.analysts:
            out.append(_p(escape(self.w.analysts)))
        if changed:
            rows = [[f"<span style='white-space:nowrap'>{day_text(a.day, weekday=False)}</span>",
                     f"{escape(a.broker)}<br><span style='font-size:12px;color:{GREY}'>{escape(a.stock)}</span>",
                     f"<span style='white-space:nowrap'>{short_money(a.before, a.currency)} → "
                     f"{short_money(a.after, a.currency)}</span>",
                     _pct((a.after / a.before - 1) * 100, 0)] for a in changed]
            out.append(_table(rows, ["", "Broker", "Price target", ""], right=3, size=14))
        rest = len(r.analysts) - len(changed)
        counted = [f"Price targets: {r.target_changes}."] if r.target_changes else []
        if rest:
            counted.append(f"{rest} {'more ' if changed else ''}{'note' if rest == 1 else 'notes'} "
                           "without a new price target.")
        if counted:
            out.append(_small(escape(" ".join(counted))))
        if r.scores:
            rows = [[escape(stock), number(abs(cuts), 1),
                     number(abs(r.scores_before[stock][0]), 1) if stock in r.scores_before else "—",
                     number(raises, 1)] for stock, (cuts, raises) in r.scores.items()]
            out.append(_table(rows, ["Points in 30 days", "Cuts", "Last report", "Raises"], right=1, size=14))
            out.append(_small("“Profit estimates cut” switches on above 15 points of cuts for one stock. "
                              "Large brokers and deep cuts count more. Each move counts once."))
        return "".join(out)

    # -- 10 next -------------------------------------------------------------

    def next(self) -> str:
        r = self.r
        out = [_h2("What to watch next")]
        if self.w.next:
            out.append(self._bullets(self.w.next))
        soon = [e for e in r.events if (e.day - r.period.end).days <= SOON]
        if soon:
            rows = [[_event_day(e), f"<b>{escape(e.title)}</b><br><span style='font-size:13px;color:{GREY}'>"
                     f"{escape(e.why)}</span>"] for e in soon]
            out.append(_table(rows, size=14))
        later = [e for e in r.events if e not in soon]
        if later:
            out.append(_small("<b>Later:</b> " + escape("; ".join(
                f"{'' if e.exact else 'about '}{day_text(e.day, weekday=False)} {e.title}" for e in later)) + "."))
        if r.distances:
            out.append(_p("<b>Distance to the next step</b>", margin="16px 0 4px"))
            out.append("<ul style='margin:0 0 10px;padding-left:20px'>" + "".join(
                f"<li style='margin:0 0 6px'>{escape(d)}</li>" for d in r.distances) + "</ul>")
        return "".join(out)

    # -- 11 health -----------------------------------------------------------

    def health(self) -> str:
        r = self.r
        lines = list(r.health) or ["All sources answered."]
        if r.cost_usd is not None:
            month = f" · weekly reports of the last 30 days ${r.cost_month:.2f}" if r.cost_month else ""
            lines.append(f"AI cost: this report ${r.cost_usd:.2f}{month}.")
        return _h2("Data and cost") + "".join(_p(escape(l), 14, margin="0 0 6px") for l in lines)


# ------------------------------------------------------------- shared wording

def title(report: Report) -> str:
    """Also the subject of the email."""
    moves = len({m.id for m in report.last_moves})
    what = ("no signal changed" if not moves else f"{moves} signal{'s' if moves > 1 else ''} changed")
    alarm = ""
    if report.alarm_level != report.alarm_before:
        alarm = f", tape alarm now {alarm_text(report.alarm_level)}"
    phase = f", phase {report.phase} begins" if report.phase != report.phase_before else ""
    end = report.period.end
    return f"Memory Cycle Weekly, {end.day} {end:%b}: {what}{phase}{alarm}"


def headline(report: Report) -> str:
    """Stands in when the writer has no headline that fits."""
    names = [CATALOG[m.id].short for m in report.last_moves]
    if not names:
        return "No signal changed this week."
    return f"{len(names)} signal{'s' if len(names) > 1 else ''} changed: {', '.join(names)}."


def closed_days(period) -> list[str]:
    kr, us = period.closed("KR"), period.closed("US")
    both = [d for d in kr if d in us]
    out = []
    for days, who in ((both, "Korea and the US were"), ([d for d in kr if d not in both], "Korea was"),
                      ([d for d in us if d not in both], "The US was")):
        if days:
            out.append(f"{who} closed on {', '.join(day_text(d) for d in days)}.")
    return out


def phase_text(phase: int) -> str:
    return ("1 · Trough", "2 · Recovery", "3 · Expansion", "4 · Boom", "5 · Decline")[phase - 1]


def alarm_text(level: int) -> str:
    return ("0 · Clear", "1 · Alert", "2 · De-risk", "3 · SELL")[level]


def _tier(count: tuple[int, int, int]) -> str:
    on, partly, total = count
    return f"{on} of {total}" + (f" · {partly} partly" if partly else "")


def _off(s: Signal) -> str:
    ends = escape(CATALOG[s.id].ends)
    return f"{ends}." if ends.startswith("Stays on") else f"<b>Off when:</b> {ends}."


def _change(up: bool, day: str, name: str, before: str, after: str, place: str, text: str) -> str:
    """One entry of "Signals that moved": red bar for a step up, green for a step back."""
    return (f"<div style='border-left:4px solid {CHIP[FIRED][0] if up else '#7FA650'};"
            "padding:2px 0 2px 12px;margin:0 0 16px'>"
            f"<div style='font-size:13px;color:{GREY}'>{' · '.join(x for x in (day, place) if x)}</div>"
            f"<div style='font-weight:700;margin:1px 0 4px'>{escape(name)}</div>"
            f"<div style='margin:0 0 5px'>{before} → {after}</div>"
            f"<div style='font-size:15px'>{text}</div></div>")


def _place(s: Signal) -> str:
    return f"TIER {s.tier}" if s.counted else "WATCHED, NOT COUNTED"


def _score(name: str, now: str, before: str, note: str = "") -> list[str]:
    def two_lines(text: str) -> str:
        first, _, second = escape(text).partition(" · ") if "partly" in text else (escape(text), "", "")
        return first + (f"<br><span style='font-size:12px;color:{GREY};font-weight:400'>{second}</span>"
                        if second else "")
    sub = f"<br><span style='font-size:12px;color:{GREY}'>{escape(note)}</span>" if note else ""
    mark = f"<b style='color:{PURPLE}'>{two_lines(now)}</b>" if now != before else two_lines(now)
    return [f"{escape(name)}{sub}", mark, f"<span style='color:{GREY}'>{two_lines(before)}</span>"]


def _window(window: tuple[str, str]) -> str:
    start, end = window
    if start == end or not end:
        return escape(start)
    a, b = start.split(), end.split()
    if len(a) == 2 and len(b) == 2 and a[1] == b[1]:
        return escape(f"{a[0]}–{b[0]} {b[1]}")
    return escape(f"{start} – {end}")


def _low(s: Scenario) -> str:
    where = (f"<span style='color:{GREY}'>already passed</span>" if s.from_here >= 0
             else f"{signed(s.from_here)} from here")
    return f"{money(round(s.level, -3))}<br><span style='font-size:13px'>{where}</span>"


def _last_change(report: Report) -> str:
    counted = [s for s in report.signals if s.since]
    if not counted:
        return ""
    last = max(counted, key=lambda s: s.since)
    return f"The last change was on {day_text(last.since)}: {last.name} moved to “{last.status}”."


def _event_day(e: Event) -> str:
    text = day_text(e.day)
    return f"<span style='white-space:nowrap'>{text if e.exact else 'about ' + day_text(e.day, weekday=False)}</span>"


def _matrix(now: tuple[int, int], before: tuple[int, int]) -> str:
    cell = "padding:7px 2px;text-align:center;border:2px solid " + PAPER + ";font-size:12px;"
    head = "".join(f"<th style='{cell}color:{GREY};font-weight:600'>{t}</th>" for t in SPOT_LABELS)
    rows = []
    for row in range(1, 6):
        cells = []
        for col in range(1, 6):
            status = MATRIX[(row, col)].value
            mark = ("●" if (row, col) == now else "") + ("○" if (row, col) == before else "")
            word = {FIRED: "Fired", PARTIAL: "Partly", NOT_FIRED: "Calm"}[status]
            inner = (f"<b style='font-size:17px;line-height:1'>{mark}</b><br>{word}" if mark
                     else f"<span style='color:{GREY}'>{word}</span>")
            cells.append(f"<td style='{cell}background:{CELL[status]}'>{inner}</td>")
        rows.append(f"<tr><th style='{cell}color:{GREY};font-weight:600;text-align:left'>"
                    f"{CONTRACT_LABELS[row - 1]}</th>{''.join(cells)}</tr>")
    return (f"<div style='font-size:13px;color:{GREY};margin:12px 0 2px'>Across: how far spot is below its "
            "12-week high. Down: contract growth per quarter.</div>"
            "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' "
            f"style='border-collapse:collapse;margin:0 0 4px'><tr><th></th>{head}</tr>{''.join(rows)}</table>")


def page(report: Report, words: Words, images: dict[str, str]) -> str:
    return Page(report, words, images).html()
