"""Decides what a start of the weekly workflow has to do. Costs nothing.

GitHub starts scheduled jobs late, and now and then not at all. So the workflow
has a timer for every hour: the first start after Friday 22:00 UTC builds the
report, the later ones find it sent and stop. This runs before anything is installed
and needs only the standard library.

Nobody is told about a delay that solves itself. An issue is opened once per
report if nothing was sent by Sunday noon, if the tries are used up, or if it
is not certain that the email went out.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from src.weekly import records
from src.weekly.period import WEEKLY, due, latest

PREVIEW, SEND = "preview", "send"           # the choices of a start by hand
SAVER = records.FOLDER / "saver"
SAVER_FROM = time(10, 30)                   # UTC, when TrendForce has the prices of the day
# Since 23 December 2026 Mirae Asset answers visitors from abroad only on Korean working days
# from 7:30 to 18:00. The report is built at the weekend, so its notes are read on weekdays.
KOREA = timezone(timedelta(hours=9))
NOTES = SAVER / "notes"
NOTES_FROM, NOTES_TO = time(7, 35), time(17, 45)
BUSY = timedelta(hours=2, minutes=45)       # the workflow stops a run after two and a half hours
UNSURE = timedelta(hours=1)
SUNDAY_NOON = timedelta(days=1, hours=14)   # after the opening on Friday 22:00 UTC
LAST_TRIAL = date(2027, 1, 1)               # two trials are agreed: the reports up to this Friday


@dataclass(frozen=True)
class Plan:
    job: str = "nothing"                    # nothing, saver or report
    why: str = ""
    alarm: str = ""                         # title of an issue; one title is opened only once
    advice: str = ""                        # its text


def day_due(now: datetime) -> bool:
    return now.weekday() < 5 and now.time() >= SAVER_FROM and not (SAVER / f"{now:%Y-%m-%d}.json").exists()


def notes_due(now: datetime) -> bool:
    korea = now.astimezone(KOREA)
    return (korea.weekday() < 5 and NOTES_FROM <= korea.time() < NOTES_TO
            and not (NOTES / f"{korea:%Y-%m-%d}.json").exists())


def decide(now: datetime, wish: str = "", cadence: str = "daily", trial: bool = False) -> Plan:
    if wish:
        return Plan("report", f"started by hand: {wish}")
    if cadence != WEEKLY and not trial:
        return Plan(why="the daily report is on")

    period = latest(now, WEEKLY, records.went_out())
    over = cadence != WEEKLY and period.end > LAST_TRIAL
    entry = records.sent().get(period.key, {})
    state = entry.get("state", "")
    age = now - datetime.fromisoformat(entry["at"]) if entry else timedelta(0)
    if state == "sending" and age >= UNSURE:
        return Plan(why="it is not certain that the email went out",
                    alarm=f"Weekly report {period.key}: did it arrive?",
                    advice="The report is saved, but the run ended while the email was being sent. If it did not "
                           "arrive, start the workflow “Weekly report” by hand with “send”. That costs nothing.")
    if due(now, WEEKLY, records.went_out()) and not over:
        late = now >= period.opens + SUNDAY_NOON
        alarm = f"Weekly report {period.key}: not sent yet" if late else ""
        advice = (f"Last state: {state or 'not started'}{', ' + entry['why'] if entry.get('why') else ''}. "
                  "The workflow goes on trying until Monday night. Details are in the log of its last run.")
        if state == "building" and age < BUSY:
            return Plan(why="another run is at work on it")
        if state != "failed" and not records.may_try(period.key):
            return Plan(why="the tries or the money for this report are used up",
                        alarm=f"Weekly report {period.key}: not sent yet",
                        advice=advice.replace("goes on trying until Monday night", "has stopped trying"))
        return Plan("report", f"the report of {period.key} is due", alarm, advice if late else "")
    if day_due(now):
        return Plan("saver", "the prices and headlines of today are not saved yet")
    if notes_due(now):
        return Plan("saver", "the broker notes of today are not read yet")
    return Plan(why="the trial is over" if over else f"the report of {period.key} is {state or 'not due'}")


def main() -> None:
    """Called by the workflow, which passes the answer on to the next steps."""
    ask = os.environ.get
    plan = decide(datetime.now(timezone.utc), ask("WISH", ""), ask("REPORT_CADENCE") or "daily",
                  (ask("WEEKLY_TRIAL") or "").lower() in ("true", "yes", "on", "1"))
    print(f"{plan.job}: {plan.why}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        out.writelines(f"{name}={getattr(plan, name)}\n" for name in ("job", "alarm", "advice"))


if __name__ == "__main__":
    main()
