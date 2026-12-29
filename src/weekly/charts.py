"""The pictures of the daily email, redrawn for the weekly one.

Same colours and places as in src/analysis/chart_generator.py. Different are: the
text is large enough for a phone, nothing covers a label, and in the cycle chart
the highest close stands exactly where phase 4 ends and phase 5 begins. The owner
built them over months: every report shows all of them, also in a quiet week.
"""
from __future__ import annotations

import io
import textwrap
from datetime import date, timedelta
from itertools import takewhile

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.text import Text
from matplotlib.transforms import Bbox
from PIL import Image

from src.analysis.dhcr import CONTEXT_BANDS, KV_BANDS, compute_position_score, lookup_zone
from src.config import CYCLE_PHASE_COLORS, CYCLE_PHASE_DURATIONS_MONTHS, CYCLE_TROUGH_DATE
from src.data.cycle_matrix import MATRIX
from src.weekly.catalog import CAPTIVE, ESTIMATES, MANY, MOST
from src.weekly.layout import PHASES, SPECTRUM, day_text, money, signed
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Report

PURPLE, RED, GREEN, INK, GREY, TODAY = "#534AB7", "#A32D2D", "#0F6E56", "#2c2c2a", "#5F5E5A", "#A04030"
AMBER = "#B07A1E"
CELL = {NOT_FIRED: "#CFE5B4", PARTIAL: "#FBD292", FIRED: "#E07B59"}         # as in the daily matrix
NOTE = {"boxstyle": "round,pad=0.35", "facecolor": "#FFEBA1", "edgecolor": "#C68A2A", "linewidth": 1.2}
DPI = 190
FONT = 11.0                         # the page shows a picture of 6 inches 366 px wide on a phone
MONTH = timedelta(days=30.44)
SCALE = 100.0                       # percent of contract growth that the spot chart shows at most


# ----------------------------------------------------------------------- cycle

def phase_dates(report: Report) -> list[date]:
    """Six days: the begin of each phase and the end of the last one.

    Phase 4 ends and phase 5 begins on the day of the highest close. The four phases before it share the time since
    the low of the cycle in the proportions of the settings. As long as the decline has not begun, nobody knows the
    peak. Then the phases have the lengths of the settings, and phase 4 holds the highest close so far and the
    present day. The phase rules know phases 4 and 5 only.
    """
    day, months = report.period.end, list(CYCLE_PHASE_DURATIONS_MONTHS.values())
    low, up = date.fromisoformat(CYCLE_TROUGH_DATE), sum(months[:4])
    peak = report.high_day if report.phase == 5 else max(low + MONTH * up, day + MONTH)
    days = [low + (peak - low) * (sum(months[:n]) / up) for n in range(5)]
    if report.phase < 5:
        days[3] = min(days[3], report.high_day - MONTH)
    return [*days, max(days[4] + MONTH * months[4], day + MONTH * 2)]


