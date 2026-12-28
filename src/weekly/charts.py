"""The pictures of the daily email, redrawn for the weekly one.

Same colours and places as in src/analysis/chart_generator.py. Different are: the
text is large enough for a phone, nothing covers a label, and in the cycle chart
the highest close stands exactly where phase 4 ends and phase 5 begins.
"""
from __future__ import annotations

import io
import textwrap
from datetime import date, timedelta
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.text import Text
from matplotlib.transforms import Bbox
from PIL import Image

from src.analysis.dhcr import lookup_zone
from src.config import CYCLE_PHASE_COLORS, CYCLE_PHASE_DURATIONS_MONTHS, CYCLE_TROUGH_DATE
from src.data.cycle_matrix import MATRIX
from src.weekly.layout import PHASES, SPECTRUM, day_text, money, signed
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Report

PURPLE, RED, INK, GREY, TODAY = "#534AB7", "#A32D2D", "#2c2c2a", "#5F5E5A", "#A04030"
CELL = {NOT_FIRED: "#CFE5B4", PARTIAL: "#FBD292", FIRED: "#E07B59"}         # as in the daily matrix
NOTE = {"boxstyle": "round,pad=0.35", "facecolor": "#FFEBA1", "edgecolor": "#C68A2A", "linewidth": 1.2}
DPI = 190
FONT = 11.0                         # the page shows a picture of 6 inches 366 px wide on a phone
MONTH = timedelta(days=30.44)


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
    d = report.dram
    fig, ax = _figure(5.6, 4.7, left=0.215, right=0.995, top=0.835, bottom=0.135)
    words = {NOT_FIRED: "Not\nfired", PARTIAL: "Partially\nfired", FIRED: "Fired"}
    fields = {(row, col): status.value for (row, col), status in MATRIX.items()}
    _grid(ax, {k: CELL[v] for k, v in fields.items()}, {k: words[v] for k, v in fields.items()}, d.cell, d.cell_before)
    ax.set_xticks([n + 0.5 for n in range(5)], ["At peak", "<5%", "5–10%", "10–20%", "≥20%"])
    ax.set_yticks([n + 0.5 for n in range(5)], ["≤ +5%", "+5–10%", "+10–20%", "+20–30%", "≥ +30%"])
    _names(ax, "Spot below its 12-week peak", "Contract growth per quarter")
    _head(fig, "Cycle Matrix — contract growth × spot", f"NOW {fields[d.cell]} (R{d.cell[0]} / C{d.cell[1]})",
          f"contract {signed(d.growth)}\nspot {signed(d.fall)}")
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


def _grid(ax, colors: dict, texts: dict, now: tuple[int, int], before: Optional[tuple[int, int]]) -> None:
    """Five by five fields, row 1 at the top. The dot sits above the words of its field, so it hides nothing."""
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 5)
    for (row, col), color in colors.items():
        x, y = col - 1, 5 - row
        here = (row, col) == now
        ax.add_patch(plt.Rectangle((x, y), 1, 1, facecolor=color, edgecolor="white", lw=2.2, zorder=1))
        marked = here or (row, col) == before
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


def drawn(report: Report) -> dict[str, bytes]:
    """The cycle always. The two others only if they show something new."""
    d, c = report.dram, report.captive
    wanted = {"cycle": (cycle_chart, True), "matrix": (matrix_chart, d.cell != d.cell_before),
              "spectrum": (spectrum_chart, c is not None and c.before not in (None, c.score))}
    return {name: draw(report) for name, (draw, new) in wanted.items() if new}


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


def _without_gaps(points: list, limit: int) -> list[list]:
    """Parts of a line, so that days without data do not look like a straight move."""
    parts, last = [[]], None
    for day, value in points:
        if last and day - last > timedelta(days=limit):
            parts.append([])
        parts[-1].append((day, value))
        last = day
    return parts
