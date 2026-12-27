"""The two pictures of the weekly report, drawn for a phone screen.

Each picture shows one series, one axis and dashed lines for the levels that
matter. Text stays in grey or black, colour only marks the line.
"""
from __future__ import annotations

import io
from datetime import date, timedelta
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from src.weekly.model import Report

BLUE, INK, GREY, GRID, AXIS = "#257de0", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
WIDTH, HEIGHT = 6.4, 3.5            # inches; shown at 640 px or less
DPI = 200
FONT = 12.5                         # reads as 11–12 px on a phone


def price_chart(report: Report) -> bytes:
    """SK Hynix closes with the expected low of each scenario."""
    lines = sorted(((s.level, f"{s.case.capitalize()} low {_won(s.level)}")
                    for s in report.scenarios), reverse=True)
    return _chart(report.main_closes, lines, _won, highest="High ")


def dram_chart(report: Report) -> bytes:
    """DDR5 spot price with the level at which the matrix turns to its last column."""
    dram = report.dram
    trigger = dram.high * 0.8
    return _chart(report.dram_days, [(trigger, f"−20% from the high: ${trigger:.2f}")],
                  lambda v: f"${v:.0f}", last=lambda v: f"${v:.2f}")


def _won(value: float) -> str:
    return f"₩{value / 1e6:.2f}M"


def _chart(points: list[tuple[date, float]], levels: list[tuple[float, str]],
           label, last=None, highest: str = "") -> bytes:
    plt.rcParams["font.family"] = ["DejaVu Sans"]
    fig, ax = plt.subplots(figsize=(WIDTH, HEIGHT), dpi=DPI)
    days, values = [p[0] for p in points], [p[1] for p in points]
    for part in _without_gaps(points):
        ax.plot([p[0] for p in part], [p[1] for p in part], color=BLUE, lw=2.2,
                solid_joinstyle="round", solid_capstyle="round", zorder=3)
    span = max(values + [l for l, _ in levels]) - min(values + [l for l, _ in levels])
    low = min(values + [l for l, _ in levels]) - 0.12 * span
    high = max(values + [l for l, _ in levels]) + 0.14 * span
    ax.set_ylim(low, high)
    right = days[-1] + (days[-1] - days[0]) * 0.03
    ax.set_xlim(days[0], right)

    for level, text in levels:
        ax.axhline(level, color=GREY, lw=1.3, ls=(0, (4, 3)), zorder=2)
        ax.text(0.008, level, text, transform=ax.get_yaxis_transform(), color=GREY,
                fontsize=FONT - 1.5, va="bottom", ha="left", zorder=4,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.6, alpha=0.85))

    _dot(ax, days[-1], values[-1])
    ax.annotate((last or label)(values[-1]), (days[-1], values[-1]), xytext=(-2, 9),
                textcoords="offset points", ha="right", va="bottom", color=INK,
                fontsize=FONT + 1, fontweight="bold", zorder=5)
    if highest:
        top = max(range(len(values)), key=values.__getitem__)
        _dot(ax, days[top], values[top])
        ax.annotate(f"{highest}{label(values[top])}", (days[top], values[top]), xytext=(9, 2),
                    textcoords="offset points", ha="left", va="center", color=INK, fontsize=FONT)

    ax.yaxis.set_major_locator(plt.MaxNLocator(5))
    ax.yaxis.set_major_formatter(lambda v, _: label(v))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=GREY, labelsize=FONT - 1)
    for side in ("top", "left", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    fig.tight_layout(pad=0.4)
    out = io.BytesIO()
    fig.savefig(out, format="png", facecolor="white")
    plt.close(fig)
    return out.getvalue()


def _dot(ax, day: date, value: float) -> None:
    ax.plot([day], [value], "o", ms=8, color=BLUE, mec="white", mew=1.8, zorder=5)


def _without_gaps(points: list, limit: int = 15) -> list[list]:
    """Split the line where data is missing for more than two weeks."""
    parts, last = [[]], None
    for day, value in points:
        if last and day - last > timedelta(days=limit):
            parts.append([])
        parts[-1].append((day, value))
        last = day
    return parts
