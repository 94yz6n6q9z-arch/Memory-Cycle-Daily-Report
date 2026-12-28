"""How things stood in the last report.

Normally that is the newest file in state/weekly. The first weekly report has
none. It compares itself with what the daily report had saved at the start of
the period, read from the history of the repository.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

from src.weekly import store
from src.weekly.ask import ASIDE, ASKED
from src.weekly.collect import keys
from src.weekly.layout import day_text
from src.weekly.model import CASES, Analyst, Carry, Dram, Report
from src.weekly.words import Words

DAILY = "state/prior_state.json"
CAPTIVE = "t1_decode_hbm_captive_ratio"
RECORDS = timedelta(days=6)     # a status from the first days on record may be older than the records


@dataclass
class Before:
    end: date                               # the last report covered the time up to this day
    statuses: dict[str, str]
    since: dict[str, Optional[date]]        # first day of that status, None if not known
    chances: dict[str, int]
    windows: dict[str, tuple[str, str]]
    phase: int
    phase_since: Optional[date]
    alarm: int
    alarm_since: Optional[date]
    carry: Carry
    dram: Optional[Dram] = None
    scores: dict[str, tuple[float, float]] = field(default_factory=dict)
    analysts: Optional[list[Analyst]] = None            # moves the last report showed
    known: set[str] = field(default_factory=set)        # stories the reader has seen
    brief: str = ""                                     # what the last report said


def last(after: date, folder: Path = store.FOLDER, repo: Path = Path(".")) -> Before:
    """The weekly report that ended on `after`, else the daily report of that session.

    A newer report that was built but never sent does not count: the reader has
    not seen it.
    """
    path = store.path_of(after.isoformat(), folder)
    return from_weekly(*store.load(path)) if path.exists() else from_daily(after, repo)


def from_weekly(report: Report, words: Words, carry: Carry) -> Before:
    told = [words.headline] + [s.text for s in words.changed + words.matters + words.same]
    return Before(
        end=report.period.end,
        statuses={s.id: s.status for s in report.signals}, since={s.id: s.since for s in report.signals},
        chances={s.case: s.chance for s in report.scenarios},
        windows={s.case: s.window for s in report.scenarios},
        phase=report.phase, phase_since=report.phase_since,
        alarm=report.alarm_level, alarm_since=report.alarm_since, carry=carry,
        dram=report.dram, scores=report.scores, analysts=report.analysts,
        known={k for n in report.news for k in keys(n.title, n.url)}, brief=" ".join(told))


# ------------------------------------------------------ from the daily report

def _runs(repo: Path, until: date) -> Iterator[tuple[str, date, dict]]:
    """Every state the daily report saved up to the end of `until`, oldest first."""
    listed = _git(repo, "log", "--reverse", "--format=%H %cI", "--", DAILY).split("\n")
    for line in filter(None, listed):
        run, moment = line.split()
        day = datetime.fromisoformat(moment).astimezone(timezone.utc).date()
        if day <= until:
            yield run, day, json.loads(_git(repo, "show", f"{run}:{DAILY}"))


def _git(repo: Path, *command: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *command], capture_output=True, text=True, check=True).stdout


def from_daily(after: date, repo: Path = Path(".")) -> Before:
    """The daily report on the session of `after`. It went out on the day after it."""
    run, state, status, since, begin = None, {}, {}, {}, None
    for run, day, state in _runs(repo, after + timedelta(days=1)):
        begin = begin or day
        for item in state.get("indicator_assessments", []):
            if status.get(item["id"]) != item["current_status"]:
                status[item["id"]], since[item["id"]] = item["current_status"], day
    if run is None:
        raise RuntimeError(f"no weekly report yet, and no daily report up to {after} in the history")

    alarm, phase, captive = (json.loads(_git(repo, "show", f"{run}:state/{name}_state.json"))
                             for name in ("tcb", "phase", "dhcr"))
    now = {item["id"]: item["current_status"] for item in state["indicator_assessments"]}
    now[CAPTIVE] = captive["current"]["status"]         # the daily report keeps this one apart
    seen = alarm["last_verdict"]["last_date"]           # both rules saw the closes up to this session
    summary = state["executive_summary"]
    cases = {case: summary[f"{case}_case"] for case in CASES}
    chances = {case: round(cases[case]["probability_pct"]) for case in CASES}
    chances["base"] = 100 - chances["bull"] - chances["bear"]
    began = phase.get("phase_5_detected_date_iso")
    saved = datetime.fromisoformat(state["saved_at_iso"]).replace(tzinfo=timezone.utc)
    read = {i.id for i in ASKED}
    notes = {item["id"]: f"Daily report of {day_text(saved.date())}: {ASIDE.sub('', item['where_we_stand'])}"
             for item in state["indicator_assessments"] if item["id"] in read and item.get("where_we_stand")}
    return Before(
        end=after, statuses=now,
        since={i: day if day > begin + RECORDS else None for i, day in since.items() if i in now},
        chances=chances,
        windows={case: (cases[case]["peak_window_start"], cases[case]["peak_window_end"]) for case in CASES},
        phase=int(phase["current_phase"]), phase_since=date.fromisoformat(began) if began else None,
        alarm=int(alarm["level"]), alarm_since=date.fromisoformat(alarm["level_since"]),
        carry=Carry(
            collected_at=saved, notes=notes,
            alarm={"level": int(alarm["level"]), "level_since": alarm["level_since"], "through": seen},
            phase={**phase, "through": seen}, captive=captive["current"]["position_score"]))
