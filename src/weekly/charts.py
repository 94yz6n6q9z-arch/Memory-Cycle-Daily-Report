"""The two pictures of the weekly report, drawn for a phone screen.

Each picture shows one series, one axis and dashed lines for the levels that
matter. The names of the levels stand to the right of the plot, so they never
cover the line. Text stays in grey or black, colour only marks the line.
"""
from __future__ import annotations

import io
from datetime import date, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from src.weekly.model import Report

BLUE, INK, GREY, GRID, AXIS = "#257de0", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
WIDTH, HEIGHT = 5.0, 3.0            # inches
DPI = 240
FONT = 11.5                         # about 11 px when the picture is 360 px wide
GAP = 15                            # days without data that interrupt the line


def price_chart(report: Report) -> bytes:
    """SK Hynix closes with the expected low of each scenario."""
    levels = [(s.level, f"{s.case.capitalize()} {_won(s.level)}") for s in report.scenarios]
    return _chart(report.main_closes, levels, _won, top="High ")


def dram_chart(report: Report) -> bytes:
    """DDR5 spot price with the level at which the matrix reaches its last column."""
    trigger = report.dram.high * 0.8
    return _chart(report.dram_days, [(trigger, f"−20% ${trigger:.2f}")],
                  lambda v: f"${v:.0f}", last=lambda v: f"${v:.2f}")


def _won(value: float) -> str:
    return f"₩{value / 1e6:.2f}M"


def _chart(points: list[tuple[date, float]], levels: list[tuple[float, str]],
           label, last=None, top: str = "") -> bytes:
    plt.rcParams["font.family"] = ["DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(WIDTH, HEIGHT), dpi=DPI)
    fig.subplots_adjust(left=0.145, right=0.755, top=0.96, bottom=0.115)
    days, values = [p[0] for p in points], [p[1] for p in points]
    for part in _without_gaps(points):
        ax.plot([p[0] for p in part], [p[1] for p in part], color=BLUE, lw=2.0,
                solid_joinstyle="round", solid_capstyle="round", zorder=3)
    every = values + [level for level, _ in levels]
    span = (max(every) - min(every)) or 1.0
    ax.set_ylim(min(every) - 0.10 * span, max(every) + 0.10 * span)
    margin = max((days[-1] - days[0]) * 0.03, timedelta(days=1))
    ax.set_xlim(days[0] - margin, days[-1] + margin)

    for level, _ in levels:
        ax.axhline(level, color=GREY, lw=1.2, ls=(0, (4, 3)), zorder=2)
    beside = [(level, text, False) for level, text in levels]
    beside.append((values[-1], f"Now {(last or label)(values[-1])}", True))
    for place, (_, text, strong) in _spread(beside, ax.get_ylim()):
        ax.text(1.02, place, text, transform=ax.transAxes, ha="left", va="center",
                color=INK if strong else GREY, fontweight="bold" if strong else "normal",
                fontsize=FONT - 1, clip_on=False)

    _dot(ax, days[-1], values[-1])
    if top:
        n = max(range(len(values)), key=values.__getitem__)
        _dot(ax, days[n], values[n])
        ax.annotate(f"{top}{label(values[n])}", (days[n], values[n]), xytext=(8, 0),
                    textcoords="offset points", ha="left", va="center", color=INK, fontsize=FONT)

    ax.yaxis.set_major_locator(plt.MaxNLocator(4))
    ax.yaxis.set_major_formatter(lambda v, _: label(v))
    _date_axis(ax, days)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=GREY, labelsize=FONT - 1.5)
    for side in ("top", "left", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    out = io.BytesIO()
    fig.savefig(out, format="png", facecolor="white")
    plt.close(fig)
    return out.getvalue()


def _date_axis(ax, days: list[date]) -> None:
    months = (days[-1] - days[0]).days / 30
    if months < 2:
        ax.xaxis.set_major_locator(mdates.WeekdayLocator(mdates.MO))
        ax.xaxis.set_major_formatter(lambda v, _: f"{mdates.num2date(v).day} {mdates.num2date(v):%b}")
    else:
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1 if months < 8 else 2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))


def _spread(labels: list[tuple[float, str, bool]], limits: tuple[float, float]) -> list:
    """Heights of the labels as shares of the plot, moved apart where they would touch."""
    low, high = limits
    found = [[(value - low) / (high - low), item] for item in labels for value in [item[0]]]
    found.sort(key=lambda x: x[0])
    need = [0.062] * len(found)
    for _ in range(60):
        for n in range(len(found) - 1):
            lack = (need[n] + need[n + 1]) / 2 + 0.02 - (found[n + 1][0] - found[n][0])
            if lack > 1e-4:
                found[n][0] -= lack / 2
                found[n + 1][0] += lack / 2
        shift = max(0.0, need[0] / 2 - found[0][0]) - max(0.0, found[-1][0] + need[-1] / 2 - 1)
        for f in found:
            f[0] += shift
    return found


def _dot(ax, day: date, value: float) -> None:
    ax.plot([day], [value], "o", ms=8, color=BLUE, mec="white", mew=1.6, zorder=5)


def _without_gaps(points: list, limit: int = GAP) -> list[list]:
    parts, last = [[]], None
    for day, value in points:
        if last and day - last > timedelta(days=limit):
            parts.append([])
        parts[-1].append((day, value))
        last = day
    return parts
