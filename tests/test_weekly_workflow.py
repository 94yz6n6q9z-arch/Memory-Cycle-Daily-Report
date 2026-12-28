"""The workflow files fit the rules in the code, and only one report is on at a time."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from src.weekly import start
from src.weekly.period import Period
from weekly_world import WEEK

FOLDER = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def workflow(name):
    text = (FOLDER / f"{name}.yml").read_text(encoding="utf-8")
    return yaml.load(text, Loader=yaml.BaseLoader), text


def hits(cron, moment):
    """Does this simple cron line start at `moment`? Knows lists, ranges and stars."""
    def fits(field, value):
        return field == "*" or any(int(p.split("-")[0]) <= value <= int(p.split("-")[-1]) for p in field.split(","))
    minute, hour, day, month, weekday = cron.split()
    return (fits(minute, moment.minute) and fits(hour, moment.hour) and fits(day, moment.day)
            and fits(month, moment.month) and fits(weekday, moment.isoweekday() % 7))


def starts(name, first, last):
    crons = [entry["cron"] for entry in workflow(name)[0]["on"]["schedule"]]
    moment, out = first, []
    while moment < last:
        if any(hits(cron, moment) for cron in crons):
            out.append(moment)
        moment += timedelta(minutes=1)
    return out


def test_a_start_every_hour_as_long_as_the_report_may_be_built():
    planned = starts("weekly", WEEK.opens, WEEK.closes)
    assert len(planned) == 74 and planned[0] - WEEK.opens == timedelta(minutes=17)
    assert all(b - a <= timedelta(hours=1) for a, b in zip(planned, planned[1:]))


def test_a_start_that_comes_hours_late_still_begins_soon_after_the_close():
    """GitHub was 10 hours late in the middle case, so attempts planned before the close count most."""
    planned = starts("weekly", WEEK.opens - timedelta(days=1), WEEK.closes)
    for late in range(0, 23 * 60, 7):
        begun = min(p for p in (p + timedelta(minutes=late) for p in planned) if p >= WEEK.opens)
        assert begun - WEEK.opens <= timedelta(hours=1), f"{late / 60:.1f} hours late"


def test_the_saver_has_several_starts_on_every_weekday():
    monday = datetime(2027, 1, 4, tzinfo=timezone.utc)
    for n in range(5):
        day = monday + timedelta(days=n)
        assert len(starts("weekly", datetime.combine(day, start.SAVER_FROM, timezone.utc), day + timedelta(days=1))) >= 3


def test_one_report_at_a_time():
    for name, job in (("fast_tier", "fast-tier"), ("deep_tier", "deep-tier")):
        assert workflow(name)[0]["jobs"][job]["if"] == \
            "vars.REPORT_CADENCE != 'weekly' || github.event_name == 'workflow_dispatch'"
    assert workflow("weekly")[0]["jobs"]["weekly"]["if"] == (
        "github.event_name == 'workflow_dispatch' || vars.REPORT_CADENCE == 'weekly' || vars.WEEKLY_TRIAL != ''")


def test_a_run_is_stopped_before_another_one_takes_over():
    minutes = int(workflow("weekly")[0]["jobs"]["weekly"]["timeout-minutes"])
    assert timedelta(minutes=minutes) < start.BUSY


def test_every_setting_of_the_daily_steps_is_passed_on():
    def settings(name, job):
        steps = workflow(name)[0]["jobs"][job]["steps"]
        return {key for step in steps if "python -m src." in step.get("run", "")
                for key, value in step.get("env", {}).items() if "secrets." in value}
    daily = settings("fast_tier", "fast-tier") | settings("deep_tier", "deep-tier")
    assert daily <= settings("weekly", "weekly")


def test_the_first_weekly_report_covers_a_normal_week():
    assert Period(WEEK.after, WEEK.end).missed == 0