def cycle_chart(report: Report) -> bytes:
    fig, ax = _figure(6.2, 4.3, left=0.095, right=0.985, top=0.905, bottom=0.085)
    bounds, top = phase_dates(report), report.high * 1.36
    ax.set_xlim(bounds[0], bounds[-1])
    ax.set_ylim(0, top)
    space = _Space(fig, ax)
    for n, color in enumerate(CYCLE_PHASE_COLORS.values()):
        now, middle = n + 1 == report.phase, bounds[n] + (bounds[n + 1] - bounds[n]) / 2
        ax.axvspan(bounds[n], bounds[n + 1], color=color, alpha=0.85, lw=0, zorder=0)
        for height, words in ((0.955, f"Phase {n + 1}"), (0.905, PHASES[n])):
            space.block(ax.text(middle, top * height, words, ha="center", va="center", fontsize=FONT - 1.5,
                                color=PURPLE if now else GREY, fontweight="bold" if now else "normal"))
        if now:
            space.block(ax.text(middle, top * 0.855, "(current)", ha="center", va="center", fontsize=FONT - 2,
                                color=TODAY, style="italic"))

    day, close = report.main_closes[-1]
    line = [*(w for w in report.weeks if w[0] < min(report.main_closes[0][0], day)), *report.main_closes]
    for part in _without_gaps(line, 40):
        ax.plot(*zip(*part), color=PURPLE, lw=2.2, solid_joinstyle="round", zorder=4)
        space.block_line(ax, part)
    if report.phase == 5:
        ax.plot([report.high_day] * 2, [0, report.high], color=INK, lw=1.3, ls=(0, (4, 3)), zorder=3)
        space.block_line(ax, [(report.high_day, 0), (report.high_day, report.high)])
    ax.plot([report.high_day], [report.high], "o", ms=9, color=INK, mec="white", mew=1.6, zorder=6)
    ax.plot([day], [close], "o", ms=10, color=TODAY, mec="white", mew=1.8, zorder=8)
    space.block_line(ax, [(day, close)], 8)
    space.label(ax, (report.high_day, report.high), f"{'Peak' if report.phase == 5 else 'Highest close'} "
                f"{day_text(report.high_day, weekday=False, year=True)}\n{money(report.high)}",
                [(-9, 0), (-9, -16), (9, 0), (9, -16), (-60, 8), (60, 8)], fontsize=FONT - 1.5, color=INK, fontweight="bold")
    sold = dict(report.main_closes).get(report.alarm_since) if report.alarm_level == 3 else None
    if sold and report.alarm_since < day - MONTH:
        ax.plot([report.alarm_since], [sold], "o", ms=7, color=RED, mec="white", mew=1.4, zorder=7)
        space.label(ax, (report.alarm_since, sold), f"{day_text(report.alarm_since, weekday=False)}: SELL alarm",
                    [(9, y) for y in (22, 30, 38, 46, 0)], fontsize=FONT - 2, color=RED, fontweight="bold",
                    arrowprops={"arrowstyle": "-", "color": RED, "lw": 0.9})
    space.label(ax, (day, close), f"{money(close)}\nnow, {day_text(day, weekday=False)}",
                [(x, y) for y in (0, -14, 14, 30, 45, -30) for x in (14, 40, 55, -60, -80)],
                fontsize=FONT - 1.5, color=INK, fontweight="bold", zorder=9,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": TODAY, "linewidth": 1.2},
                arrowprops={"arrowstyle": "-", "color": TODAY, "lw": 1.1})
    ax.set_title("SK Hynix (KRW) mapped against the 5-phase supercycle", loc="left", fontsize=FONT + 0.3,
                 fontweight="bold", color=INK, pad=9, x=-0.08)
    ax.yaxis.set_major_locator(plt.MaxNLocator(5, steps=[1, 5, 10]))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v / 1e6:.1f}M" if v else "0")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    ax.grid(axis="y", ls=":", color=GREY, alpha=0.35)
    return _png(fig, ax)


# --------------------------------------------------------- pictures of section 4

def matrix_chart(report: Report) -> bytes:
    """Contract growth by spot price below its high. The status is that of the field."""
    d, moved = report.dram, report.dram.cell != report.dram.cell_before
    fig, ax = _figure(5.6, 4.7, left=0.215, right=0.995, top=0.835, bottom=0.135)
    words = {NOT_FIRED: "Not\nfired", PARTIAL: "Partially\nfired", FIRED: "Fired"}
    fields = {(row, col): status.value for (row, col), status in MATRIX.items()}
    _grid(ax, {k: CELL[v] for k, v in fields.items()}, {k: words[v] for k, v in fields.items()}, d.cell, d.cell_before,
          up=False)
    ax.set_xticks([n + 0.5 for n in range(5)], ["At peak", "<5%", "5–10%", "10–20%", "≥20%"])
    ax.set_yticks([n + 0.5 for n in range(5)], ["≤ +5%", "+5–10%", "+10–20%", "+20–30%", "≥ +30%"])
    _names(ax, "Spot below its 12-week peak", "Contract growth in 3 months")
    contract, spot = f"contract {signed(d.contract.growth)}", f"spot {signed(d.fall)}"
    _head(fig, "Cycle Matrix — contract growth × spot", f"NOW {fields[d.cell]} (R{d.cell[0]} / C{d.cell[1]})",
          f"{contract}, {spot}\n○ last report (R{d.cell_before[0]} / C{d.cell_before[1]})" if moved else f"{contract}\n{spot}")
    return _png(fig, ax)


