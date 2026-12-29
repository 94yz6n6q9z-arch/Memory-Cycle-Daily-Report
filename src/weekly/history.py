"""Every change of a signal since 17 May 2026, kept for good.

A report only knows how the signals stood in the last one. So nobody could look up what they had said at the peak of
June 2026, and the wrong idea that Tier 3 turns on at the peak stayed unnoticed for half a year. The list begins with
the daily reports; every weekly report adds what changed in it.
"""
from __future__ import annotations

from datetime import date

from src.weekly.model import Report
from src.weekly.records import FOLDER

FILE = FOLDER / "statuses.tsv"          # one line per change: day, tab, signal, tab, status

Row = tuple[date, str, str]


def read() -> list[Row]:
    if not FILE.exists():
        return []
    rows = (line.split("\t") for line in FILE.read_text(encoding="utf-8").splitlines())
    return [(date.fromisoformat(day), signal, status) for day, signal, status in rows]


def on(rows: list[Row], day: date) -> dict[str, str]:
    """The status of every signal on the evening of `day`."""
    return {signal: status for first, signal, status in sorted(rows, key=lambda r: r[0]) if first <= day}


def add(report: Report) -> None:
    """Adds what changed, once the report is final. If the rules of a signal are new, it may already have stood
    elsewhere before the period than on file; that goes in as well."""
    last = on(read(), report.period.after)
    rows = [(report.period.after, s.id, s.before) for s in report.signals if s.before and last.get(s.id) != s.before]
    rows += [(m.day, m.id, m.after) for m in sorted(report.moves, key=lambda m: m.day)]
    if rows:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(FILE, "a", encoding="utf-8") as file:
            file.writelines(f"{day}\t{signal}\t{status}\n" for day, signal, status in rows)
