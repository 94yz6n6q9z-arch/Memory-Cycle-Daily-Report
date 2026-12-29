"""What the last report said: from its own file, or for the first weekly report from the daily one."""
import json
import subprocess
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import before, report, signals, store
from src.weekly.catalog import CATALOG, INSIDERS
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Source
from weekly_world import D, WEEK

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.mark.parametrize("name", ["2026-12-25", "2026-07-31"])
def test_a_report_comes_back_exactly_as_it_was_saved(name, tmp_path):
    first = store.load(SAMPLES / f"{name}.json")
    path = store.save(*first, tmp_path)
    assert path.name == f"report_{name}.json" and store.load(path) == first


def test_nine_reports_are_kept(tmp_path):
    page, words, carry = store.load(SAMPLES / "2026-12-25.json")
    (tmp_path / "sent.json").write_text("{}")
    for n in range(11):
        page.period = type(page.period)(D("2027-01-01"), D(f"2027-01-{10 + n}"))
        store.save(page, words, carry, tmp_path)
    assert [p.name[-7:-5] for p in store.reports(tmp_path)] == [str(n) for n in range(12, 21)]
    assert (tmp_path / "sent.json").exists()


def test_the_next_report_starts_where_the_last_one_ended(tmp_path, monkeypatch):
    page, words = world.finished(tmp_path, monkeypatch)
    outcome_carry = world.before().carry
    store.save(page, words, outcome_carry)
    got = before.last(WEEK.end)
    assert got.end == WEEK.end and got.statuses == {s.id: s.status for s in page.signals}
    assert got.statuses["t4_capex_slashed"] == FIRED and got.since["t4_capex_slashed"] == D("2027-01-07")
    assert (got.phase, got.alarm, got.alarm_since) == (5, 3, D("2026-07-31")) and got.carry == outcome_carry
    assert got.turned == set(page.crowds[0].turned) == {"Morgan Stanley"} and got.rules == page.rules == signals.RULES
    assert got.dram == page.dram and got.known
    assert got.brief == ("Memory prices fell a little further. Demand: buyers of memory chips are waiting. "
                         "Cycle: the decline goes on.")


def test_the_next_report_can_say_where_each_signal_stood():
    """An old figure is printed with its date, or it would read like a new one."""
    page, words, carry = store.load(SAMPLES / "2026-12-25.json")
    stands = before.from_weekly(page, words, carry).stands
    assert stands["t2_pe_compressed"] == f"{page.signal('t2_pe_compressed').reading} (report of 25 Dec)"
    assert stands[INSIDERS] == page.signal(INSIDERS).reading and " on 16 Oct" in stands[INSIDERS]       # has a date already
    assert stands["t4_layoffs"] == words.stands["t4_layoffs"].text and len(stands) == 25
    kept = replace(page, signals=[replace(s, stand="Known for long.") if s.id == "t4_layoffs" else s for s in page.signals])
    silent = replace(words, stands={i: s for i, s in words.stands.items() if i != "t4_layoffs"})
    assert before.from_weekly(kept, silent, carry).stands["t4_layoffs"] == "Known for long."


def test_a_source_that_stays_empty_keeps_the_day_it_began():
    """The SEC feed of the daily report failed for four and a half months, and every mail only said "FAIL"."""
    source = lambda name, health, since=None: Source(name, "rss", health, since=since)
    last = world.before(sources=[source("A", "fail", D("2026-12-04")), source("B", "warn"), source("C", "ok"), source("D", "quiet")])
    now = last.dated([source("A", "warn"), source("B", "fail"), source("C", "fail"), source("D", "warn"), source("E", "fail")])
    assert [(s.name, s.since) for s in now] == [
        ("A", D("2026-12-04")), ("B", WEEK.after), ("C", None), ("D", None), ("E", None)]
    assert last.dated([source("A", "ok")])[0].since is None             # it answers again: a later gap counts anew