def spot_chart(report: Report) -> bytes:
    """The two inputs of the cycle matrix: spot price on the left, contract growth on the right, a point for each month.

    The owner chose this form. The growth begins after the last month that is off the scale: January 2026 had +228%.
    The newest month is always there.
    """
    fig, ax = _figure(6.2, 4.6, left=0.085, right=0.905, top=0.765, bottom=0.08)
    days, prices = zip(*report.dram_days)
    ax.plot(days, prices, color=PURPLE, lw=2.3, zorder=3)
    ax.fill_between(days, prices, alpha=0.10, color=PURPLE, lw=0, zorder=2)
    contracts = [(d, v) for d, v in report.contracts if d >= days[0]]
    if contracts:
        ax.plot(*zip(*contracts, (days[-1], contracts[-1][1])), color=GREY, lw=1.6, ls=(0, (2.2, 1.6)), zorder=3)
    ax.set_ylim(0, max(*prices, *(v for _, v in contracts)) * 1.24)
    ax.set_xlim(days[0], days[-1] + (days[-1] - days[0]) * 0.04)
    other = ax.twinx()
    known = [*takewhile(lambda point: point[0] >= days[0] and abs(point[1]) <= SCALE, reversed(report.growths))][::-1]
    known = known or report.growths[-1:]
    other.plot(*zip(*known), color=GREEN, lw=2.0, marker="o", ms=6, mec="white", mew=1.2, zorder=4)
    other.set_ylim(min(0, min(v for _, v in known) * 1.4), max(max(v for _, v in known) * 1.24, 20))

    top = max(range(len(prices)), key=prices.__getitem__)
    ax.plot([days[-1]], [prices[-1]], "o", ms=9, color=INK, mec="#FFEBA1", mew=2.4, zorder=7)
    space = _Space(fig, ax)
    space.block_line(ax, report.dram_days)
    space.block_line(other, known)
    around = [(x, y) for y in (-11, 11, -24, 24, -40, 40, -60, 60) for x in (-42, -60, -85)]
    at_peak = prices[-1] >= prices[top]
    if not at_peak:
        ax.plot([days[top]], [prices[top]], "o", ms=8, color=RED, mec="white", mew=1.5, zorder=6)
        space.label(ax, (days[top], prices[top]), f"Peak ${prices[top]:.2f}", [(0, 9), (-30, 9), (-38, 9), *around],
                    fontsize=FONT - 0.8, fontweight="bold", color=RED)
    space.label(ax, (days[-1], prices[-1]), f"Now ${prices[-1]:.2f}" + (" = peak" if at_peak else ""), around,
                fontsize=FONT - 0.8, fontweight="bold", color=INK)
    space.label(other, known[-1], f"{known[-1][0]:%b} {signed(known[-1][1])}", around, fontsize=FONT - 0.8,
                fontweight="bold", color=GREEN)

    fig.text(0.012, 0.965, "DDR5 16Gb spot price & contract growth", fontsize=FONT + 0.3, fontweight="bold",
             color=INK, va="center")
    for y, color, style, text in (
            (0.912, PURPLE, "-", "Spot price in USD per chip (left)"),
            (0.864, GREY, (0, (2.2, 1.6)), "Contract price in USD, set once a month (left)"),
            (0.816, GREEN, "-", "Contract growth in 3 months in %, measured every month (right)")):
        fig.add_artist(plt.Line2D([0.02, 0.065], [y, y], color=color, lw=2.4 if style == "-" else 1.6, ls=style))
        fig.text(0.078, y, text, fontsize=FONT - 1.4, color=INK, va="center")
    _date_axis(ax, days)
    ax.tick_params(axis="x", pad=8)         # below the lowest figure of the right axis, not beside it
    ax.grid(ls=":", color=GREY, alpha=0.30)
    for axis, color, form in ((ax, PURPLE, lambda v, _: f"${v:.0f}"), (other, GREEN, lambda v, _: f"{v:.0f}%")):
        axis.yaxis.set_major_locator(plt.MaxNLocator(5))
        axis.yaxis.set_major_formatter(form)
        axis.tick_params(axis="y", labelcolor=color, labelsize=FONT - 1.5, length=0)
    other.spines[:].set_visible(False)
    return _png(fig, ax)


