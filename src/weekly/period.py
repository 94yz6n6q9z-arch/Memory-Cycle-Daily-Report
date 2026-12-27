"""Which days a report covers, and whether one is due.

Every calculation of the weekly report gets its dates from here, never from the
computer's clock, so a report that is built late on Sunday still ends on Friday.

A period begins after the day the last sent report ended on. If a report was
missed, the next one simply covers two weeks.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

WEEKLY, DAILY = "weekly", "daily"

# Weekdays without trading. Signals never use these lists: they are computed
# from the prices that exist. The lists only tell a closed market from a
# missing price. Extend them every December.
US_CLOSED = {date.fromisoformat(d) for d in (
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31",
    "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
)}
KR_CLOSED = {date.fromisoformat(d) for d in (
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-02",
    "2026-05-01", "2026-05-05", "2026-05-25", "2026-06-03", "2026-07-17",
    "2026-08-17", "2026-09-24", "2026-09-25", "2026-10-05", "2026-10-09",
    "2026-12-25", "2026-12-31",
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-01", "2027-05-05",
    "2027-05-13", "2027-08-16", "2027-09-14", "2027-09-15", "2027-09-16",
    "2027-10-04", "2027-10-11", "2027-12-27", "2027-12-31",
)}
CLOSED = {"US": US_CLOSED, "KR": KR_CLOSED}
CALENDAR_UNTIL = date(2027, 12, 31)

READY = time(22, 0)              # UTC; New York closes at 20:00 or 21:00
DAILY_FROM = time(4, 0)          # UTC, on the day after the session
OPEN_FOR = timedelta(days=3, hours=2)    # weekly: Friday 22:00 until Tuesday 00:00


def is_session(day: date, market: str) -> bool:
    return day.weekday() < 5 and day not in CLOSED[market]


def last_session(day: date, market: str) -> date:
    """The last trading day on or before `day`."""
    while not is_session(day, market):
        day -= timedelta(days=1)
    return day


def sessions(after: date, until: date, market: str) -> list[date]:
    """Trading days after `after`, up to and including `until`."""
    days = (after + timedelta(days=n) for n in range(1, (until - after).days + 1))
    return [d for d in days if is_session(d, market)]


@dataclass(frozen=True)
class Period:
    after: date              # the last sent report ended on this day
    end: date                # Friday; in daily mode the last US trading day
    cadence: str = WEEKLY

    @property
    def key(self) -> str:
        """Name of the report in the list of sent reports."""
        return self.end.isoformat()

    @property
    def us_day(self) -> date:
        return last_session(self.end, "US")

    @property
    def kr_day(self) -> date:
        return last_session(self.end, "KR")

    @property
    def days(self) -> int:
        return (self.end - self.after).days

    @property
    def missed(self) -> int:
        """Reports that should have come out since the last one."""
        return max(0, round(self.days / 7) - 1) if self.cadence == WEEKLY else 0

    def contains(self, day: date) -> bool:
        return self.after < day <= self.end

    def closed(self, market: str) -> list[date]:
        """Weekdays of the period on which this market was closed."""
        return sorted(d for d in CLOSED[market] if self.contains(d) and d.weekday() < 5)


def friday_of(now: datetime) -> date:
    """The last Friday whose US session is over."""
    day = now.date() - timedelta(days=(now.weekday() - 4) % 7)
    return day if now >= _at(day, READY) else day - timedelta(days=7)


def due(now: datetime, cadence: str, sent: dict[str, str],
        last_end: Optional[date] = None) -> Optional[Period]:
    """The report to build now, or None.

    `sent` maps a report's key to its state. A report counts as handled when it
    was sent, and also while it is marked "sending": after a crash nobody knows
    whether the email went out, and a second one must never be automatic.
    `last_end` is the day the last sent report ended on.
    """
    now = now.astimezone(timezone.utc)
    if cadence == WEEKLY:
        end = friday_of(now)
        opens, closes = _at(end, READY), _at(end, READY) + OPEN_FOR
        after = last_end or end - timedelta(days=7)
    else:
        end = last_session((now - timedelta(days=1)).date(), "US")
        opens = _at(end + timedelta(days=1), DAILY_FROM)
        closes = opens + timedelta(days=1)
        after = last_end or last_session(end - timedelta(days=1), "US")
    if not opens <= now < closes or end.isoformat() in sent or after >= end:
        return None
    return Period(after, end, cadence)


def _at(day: date, clock: time) -> datetime:
    return datetime.combine(day, clock, timezone.utc)
