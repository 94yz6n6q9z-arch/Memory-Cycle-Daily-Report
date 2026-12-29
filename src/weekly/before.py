"""How things stood in the last report.

Normally that is the newest file in state/weekly. The first weekly report has
none. It compares itself with what the daily report had saved at the start of
the period, read from the history of the repository.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

from src.weekly import analysts, store
from src.weekly.ask import ASIDE, ASKED
from src.weekly.catalog import CAPTIVE, CATALOG, INSIDERS
from src.weekly.collect import keys
from src.weekly.layout import day_text
from src.weekly.model import Carry, Dram, Report, Signal, Source
from src.weekly.words import Words

DAILY = "state/prior_state.json"
RECORDS = timedelta(days=6)     # a status from the first days on record may be older than the records
EMPTY = ("fail", "warn")        # a source that failed, and one that answered without anything new
# “IDC PC forecast -2.4% to -11.3%” in the daily report is no range: the forecast was cut from the first to the second.
CUT = re.compile(r"\bforecast (?=-\d[\d.]*% to -\d)")


@dataclass
class Before:
    end: date                               # the last report covered the time up to this day
    statuses: dict[str, str]
    since: dict[str, Optional[date]]        # first day of that status, None if not known
    phase: int
    phase_since: Optional[date]
    alarm: int
    alarm_since: Optional[date]
    carry: Carry
    dram: Optional[Dram] = None
    stands: dict[str, str] = field(default_factory=dict)            # the sentence on where a signal stood
    turned: set[str] = field(default_factory=set)       # analyst houses that had turned (analysts.who)
    warned: Optional[date] = None                       # since when the peak warning stood
    known: set[str] = field(default_factory=set)        # stories the reader has seen
    brief: str = ""                                     # what the last report said
    sources: list[Source] = field(default_factory=list)
    daily: bool = False                                 # it was a daily report: the first weekly one follows it
    rules: int = 1                                      # version of the rules behind it (signals.RULES)

    def dated(self, now: list[Source]) -> list[Source]:
        """The sources of this run. One that is empty again keeps the day on which that began, so that a broken
        source cannot stay unnoticed for months."""
        old = {s.name: s.since or self.end for s in self.sources if s.health in EMPTY}
        return [replace(s, since=old.get(s.name)) if s.health in EMPTY else s for s in now]


def last(after: date, folder: Path = store.FOLDER, repo: Path = Path(".")) -> Before:
    """The weekly report that ended on `after`, else the daily report of that session.

    A newer report that was built but never sent does not count: the reader has
    not seen it.
    """
    path = store.path_of(after.isoformat(), folder)
    return from_weekly(*store.load(path)) if path.exists() else from_daily(after, repo)


def from_weekly(report: Report, words: Words, carry: Carry) -> Before:
    told = [words.headline] + [s.text for s in words.points]

    def stood(s: Signal) -> str:
        """For a week without a new figure or story. An old figure needs its date, the last share sale has one."""
        if s.reading:
            return s.reading if s.id == INSIDERS else f"{s.reading} (report of {day_text(report.period.end, weekday=False)})"
        return words.stands[s.id].text if s.id in words.stands else s.stand
    stands = {s.id: stood(s) for s in report.signals}
    return Before(
        end=report.period.end,
        statuses={s.id: s.status for s in report.signals}, since={s.id: s.since for s in report.signals},
        phase=report.phase, phase_since=report.phase_since,
        alarm=report.alarm_level, alarm_since=report.alarm_since, carry=carry,
        dram=report.dram, stands={i: text for i, text in stands.items() if text}, rules=report.rules,
        turned=analysts.who(report.crowds[0]) if report.crowds else set(), warned=report.warned,
        known={k for n in report.news for k in keys(n.title, n.url)}, brief=" ".join(told), sources=report.sources)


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
    """The daily report on the session of `after`. It went out on the day after it.

    Its scenarios and its signal on the US listing have no place in the weekly report.
    """
    run, state, status, since, begin = None, {}, {}, {}, None
    for run, day, state in _runs(repo, after + timedelta(days=1)):
        begin = begin or day
        for item in state.get("indicator_assessments", []):
            signal, now = item["id"], item["current_status"]
            if signal in CATALOG and status.get(signal) != now:
                since[signal] = day if signal in status else begin      # the first one on record has no known first day
                status[signal] = now
    if run is None:
        raise RuntimeError(f"no weekly report yet, and no daily report up to {after} in the history")

    alarm, phase, captive = (json.loads(_git(repo, "show", f"{run}:state/{name}_state.json"))
                             for name in ("tcb", "phase", "dhcr"))
    now = {item["id"]: item["current_status"] for item in state["indicator_assessments"] if item["id"] in CATALOG}
    now[CAPTIVE] = captive["current"]["status"]         # the daily report keeps this one apart
    seen = alarm["last_verdict"]["last_date"]           # both rules saw the closes up to this session
    began = phase.get("phase_5_detected_date_iso")
    saved = datetime.fromisoformat(state["saved_at_iso"]).replace(tzinfo=timezone.utc)
    read = {i.id for i in ASKED}
    notes = {item["id"]: f"Daily report of {day_text(saved.date())}: "
                         + CUT.sub("forecast cut from ", ASIDE.sub("", item["where_we_stand"]))
             for item in state["indicator_assessments"] if item["id"] in read and item.get("where_we_stand")}
    return Before(
        end=after, statuses=now,
        since={i: day if day > begin + RECORDS else None for i, day in since.items() if i in now},
        phase=int(phase["current_phase"]), phase_since=date.fromisoformat(began) if began else None,
        alarm=int(alarm["level"]), alarm_since=date.fromisoformat(alarm["level_since"]),
        carry=Carry(
            collected_at=saved, notes=notes,
            alarm={"level": int(alarm["level"]), "level_since": alarm["level_since"], "through": seen},
            phase={**phase, "through": seen}, captive=captive["current"]["position_score"]),
        daily=True)