def captive_chart(report: Report) -> bytes:
    """Memory need per token by length of context, green where AI needs HBM most.

    The full dot is what the market buys, one row above what the AI models in use need: the ring.
    """
    c = report.captive
    fig, ax = _figure(5.6, 5.0, left=0.215, right=0.995, top=0.845, bottom=0.165)
    fields = [(row, col) for row in range(1, 6) for col in range(1, 6)]
    scores = {(row, col): compute_position_score(row - 1, col - 1) for row, col in fields}
    _grid(ax, {k: next(color for floor, color, *_ in SPECTRUM if v >= floor) for k, v in scores.items()},
          {(row, col): f"{lookup_zone(row - 1, col - 1)}\n{scores[row, col]}" for row, col in fields}, c.cell, c.needed,
          up=True)
    ax.set_xticks([n + 0.5 for n in range(5)], [f"{b['name']}\n{b['label']}" for b in CONTEXT_BANDS])
    ax.set_yticks([n + 0.5 for n in range(5)], [f"{b['name']}\n{b['label'].split(' GB')[0]} GB" for b in KV_BANDS])
    _names(ax, "Context in use →  longer", "Memory per 1M tokens →  more HBM")
    _head(fig, "DHCR Matrix — memory × context", f"NOW {report.signal(CAPTIVE).status} (R{c.cell[0]} / C{c.cell[1]})",
          f"● what the market buys: {scores[c.cell]}\n○ what AI needs: {scores[c.needed]}")
    return _png(fig, ax)


def spectrum_chart(report: Report) -> bytes:
    """The bar from the owner's sketch: a scale from 0 to 100 with a triangle at the exact score, and beside each part
    the kind of memory and the moat of SK Hynix. The daily email builds it from placed text, which a phone cuts off."""
    score = report.captive.score
    fig, ax = _figure(5.6, 5.0, left=0.0, right=1.0, top=0.845, bottom=0.035)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    left, right, top = 16.8, 27.0, 100
    for floor, color, kind, cells, moat, detail in SPECTRUM:
        ax.add_patch(plt.Rectangle((left, floor), right - left, top - floor, facecolor=color, edgecolor="#555555", lw=1.0))
        if abs(top - score) > 5:            # else the mark of the score covers it
            ax.text(left - 1.5, top, str(top), ha="right", va="top" if top == 100 else "center", fontsize=FONT - 2.2,
                    color=GREY)
        for x, head, words, width in ((29, kind, cells, 22), (61.5, moat, detail, 28)):
            lines = textwrap.wrap(words, width)
            y = (top + floor) / 2 + (4.0 + 3.5 * len(lines)) / 2
            ax.text(x, y, head, ha="left", va="top", fontsize=FONT - 1.6, fontweight="bold", color=INK)
            for n, line in enumerate(lines):
                ax.text(x, y - 4.2 - 3.5 * n, line, ha="left", va="top", fontsize=FONT - 2.6, color=GREY)
        top = floor
    if score > 5:
        ax.text(left - 1.5, 0, "0", ha="right", va="bottom", fontsize=FONT - 2.2, color=GREY)
    ax.plot([left - 1.1], [score], marker=">", ms=10, color=INK, zorder=5, clip_on=False)
    ax.text(left - 3.2, score, f"NOW\n{score}/100", ha="right", va="center", fontsize=FONT - 1.6, fontweight="bold",
            color=INK, linespacing=1.05)
    for x, head in ((29, "Memory type"), (61.5, "SK Hynix moat")):
        fig.add_artist(plt.Line2D([x / 100 - 0.012] * 2, [0.862, 0.902], color="#555555", lw=2.4))
        fig.text(x / 100, 0.882, head, fontsize=FONT - 1.0, fontweight="bold", color=INK, va="center")
    fig.text(0.012, 0.972, "SK HYNIX HBM CAPTIVE-RATIO SPECTRUM", fontsize=FONT, fontweight="bold", color=INK, va="center")
    row, column = report.captive.cell
    fig.text(0.012, 0.930, f"Score {score}/100, market cell: {lookup_zone(row - 1, column - 1)}", fontsize=FONT - 1.8,
             color=GREY, va="center")
    ax.set_xticks([])
    ax.set_yticks([])
    return _png(fig, ax)


