"""The pictures of the daily email, redrawn for the weekly one.

Same content, colours and places as in src/analysis/chart_generator.py. Three
things are different: the text is large enough for a phone, nothing covers a
label, and the cycle chart shows the time after the peak correctly. There the
phases end at the real high, and each case is a bar at its expected low, as wide
as the time it is expected in.
"""
from __future__ import annotations

import io
import textwrap
from datetime import date, timedelta
from typing import Callable, Optional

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
from src.weekly.layout import PHASES, SPECTRUM, day_text, signed
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Report, window_dates, window_over

PURPLE, RED, GREEN, INK, GREY, LINE = "#534AB7", "#A32D2D", "#0F6E56", "#2c2c2a", "#5F5E5A", "#e0ddd4"
TODAY = "#A04030"
CASE = {"base": PURPLE, "bull": "#1F9D55", "bear": RED}
CELL = {NOT_FIRED: "#CFE5B4", PARTIAL: "#FBD292", FIRED: "#E07B59"}         # as in the daily matrix
NOTE = {"boxstyle": "round,pad=0.35", "facecolor": "#FFEBA1", "edgecolor": "#C68A2A", "linewidth": 1.2}
DPI = 190
FONT = 11.0                         # the page shows a picture of 6 inches 366 px wide on a phone
MONTH = timedelta(days=30.44)


# ----------------------------------------------------------------------- cycle

def phase_dates(report: Report) -> list[date]:
    """Six days: the begin of each phase and the end of the last one.

    The four phases up to the peak share the time from the low of the cycle to the
    peak in the proportions of the settings. The peak is the real high once the
    decline has begun, and the begin of the base window before that. Whatever comes
    out, the present phase contains the day of the report.
    """
    day, months = report.period.end, list(CYCLE_PHASE_DURATIONS_MONTHS.values())
    low, base = date.fromisoformat(CYCLE_TROUGH_DATE), next(s for s in report.scenarios if s.case == "base")
    ahead = window_dates(base.window)
    peak = report.high_day
    if report.phase < 5 and ahead and not window_over(base.window, day):
        peak = ahead[0]
    done, days = 0, [low]
    for length in months[:4]:
        done += length
        days.append(low + (peak - low) * (done / sum(months[:4])))
    ends = [d[1] for d in (window_dates(s.window) for s in report.scenarios) if d]
    days.append(max([days[4] + MONTH * months[4], *ends]))

    now, near = report.phase, timedelta(days=10)
    days[now - 1] = min(days[now - 1], day - near)
    days[now] = max(days[now], day + near)
    for n in range(now - 2, -1, -1):
        days[n] = min(days[n], days[n + 1])
    for n in range(now + 1, 6):
        days[n] = max(days[n], days[n - 1] + MONTH)
    return days


def cycle_chart(report: Report) -> bytes:
    fig, ax = _figure(6.2, 4.5, left=0.095, right=0.985, top=0.905, bottom=0.075)
    bounds, top = phase_dates(report), report.high * 1.30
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
    ax.plot([report.high_day], [report.high], "o", ms=6, color=PURPLE, mec="white", mew=1.4, zorder=6)
    ax.plot([day], [close], "o", ms=10, color=TODAY, mec="white", mew=1.8, zorder=8)
    space.block_line(ax, [(day, close)], 8)
    space.label(ax, (report.high_day, report.high), f"High {_won(report.high)}\n{day_text(report.high_day, weekday=False)}",
                [(-9, 0), (9, 0), (-9, -14), (9, -14)], fontsize=FONT - 1.5, color=INK)
    _cases(ax, space, report, bounds, day, close)
    space.label(ax, (day, close), f"{close:,.0f} KRW\n({day:%b} {day.day}, {day.year})\nnow",
                [(x, y) for y in (70, 95, 120, 50) for x in (30, 55, 10, -95, -120, -145)],
                fontsize=FONT - 1.5, color=INK, fontweight="bold", zorder=9,
                bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "edgecolor": TODAY, "linewidth": 1.2},
                arrowprops={"arrowstyle": "-", "color": TODAY, "lw": 1.1})
    ax.set_title("SK Hynix (KRW) mapped against the 5-phase supercycle", loc="left", fontsize=FONT + 0.3,
                 fontweight="bold", color=INK, pad=9, x=-0.08)
    ax.yaxis.set_major_locator(plt.MaxNLocator(6, steps=[1, 5, 10]))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v / 1e6:.1f}M" if v else "0")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="y", ls=":", color=GREY, alpha=0.35)
    return _png(fig, ax)