def test_an_assessment_without_news_keeps_its_date(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    last = world.before()
    last.carry.notes["t2_ltas_signed"] = "Assessment of Fri 11 Dec 2026: Contracts hold."
    from types import SimpleNamespace as NS
    from src.weekly.writer import Note
    notes = {"t2_ltas_signed": Note(last.carry.notes["t2_ltas_signed"]), "t4_layoffs": Note("No job cuts."),
             "t3_relative_strength": Note("computed")}
    kept = report.carry(WEEK, last, world.harvest(pe={"Micron": 4.0}), NS(notes=notes, alarm={}, phase={}, captive=NS(score=52)))
    assert kept.notes == {"t2_ltas_signed": "Assessment of Fri 11 Dec 2026: Contracts hold.",
                          "t4_layoffs": "Assessment of Fri 8 Jan 2027: No job cuts."}
    assert kept.pe == {"Micron": 4.0} and kept.pe_day == WEEK.end and kept.captive == 52


# ------------------------------------------------------ from the daily report

@pytest.fixture
def history(tmp_path):
    """A repository in which the daily report saved its state from 1 to 28 December 2026."""
    def git(*command, day="2026-12-01"):
        moment = f"{day}T14:05:00+00:00"
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false",
                        *command], check=True, capture_output=True, env={"GIT_AUTHOR_DATE": moment, "GIT_COMMITTER_DATE": moment,
                                                                        "PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    git("init", "-q", "-b", "main")
    (tmp_path / "state").mkdir()

    def run(day, without=None, **statuses):
        state = world.daily_state(day, **statuses)
        state["indicator_assessments"] = [a for a in state["indicator_assessments"] if a["id"] != without]
        next(a for a in state["indicator_assessments"] if a["id"] == "t1_demand_destruction")["where_we_stand"] = (
            "IDC PC forecast -2.4% to -11.3% for 2026.")
        files = {"prior_state": state, "dhcr_state": {"current": {"status": NOT_FIRED, "position_score": 52}},
                 "phase_state": {"current_phase": 5, "phase_5_detected_date_iso": "2026-08-08"},
                 "tcb_state": {"level": 3, "level_since": "2026-07-31", "last_verdict": {"last_date": "2026-12-18"}}}
        for name, content in files.items():
            (tmp_path / "state" / f"{name}.json").write_text(json.dumps(content))
        git("add", "-A", day=day)
        git("commit", "-q", "-m", day, day=day)
    run("2026-12-01", t2_ltas_signed=FIRED, without="t3_capex_plateau")
    run("2026-12-15", t2_ltas_signed=FIRED, t1_spot_decline=PARTIAL)
    run("2026-12-19", t2_ltas_signed=FIRED, t1_spot_decline=PARTIAL, t4_layoffs=PARTIAL)
    run("2026-12-21", t2_ltas_signed=FIRED, t1_spot_decline=FIRED)
    return tmp_path


def test_the_first_weekly_report_compares_itself_with_the_daily_one(history, tmp_path):
    got = before.last(D("2026-12-18"), folder=tmp_path / "none", repo=history)
    assert got.end == D("2026-12-18") and set(got.statuses) == set(CATALOG) and world.LISTING not in got.since
    # The report of Saturday the 19th was the one on Friday's session. The one of the 21st came later.
    assert got.statuses["t1_spot_decline"] == PARTIAL and got.since["t1_spot_decline"] == D("2026-12-15")
    assert got.since["t4_layoffs"] == D("2026-12-19")
    assert got.since["t2_ltas_signed"] is None              # older than the records
    assert got.since["t3_capex_plateau"] is None            # new on the 15th, so nothing had changed on that day
    assert got.carry.collected_at == datetime(2026, 12, 19, 14, 0, 0, 123456, tzinfo=timezone.utc)
    assert got.carry.alarm == {"level": 3, "level_since": "2026-07-31", "through": "2026-12-18"}
    assert got.carry.phase["through"] == "2026-12-18" and got.carry.captive == 52
    assert got.carry.notes["t2_ltas_signed"] == "Daily report of Sat 19 Dec: Text about t2_ltas_signed."
    assert got.carry.notes["t1_demand_destruction"].endswith(": IDC PC forecast cut from -2.4% to -11.3% for 2026.")
    assert "t3_relative_strength" not in got.carry.notes    # computed anew every week


def test_without_any_earlier_report_the_run_stops(history, tmp_path):
    with pytest.raises(RuntimeError, match="no daily report up to 2026-11-01"):
        before.last(D("2026-11-01"), folder=tmp_path / "none", repo=history)