def _grid(ax, colors: dict, texts: dict, dot: tuple[int, int], ring: tuple[int, int], up: bool) -> None:
    """Five by five fields. Row 1 stands at the top, or at the bottom if `up`.

    The marks sit above the words of their field, so they hide nothing. The title says what the ring means.
    """
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 5)
    for (row, col), color in colors.items():
        x, y = col - 1, row - 1 if up else 5 - row
        here = (row, col) == dot
        ax.add_patch(plt.Rectangle((x, y), 1, 1, facecolor=color, edgecolor="white", lw=2.2, zorder=1))
        marked = here or (row, col) == ring
        ax.text(x + 0.5, y + (0.34 if marked else 0.5), texts[row, col], ha="center", va="center", fontsize=FONT - 2.6,
                fontweight="bold", color=INK, linespacing=1.0, zorder=3)
        if here:
            ax.add_patch(plt.Rectangle((x + 0.03, y + 0.03), 0.94, 0.94, fill=False, edgecolor=INK, lw=2.4, zorder=4))
            ax.plot([x + 0.5], [y + 0.76], "o", ms=11, color=INK, mec="#FFEBA1", mew=2.6, zorder=5)
        elif marked:
            ax.plot([x + 0.5], [y + 0.76], "o", ms=9, color="white", mec=INK, mew=1.8, zorder=5)


def _names(ax, across: str, up: str) -> None:
    ax.set_xlabel(across, fontsize=FONT - 0.8, fontweight="bold", color=INK, labelpad=4)
    ax.set_ylabel(up, fontsize=FONT - 0.8, fontweight="bold", color=INK, labelpad=5)


def _head(fig, title: str, now: str, figures: str) -> None:
    """Title and the yellow note of the daily charts, above the grid and not on it."""
    fig.text(0.012, 0.972, title, fontsize=FONT + 0.3, fontweight="bold", color=INK, va="center")
    fig.text(0.03, 0.893, now, fontsize=FONT - 0.8, fontweight="bold", color=INK, va="center", bbox=NOTE)
    fig.text(0.985, 0.893, figures, fontsize=FONT - 1.4, color=GREY, va="center", ha="right", linespacing=1.1)


# ------------------------------------------------------------------- analysts