def _cases(ax, space: "_Space", report: Report, bounds: list[date], day: date, close: float) -> None:
    """A bar for each expected low. Before the decline no case has a date for its low yet."""
    if report.phase < 5:
        start = max(bounds[4], day + MONTH)
        for s in report.scenarios:
            ax.plot([start, bounds[5]], [s.level] * 2, color=CASE[s.case], lw=3.5, solid_capstyle="butt", zorder=5)
            space.block_line(ax, [(start, s.level), (bounds[5], s.level)], 9)
            ax.annotate(f"{s.case.title()} low {_won(s.level)}", (bounds[5], s.level), xytext=(-4, 2.5),
                        textcoords="offset points", ha="right", va="bottom", fontsize=FONT - 2.5, color=INK, zorder=6)
        return
    bars = []
    for s in sorted(report.scenarios, key=lambda s: s.level):
        start, end = window_dates(s.window) or (bounds[4], bounds[5])
        ax.plot([start, end], [s.level] * 2, color=CASE[s.case], lw=5, solid_capstyle="butt", zorder=5)
        space.block_line(ax, [(start, s.level), (end, s.level)], 4)
        bars.append((s, start, end))
    for s, start, end in bars:
        passed, middle = s.level >= close, start + (end - start) / 2
        space.label(ax, (middle, s.level), f"{s.case.title()} low\n{_won(s.level)}" + ("\n(passed)" if passed else ""),
                    [(0, y) for y in ((8, -8) if passed else (-8, 8))] +
                    [(x, y) for y in (-8, 8, -30, 30, -52, 52) for x in (0, 25, -25, 50, -50)],
                    fontsize=FONT - 2, color=INK, linespacing=1.05)
        if not passed and end > day:
            goal = max(start, day) + (end - max(start, day)) / 2
            share = [k / 24 for k in range(25)]
            ax.plot([day + (goal - day) * x for x in share],
                    [close + (s.level - close) * (1 - (1 - x) ** 2) for x in share],
                    color=CASE[s.case], lw=1.8, ls=(0, (4, 3)), zorder=5)


# --------------------------------------------------------------------- matrices

def matrix_chart(report: Report) -> bytes:
    """Contract growth by spot price below its high. The status is that of the field."""
    d = report.dram
    fig, ax = _figure(5.6, 4.7, left=0.215, right=0.995, top=0.835, bottom=0.135)
    words = {NOT_FIRED: "Not\nfired", PARTIAL: "Partially\nfired", FIRED: "Fired"}
    fields = {(row, col): status.value for (row, col), status in MATRIX.items()}
    _grid(ax, {k: CELL[v] for k, v in fields.items()}, {k: words[v] for k, v in fields.items()},
          d.cell, d.cell_before, up=False)
    ax.set_xticks([n + 0.5 for n in range(5)], ["At peak", "<5%", "5–10%", "10–20%", "≥20%"])
    ax.set_yticks([n + 0.5 for n in range(5)], ["≤ +5%", "+5–10%", "+10–20%", "+20–30%", "≥ +30%"])
    _names(ax, "Spot below its 12-week peak", "Contract growth per quarter")
    _head(fig, "Cycle Matrix — contract growth × spot", f"NOW {fields[d.cell]} (R{d.cell[0]} / C{d.cell[1]})",
          f"contract {signed(d.growth)}\nspot {signed(d.fall)}")
    return _png(fig, ax)


