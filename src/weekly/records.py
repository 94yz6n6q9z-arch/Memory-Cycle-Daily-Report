"""What was sent and what it cost: two small files in state/weekly.

Every start reads them before anything is installed, so this module needs only
the standard library.

sent.json   report → state, number of tries, time. States: building, waiting
            (a source was not ready), error, sending, sent, failed (the mail
            server refused it)
cost.jsonl  one line per try, kept for a year
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

FOLDER = Path("state/weekly")
SENT, COST = FOLDER / "sent.json", FOLDER / "cost.jsonl"

RUN_LIMIT = 1.00            # USD for one run
REPORT_LIMIT = 2.00         # USD for all tries at one report
TRIES = 24                  # starts at one report, also those that cost nothing
NOTES = "notes"             # a cost line for the broker notes of a weekday; it is no try at a report
DONE = ("sending", "sent")  # “sending” counts as sent: a second email must never be automatic


def sent() -> dict[str, dict]:
    return json.loads(SENT.read_text(encoding="utf-8")) if SENT.exists() else {}


def went_out() -> list[str]:
    return [report for report, entry in sent().items() if entry["state"] in DONE]


def mark(report: str, state: str, now: datetime, **more) -> None:
    """Notes the state of a report. A try is counted when it begins."""
    known = sent()
    entry = {"tries": 0, **known.get(report, {}), **more, "state": state, "at": _moment(now)}
    entry["tries"] += state == "building"
    known[report] = entry
    FOLDER.mkdir(parents=True, exist_ok=True)
    SENT.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def costs() -> list[dict]:
    if not COST.exists():
        return []
    return [json.loads(line) for line in COST.read_text(encoding="utf-8").splitlines() if line.strip()]


def note_cost(meter, report: str, mode: str, outcome: str, now: datetime) -> None:
    """One line per try, also for one that ended without a report."""
    line = {"at": _moment(now), "report": report, "mode": mode, "outcome": outcome,
            "usd": round(meter.total, 4), "steps": {k: round(v, 4) for k, v in meter.bill.items()}}
    if meter.late:
        line["perhaps_more"] = round(meter.late, 4)
    oldest = _moment(now - timedelta(days=366))
    kept = [r for r in costs() if r["at"] >= oldest] + [line]
    FOLDER.mkdir(parents=True, exist_ok=True)
    COST.write_text("".join(json.dumps(r) + "\n" for r in kept), encoding="utf-8")


def spent(now: datetime, days: int = 30) -> float:
    first = _moment(now - timedelta(days=days))
    return sum(r["usd"] for r in costs() if r["at"] >= first)


def spent_on(report: str) -> list[float]:
    """The cost of every try at a report, without previews."""
    return [r["usd"] for r in costs() if r["report"] == report and r["mode"] not in ("preview", NOTES)]


def spent_on_notes(report: str) -> float:
    return sum(r["usd"] for r in costs() if r["report"] == report and r["mode"] == NOTES)


def may_try(report: str) -> bool:
    """False once the tries at this report have used up their number or their money.

    A try without a cost line was cut off. Nobody knows what it cost, so it
    counts with the most a run may cost.
    """
    tries, known = sent().get(report, {}).get("tries", 0), spent_on(report)
    unknown = max(0, tries - len(known))
    return tries < TRIES and sum(known) + RUN_LIMIT * unknown < REPORT_LIMIT


def _moment(now: datetime) -> str:
    return now.isoformat(timespec="seconds")