def houses_chart(report: Report) -> bytes:
    """The share of the analyst houses that have turned, over one year, with the limits of the rule (analysts.py).

    The day of the record close stands in it, so that everybody sees who was early and who was late.
    """
    fig, ax = _figure(6.2, 3.9, left=0.075, right=0.985, top=0.885, bottom=0.09)
    points, last = [], None
    for day, turned, known in report.crowd_days:            # a house turns on one day, so the line goes in steps
        share = 100 * turned / known if known else 0.0
        points += [(day, share)] if last is None else [(day, last), (day, share)]
        last = share
    days, values = zip(*points)
    top, room = max(max(values), 100 * MOST) * 1.42, timedelta(days=12)
    ax.set_xlim(days[0], days[-1] + room)
    ax.set_ylim(0, top)
    space = _Space(fig, ax)
    ax.plot(days, values, color=PURPLE, lw=2.3, zorder=4)
    ax.fill_between(days, values, alpha=0.10, color=PURPLE, lw=0, zorder=2)
    space.block_line(ax, points)
    for share, color, words in ((MANY, AMBER, "10%: partially fired"), (MOST, RED, "a third: fired")):
        ax.axhline(100 * share, color=color, lw=1.2, ls=(0, (4, 3)), zorder=3)
        space.block_line(ax, [(days[0], 100 * share), (days[-1], 100 * share)], 1)
        space.block(ax.text(days[0] + timedelta(days=4), 100 * share + top * 0.012, words, fontsize=FONT - 2, color=INK))
    if days[0] <= report.high_day <= days[-1]:
        ax.axvline(report.high_day, color=GREY, lw=1.1, ls=(0, (1, 2)), zorder=1)
        space.block_line(ax, [(report.high_day, 0), (report.high_day, top)], 1)
        space.block(ax.text(report.high_day - timedelta(days=4), top * 0.975, f"{day_text(report.high_day, weekday=False)}: "
                            "record close\nof SK Hynix", ha="right", va="top", fontsize=FONT - 2, color=INK))

    ax.plot([days[-1]], [values[-1]], "o", ms=9, color=INK, mec="#FFEBA1", mew=2.4, zorder=8)
    signal, (_, turned, known) = report.signal(ESTIMATES), report.crowd_days[-1]
    fired = signal.since if signal.status == FIRED else None
    fresh = fired and days[-1] - fired < timedelta(days=21)         # its mark would cover the one for the present
    space.label(ax, (days[-1], values[-1]), f"Now {turned} of {known}"
                + (f"\nFired {day_text(fired, weekday=False)}" if fresh else ""),
                [(-42, y) for y in (12, 20, 30, -14, -24)], fontsize=FONT - 0.8, color=INK, fontweight="bold", zorder=6,
                bbox={"boxstyle": "square,pad=0.1", "facecolor": "white", "edgecolor": "none"})

    def on(day: date) -> float:
        return [value for when, value in points if when <= day][-1]
    marks = [(day, f"{house}\n{day_text(day, weekday=False)}", INK) for house, day in report.leader_days.items()]
    if fired and not fresh:
        marks.append((fired, f"Fired\n{day_text(fired, weekday=False)}", RED))
    for day, words, color in sorted(marks):
        if days[0] < day <= days[-1]:
            ax.plot([day], [on(day)], "o", ms=8, color=color, mec="white", mew=1.5, zorder=7)
            space.label(ax, (day, on(day)), words, [(x, y) for y in (24, 34, 46, 58, 72, 88) for x in (0, 34, -44, 50, -62)],
                        fontsize=FONT - 2, color=INK, fontweight="bold" if color == RED else "normal",
                        arrowprops={"arrowstyle": "-", "color": GREY, "lw": 0.8, "shrinkA": 1, "shrinkB": 4})
    ax.set_title("Analyst houses that have turned on memory, % of all", loc="left", fontsize=FONT + 0.3, fontweight="bold",
                 color=INK, pad=9, x=-0.06)
    ax.yaxis.set_major_locator(plt.MaxNLocator(5, steps=[1, 2, 5, 10]))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    ax.grid(axis="y", ls=":", color=GREY, alpha=0.30)
    return _png(fig, ax)