def captive_chart(report: Report) -> bytes:
    """Memory need per token by length of context, green where AI needs HBM most."""
    c = report.captive
    fig, ax = _figure(5.6, 5.0, left=0.215, right=0.995, top=0.845, bottom=0.165)
    fields = [(row, col) for row in range(1, 6) for col in range(1, 6)]
    scores = {(row, col): compute_position_score(row - 1, col - 1) for row, col in fields}
    _grid(ax, {k: next(color for floor, color, *_ in SPECTRUM if v >= floor) for k, v in scores.items()},
          {(row, col): f"{lookup_zone(row - 1, col - 1)}\n{scores[row, col]}" for row, col in fields}, c.cell, None, up=True)
    ax.set_xticks([n + 0.5 for n in range(5)], [f"{b['name']}\n{b['label']}" for b in CONTEXT_BANDS])
    ax.set_yticks([n + 0.5 for n in range(5)], [f"{b['name']}\n{b['label'].split(' GB')[0]} GB" for b in KV_BANDS])
    _names(ax, "Context in use →  longer", "Memory per 1M tokens →  more HBM")
    _head(fig, "DHCR Matrix — memory × context", f"NOW {report.signal('t1_decode_hbm_captive_ratio').status} "
          f"(R{c.cell[0]} / C{c.cell[1]})", f"score {c.score}/100\n{c.memory:.1f} GB/1M tokens")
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


def _grid(ax, colors: dict, texts: dict, now: tuple[int, int], before: Optional[tuple[int, int]], up: bool) -> None:
    """Five by five fields. Row 1 stands at the top, or at the bottom if `up`.

    The dot sits above the words of its field, so it hides nothing.
    """
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 5)
    for (row, col), color in colors.items():
        x, y = col - 1, row - 1 if up else 5 - row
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


# -------------------------------------------------------------- spot and contract

def spot_chart(report: Report) -> bytes:
    """The two inputs of the cycle matrix: spot price on the left, contract growth on the right."""
    fig, ax = _figure(6.2, 4.4, left=0.085, right=0.905, top=0.80, bottom=0.085)
    days, prices = zip(*report.dram_days)
    ax.plot(days, prices, color=PURPLE, lw=2.3, zorder=3)
    ax.fill_between(days, prices, alpha=0.10, color=PURPLE, lw=0, zorder=2)
    ax.set_ylim(0, max(prices) * 1.24)
    ax.set_xlim(days[0], days[-1] + (days[-1] - days[0]) * 0.04)
    other = ax.twinx()
    known = [(d, v) for d, v in report.growths if d >= days[0]] or [(days[-1], report.dram.growth)]
    other.plot(*zip(*known), color=GREEN, lw=2.0, marker="o", ms=6, mec="white", mew=1.2, zorder=4)
    ceiling = max(v for _, v in known) * 1.24
    other.set_ylim(min(0, min(v for _, v in known) - 10), max(ceiling, 20))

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
    space.label(other, known[-1], f"{signed(known[-1][1])} a quarter", around, fontsize=FONT - 0.8,
                fontweight="bold", color=GREEN)

    fig.text(0.012, 0.965, "DDR5 16Gb spot price & contract growth estimate", fontsize=FONT + 0.3, fontweight="bold",
             color=INK, va="center")
    for y, color, text in ((0.905, PURPLE, "Spot price in USD per chip (left)"),
                           (0.850, GREEN, "Contract growth per quarter in %, estimate (right)")):
        fig.add_artist(plt.Line2D([0.02, 0.065], [y, y], color=color, lw=2.4))
        fig.text(0.078, y, text, fontsize=FONT - 1.4, color=INK, va="center")
    _date_axis(ax, days)
    ax.grid(ls=":", color=GREY, alpha=0.30)
    for axis, color, form in ((ax, PURPLE, lambda v, _: f"${v:.0f}"), (other, GREEN, lambda v, _: f"{v:.0f}%")):
        axis.yaxis.set_major_locator(plt.MaxNLocator(5))
        axis.yaxis.set_major_formatter(form)
        axis.tick_params(axis="y", labelcolor=color, labelsize=FONT - 1.5, length=0)
    other.spines[:].set_visible(False)
    return _png(fig, ax)


CHARTS: dict[str, Callable[[Report], bytes]] = {
    "cycle": cycle_chart, "matrix": matrix_chart, "spot": spot_chart, "captive": captive_chart,
    "spectrum": spectrum_chart}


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
                               ha="center" if abs(x) > 9 or x == 0 else "left" if x > 0 else "right",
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


def _won(value: float) -> str:
    return f"{value / 1e6:.2f}M"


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
