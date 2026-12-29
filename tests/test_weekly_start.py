"""The start check: once per week, never twice, and an alarm only when somebody has to act."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from src.weekly import records, start
from src.weekly.start import decide

KEY = "2027-01-08"


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


FRIDAY = at("2027-01-08T22:17")


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def meter(usd):
    return NS(total=usd, bill={"news": usd}, late=0.0)


def saver_done(now):
    """What was due is saved."""
    start.NOTES.mkdir(parents=True, exist_ok=True)
    if start.notes_due(now):
        (start.NOTES / f"{now.astimezone(start.KOREA):%Y-%m-%d}.json").write_text("{}")
    if start.day_due(now):
        (start.SAVER / f"{now:%Y-%m-%d}.json").write_text("{}")


def weekly(now, **more):
    return decide(now, cadence="weekly", **more)


def test_nothing_happens_while_the_daily_report_is_on():
    now = at("2027-01-04T00:17")
    while now < at("2027-01-11T00:17"):
        assert decide(now).job == "nothing"
        now += timedelta(hours=1)


def test_the_first_start_after_friday_evening_builds_the_report():
    assert weekly(at("2027-01-08T21:59")).job == "saver"
    saver_done(FRIDAY)
    assert weekly(at("2027-01-08T21:59")).job == "nothing"
    assert weekly(FRIDAY).job == "report"
    records.mark(KEY, "building", FRIDAY)
    assert weekly(FRIDAY + timedelta(hours=1)).job == "nothing"         # a second start stays away
    records.mark(KEY, "sending", FRIDAY)
    assert weekly(FRIDAY + timedelta(minutes=30)) == start.Plan(why=f"the report of {KEY} is sending")
    records.mark(KEY, "sent", FRIDAY)
    assert weekly(at("2027-01-09T09:17")).job == "nothing"
    assert weekly(at("2027-01-15T22:17")).job == "report"               # and the next week


def test_the_trial_ends_by_itself():
    """Two emails are agreed. After them only the weekday saver goes on, so a later switch misses nothing."""
    assert decide(at("2026-12-28T17:17"), trial=True).job == "report"
    records.mark("2026-12-25", "sent", at("2026-12-28T17:40"))
    assert decide(at("2027-01-01T22:17"), trial=True).job == "report"
    records.mark("2027-01-01", "sent", at("2027-01-01T22:40"))
    assert decide(at("2027-01-06T11:17"), trial=True).job == "saver"
    assert decide(FRIDAY, trial=True).job == "saver"
    saver_done(FRIDAY)
    assert decide(FRIDAY, trial=True) == start.Plan(why="the trial is over")
    assert weekly(FRIDAY).job == "report"                               # unless the weekly report is switched on


def test_a_run_that_was_cut_off_or_had_to_wait_is_tried_again():
    records.mark(KEY, "building", FRIDAY)
    assert weekly(FRIDAY + start.BUSY).job == "report"
    for state in ("waiting", "error", "failed"):
        records.mark(KEY, state, FRIDAY)
        assert weekly(FRIDAY + timedelta(hours=1)).job == "report"


def test_tries_end_when_the_money_for_the_report_is_used_up():
    for n in range(3):
        records.mark(KEY, "building", FRIDAY)
        records.note_cost(meter(0.60), KEY, "weekly", "error", FRIDAY)
        records.mark(KEY, "error", FRIDAY)
    assert weekly(FRIDAY + timedelta(hours=3)).job == "report"          # $1.80 so far
    records.mark(KEY, "building", FRIDAY)                               # this one was cut off: counts $1
    late = weekly(FRIDAY + timedelta(hours=9))
    assert late.job == "nothing" and late.alarm == f"Weekly report {KEY}: not sent yet"
    assert "has stopped trying" in late.advice


def test_many_free_tries_are_allowed_but_not_endless():
    for n in range(records.TRIES):
        assert records.may_try(KEY)
        records.mark(KEY, "building", FRIDAY)
        records.note_cost(meter(0.0), KEY, "weekly", "waiting", FRIDAY)
        records.mark(KEY, "waiting", FRIDAY)
    assert not records.may_try(KEY)


def test_a_preview_does_not_count_as_a_try():
    for _ in range(5):
        records.note_cost(meter(0.45), KEY, "preview", "built", FRIDAY)
    assert records.may_try(KEY) and records.spent_on(KEY) == []
    assert records.spent(FRIDAY) == pytest.approx(2.25)


def test_no_word_about_a_delay_before_sunday_noon():
    records.mark(KEY, "building", FRIDAY)
    records.mark(KEY, "waiting", FRIDAY, why="no Google search was answered")
    assert weekly(at("2027-01-10T11:59")).alarm == ""
    noon = weekly(at("2027-01-10T12:00"))
    assert noon.job == "report" and noon.alarm == f"Weekly report {KEY}: not sent yet"
    assert "waiting, no Google search was answered" in noon.advice
    assert weekly(at("2027-01-12T00:17")).alarm == ""                   # Tuesday: the next report covers both


def test_an_unclear_end_is_reported_and_never_repaired_by_itself():
    records.mark(KEY, "sending", FRIDAY)
    for hours in (1, 30, 90):
        plan = weekly(FRIDAY + timedelta(hours=hours))
        assert plan.job == "nothing" and plan.alarm == f"Weekly report {KEY}: did it arrive?"


def test_a_start_by_hand_always_runs():
    records.mark(KEY, "sent", FRIDAY)
    for wish in ("preview", "send"):
        assert decide(FRIDAY, wish=wish).job == "report"


def test_the_saver_runs_once_on_weekdays():
    jobs = {}
    records.mark("2027-01-01", "sent", at("2027-01-01T22:40"))
    now = at("2027-01-04T00:17")
    while now < at("2027-01-08T22:00"):
        if weekly(now).job == "saver":
            jobs.setdefault(now.date(), []).append(now.hour)
            saver_done(now)
        now += timedelta(hours=1)
    assert len(jobs) == 5 and list(jobs.values()) == [[0, 11, 23], [11, 23], [11, 23], [11, 23], [11]]


def test_broker_notes_are_read_only_while_their_page_is_open():
    """Mirae Asset lets visitors from abroad in on Korean working days from 7:30 to 18:00, which is 22:30 to 9:00 UTC."""
    records.mark("2027-01-01", "sent", at("2027-01-01T22:40"))
    open_at = [now for now in (at("2027-01-03T00:17") + timedelta(hours=n) for n in range(7 * 24)) if start.notes_due(now)]
    assert open_at[0] == at("2027-01-03T23:17") and open_at[-1] == at("2027-01-08T08:17")       # Monday to Friday in Seoul
    assert {now.hour for now in open_at} == {23, *range(9)} and len(open_at) == 5 * 10
    assert not start.notes_due(at("2027-01-05T22:30")) and start.notes_due(at("2027-01-05T22:35"))
    assert start.notes_due(at("2027-01-05T08:44")) and not start.notes_due(at("2027-01-05T08:45"))
    assert weekly(at("2027-01-05T01:17")) == start.Plan("saver", "the broker notes of today are not read yet")
    saver_done(at("2027-01-05T01:17"))
    assert weekly(at("2027-01-05T02:17")).job == "nothing"
    assert decide(at("2027-01-06T02:17")).job == "nothing"              # and never while only the daily report is on


def test_costs_are_kept_for_a_year():
    records.note_cost(meter(0.40), "2025-12-26", "weekly", "built", FRIDAY - timedelta(days=400))
    records.note_cost(meter(0.10), KEY, "weekly", "waiting", FRIDAY - timedelta(hours=1))
    records.note_cost(NS(total=0.44444, bill={"news": 0.2, "writing": 0.24444}, late=0.05), KEY, "weekly", "built", FRIDAY)
    assert [r["outcome"] for r in records.costs()] == ["waiting", "built"]
    assert records.costs()[1]["steps"] == {"news": 0.2, "writing": 0.2444} and records.costs()[1]["perhaps_more"] == 0.05
    assert records.spent_on(KEY) == [0.10, 0.4444] and records.spent(FRIDAY) == pytest.approx(0.5444)


def test_the_workflow_gets_its_answer_without_any_installed_package(tmp_path, monkeypatch):
    repo, out = Path(start.__file__).resolve().parents[2], tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("REPORT_CADENCE", "")
    monkeypatch.setenv("WISH", "preview")
    done = subprocess.run([sys.executable, "-I", "-S", "-B", "-c",
                           f"import sys; sys.path.insert(0, {str(repo)!r}); import src.weekly.start as s; s.main()"],
                          capture_output=True, text=True)
    assert done.stdout == "report: started by hand: preview\n", done.stderr
    assert out.read_text() == "job=report\nalarm=\nadvice=\n"
    assert json.dumps(records.sent()) == "{}"