def drawn(report: Report) -> dict[str, bytes]:
    """Every picture of the page, by name."""
    pictures = {"cycle": cycle_chart, "matrix": matrix_chart}
    if report.dram_days:
        pictures["spot"] = spot_chart
    if report.captive:
        pictures |= {"captive": captive_chart, "spectrum": spectrum_chart}
    if len(report.crowd_days) > 1:
        pictures["analysts"] = houses_chart
    return {name: draw(report) for name, draw in pictures.items()}


# ---------------------------------------------------------------- small pieces

def _figure(width: float, height: float, **margins: float):
    plt.rcParams["font.family"] = ["DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(width, height), dpi=DPI)
    fig.subplots_adjust(**margins)
    return fig, ax


class _Space:
    """Remembers what is drawn already, so that a label finds a free place next to its point."""

    def __init__(self, fig, ax):
        self.renderer, self.ax, self.taken = fig.canvas.get_renderer(), ax, []

    def block(self, text) -> None:
        self.taken.append(text.get_window_extent(self.renderer).padded(3))

    def block_line(self, ax, points: list[tuple[date, float]], half: float = 2.5) -> None:
        """Small boxes along a line. `half` is in points, like the width of a line."""
        far = half * DPI / 72
        spots = [ax.transData.transform((mdates.date2num(day), value)) for day, value in points]
        for (x, y), (to_x, to_y) in zip(spots, spots[1:] or spots):
            steps = max(1, int(max(abs(to_x - x), abs(to_y - y)) / far))
            for k in range(steps + 1):
                a, b = x + (to_x - x) * k / steps, y + (to_y - y) * k / steps
                self.taken.append(Bbox([[a - far, b - far], [a + far, b + far]]))

    def label(self, ax, point: tuple[date, float], words: str, places: list[tuple[float, float]], **style) -> None:
        """Writes `words` at the first free place. `places` are distances from the point, in points."""
        best = None
        for x, y in places:
            text = ax.annotate(words, point, xytext=(x, y), textcoords="offset points",
                               ha="center" if abs(x) > 14 or x == 0 else "left" if x > 0 else "right",
                               va="center" if y == 0 else "bottom" if y > 0 else "top", **style)
            text.update_positions(self.renderer)
            box = Text.get_window_extent(text, self.renderer).padded(4)       # without the arrow
            frame = self.ax.get_window_extent(self.renderer)
            outside = max(0, frame.x0 - box.x0, box.x1 - frame.x1, frame.y0 - box.y0, box.y1 - frame.y1)
            hidden = outside * 1e4 + sum(_common(box, other) for other in self.taken)
            if best is None or hidden < best[0]:
                if best:
                    best[1].remove()
                best = (hidden, text, box)
            else:
                text.remove()
            if not hidden:
                break
        self.taken.append(best[2])


def _common(a: Bbox, b: Bbox) -> float:
    both = Bbox.intersection(a, b)
    return both.width * both.height if both is not None else 0.0


def _png(fig, ax) -> bytes:
    ax.set_axisbelow(True)
    ax.tick_params(axis="x", length=0, colors=INK, labelsize=FONT - 1.5)
    ax.tick_params(axis="y", length=0, labelsize=FONT - 1.5)
    ax.spines[:].set_visible(False)
    drawn, out = io.BytesIO(), io.BytesIO()
    fig.savefig(drawn, format="png", facecolor="white")
    plt.close(fig)
    # 128 colours are plenty for flat areas and text, and make the email a third of the size.
    Image.open(drawn).convert("RGB").quantize(128).save(out, format="png", optimize=True)
    return out.getvalue()


def _date_axis(ax, days) -> None:
    months = (days[-1] - days[0]).days / 30
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1 if months < 6 else 2 if months < 12 else 3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y" if months >= 9 else "%b"))


def _without_gaps(points: list, limit: int) -> list[list]:
    """Parts of a line, so that days without data do not look like a straight move."""
    parts, last = [[]], None
    for day, value in points:
        if last and day - last > timedelta(days=limit):
            parts.append([])
        parts[-1].append((day, value))
        last = day
    return parts
