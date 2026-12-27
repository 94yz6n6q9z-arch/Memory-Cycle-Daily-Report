"""Tests for v3.47.1 (2026-12-27) — step 1 of the move to a weekly report.

  - A frozen run no longer blocks every later brief (fast_tier gate, step 4).
    The gate is Python inside fast_tier.yml, so the tests take it from there
    and run it against a fake Actions API.
  - Research runs twice a year; a start in between costs nothing.
  - The start-time test has no access to anything.
"""
import io
import json
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
RESEARCH = ("context_length_research.yml", "inference_arch_research.yml")


def _load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text())


def _crons(name):
    # YAML reads the key `on` as the boolean True.
    return [entry["cron"].split() for entry in _load(name)[True]["schedule"]]


def _gate_script():
    steps = _load("fast_tier.yml")["jobs"]["fast-tier"]["steps"]
    script = next(s["run"] for s in steps if s.get("id") == "gate")
    return script.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]


def _ago(**kwargs):
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def gate(tmp_path, monkeypatch):
    """Run the gate as run `me`; `active` maps status -> {run_number: started}."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (tmp_path / "state").mkdir()
    (tmp_path / "state/deep_tier_diagnostics.json").write_text(json.dumps({"run_date": today}))
    monkeypatch.chdir(tmp_path)

    def run(me, active=None, event="schedule", sent=(), api_error=None):
        (tmp_path / "state/brief_sent_dates.json").write_text(json.dumps({"dates": list(sent)}))
        out = tmp_path / "output"
        out.write_text("")
        for key, value in {
            "EVENT_NAME": event, "GH_RUN_NUMBER": str(me),
            "FORCE_RUN": "1" if event == "workflow_dispatch" else "",
            "WF_RUN_CONCLUSION": "success", "WF_RUN_NAME": "Deep Tier",
            "GH_API_TOKEN": "test", "GH_REPO": "owner/repo", "GITHUB_OUTPUT": str(out),
        }.items():
            monkeypatch.setenv(key, value)

        def fake_urlopen(request, timeout=None):
            if api_error:
                raise api_error
            status = request.full_url.split("status=")[1].split("&")[0]
            runs = [{"run_number": n, "run_started_at": t, "created_at": t}
                    for n, t in (active or {}).get(status, {}).items()]
            return io.BytesIO(json.dumps({"workflow_runs": runs}).encode())

        monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
        exec(compile(_gate_script(), "fast_tier_gate", "exec"), {"__name__": "__main__"})
        return "run=true" in out.read_text().splitlines()

    run.today = today
    return run


@pytest.mark.parametrize("status", ["in_progress", "queued"])
def test_october_block_does_not_happen_again(gate, status):
    """Run #787 stayed listed as active for five weeks and blocked every brief."""
    active = {"in_progress": {810: _ago(seconds=20)}}
    active.setdefault(status, {})[787] = "2026-10-07T12:00:00Z"
    assert gate(810, active)


def test_real_parallel_runs_still_send_one_email(gate):
    active = {"in_progress": {100: _ago(minutes=22), 101: _ago(minutes=9)},
              "queued": {102: _ago(minutes=1)}}
    assert [n for n in (100, 101, 102) if gate(n, active)] == [100]


def test_frozen_run_that_wakes_up_does_not_send_a_second_email(gate):
    active = {"in_progress": {100: _ago(hours=3), 101: _ago(minutes=10)}}
    assert [n for n in (100, 101) if gate(n, active)] == [101]


def test_frozen_run_that_wakes_up_alone_still_sends(gate):
    assert gate(100, {"in_progress": {100: _ago(hours=3)}})


def test_limit_leaves_room_for_the_longest_real_run(gate):
    """A run may wait for the one before it and then use its full time limit."""
    longest = 2 * _load("fast_tier.yml")["jobs"]["fast-tier"]["timeout-minutes"]
    active = {"in_progress": {100: _ago(minutes=longest), 101: _ago(minutes=1)}}
    assert not gate(101, active)


def test_manual_start_is_never_held_back(gate):
    active = {"in_progress": {100: _ago(minutes=5), 101: _ago(minutes=1)}}
    assert gate(101, active, event="workflow_dispatch")


def test_api_failure_does_not_block_the_brief(gate):
    assert gate(101, api_error=OSError("no network"))


def test_nothing_runs_twice_on_a_day_that_was_sent(gate):
    assert not gate(101, sent=[gate.today])


@pytest.mark.parametrize("name", RESEARCH)
def test_research_runs_in_april_and_october_only(name):
    (cron,) = _crons(name)
    assert cron[2:] == ["1", "4,10", "*"]


@pytest.mark.parametrize("module", ["context_length_llm_research", "inference_arch_llm_research"])
def test_research_guard_fits_the_half_yearly_rhythm(module):
    guard = __import__(f"src.data.{module}", fromlist=["x"]).STALENESS_GUARD_DAYS
    assert (date(2027, 1, 1) - date(2026, 10, 1)).days < guard      # a January start costs nothing
    assert (date(2027, 4, 1) - date(2026, 10, 1)).days - 7 > guard  # April runs, even a week off


def test_start_time_test_cannot_touch_anything():
    text = (WORKFLOWS / "start_time_test.yml").read_text()
    workflow = _load("start_time_test.yml")
    assert workflow["permissions"] == {}
    assert "secrets." not in text and "uses:" not in text and "python" not in text
    (cron,) = _crons("start_time_test.yml")
    assert cron[1:3] == ["*", "*"] and cron[3] == "1,12"  # every hour; pauses by itself on 31 January
