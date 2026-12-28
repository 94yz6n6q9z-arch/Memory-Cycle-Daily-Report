"""Turns the statuses of a period into the list of changes the page shows."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from src.weekly.model import Move


@dataclass
class Step:
    """The status of one signal on one day."""
    day: date
    status: str
    reason: str = ""
    reversal: str = ""


def moves(signal_id: str, before: str, steps: list[Step]) -> list[Move]:
    """What changed for one signal since the last report.

    Several changes that end somewhere new become one move, dated on the day the
    present status began. If the signal ended where it started, every step is
    kept and marked as undone, so a short swing is not hidden.
    """
    found, status = [], before
    for step in sorted(steps, key=lambda s: s.day):
        if step.status != status:
            found.append(Move(signal_id, status, step.status, step.day,
                              step.reason, step.reversal))
            status = step.status
    if not found:
        return []
    if status == before:
        return [Move(**{**vars(m), "undone": True}) for m in found]
    last = found[-1]
    return [Move(signal_id, before, status, last.day, last.reason, last.reversal)]
