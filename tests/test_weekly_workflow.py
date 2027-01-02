"""The workflow files fit the rules in the code, and only one report is on at a time."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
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


def starts(name, first, last, late=timedelta(0)):
    """When the runs begin if GitHub is `late`. It keeps one start of each timer waiting, no more."""
    out = []
    for timer in (entry["cron"] for entry in workflow(name)[0]["on"]["schedule"]):
        moment = begun = first
        while moment < last:
            if moment >= begun and hits(timer, moment):
                begun = moment + late
                out.append(begun)
            moment += timedelta(minutes=1)
    return sorted(out)


def test_a_start_every_hour_as_long_as_the_report_may_be_built():
    planned = starts("weekly", WEEK.opens, WEEK.closes)
    assert len(planned) == 74 and planned[0] - WEEK.opens == timedelta(minutes=17)
    assert all(b - a <= timedelta(hours=1) for a, b in zip(planned, planned[1:]))


@pytest.mark.parametrize("hours", [0, 1.4, 5.5, 9.6, 14, 21.4, 23.5])
def test_a_start_that_comes_hours_late_still_begins_soon_after_the_close(hours):
    """GitHub was 10 hours late in the middle case, so attempts planned before the close count most. One timer for
    all hours would not do: most of its attempts would fall due while an older one waits, and be lost."""
    begun = starts("weekly", WEEK.opens - timedelta(days=1), WEEK.opens + timedelta(hours=2), timedelta(hours=hours))
    assert min(b for b in begun if b >= WEEK.opens) - WEEK.opens <= timedelta(hours=1)


def test_the_saver_has_several_starts_on_every_weekday():
    monday = datetime(2027, 1, 4, tzinfo=timezone.utc)
    for n in range(5):
        day = monday + timedelta(days=n)
        assert len(starts("weekly", datetime.combine(day, start.SAVER_FROM, timezone.utc), day + timedelta(days=1))) >= 3


def test_one_report_at_a_time():
    """Since 8 January 2027 the weekly one, unless the repository variable says daily."""
    for name, job in (("fast_tier", "fast-tier"), ("deep_tier", "deep-tier")):
        assert workflow(name)[0]["jobs"][job]["if"] == \
            "vars.REPORT_CADENCE == 'daily' || github.event_name == 'workflow_dispatch'"
    weekly = workflow("weekly")[0]["jobs"]["weekly"]
    assert weekly["if"] == "github.event_name == 'workflow_dispatch' || vars.REPORT_CADENCE != 'daily'"
    assert weekly["env"]["REPORT_CADENCE"] == "${{ vars.REPORT_CADENCE || 'weekly' }}" and "WEEKLY_TRIAL" not in weekly["env"]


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


def test_the_saver_can_ask_the_ai_but_not_send_an_email():
    saver, = (step for step in workflow("weekly")[0]["jobs"]["weekly"]["steps"] if "src.weekly.run saver" in step.get("run", ""))
    assert saver["env"] == {"ANTHROPIC_API_KEY": "${{ secrets.ANTHROPIC_API_KEY }}"}


def test_the_first_weekly_report_covers_a_normal_week():
    assert Period(WEEK.after, WEEK.end).missed == 0
