"""The weekday saver: what a feed no longer shows on Friday is still in the report."""
import json
from datetime import datetime, timedelta, timezone

import pytest

import weekly_world as world
from src.weekly import saver
from src.weekly.start import SAVER

UTC = timezone.utc


@pytest.fixture
def feeds(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    asked, items = [], []
    monkeypatch.setattr(saver.dram, "fetch_prices", lambda log: log.missing("DRAM contract prices"))
    monkeypatch.setattr(saver.collect, "direct_feeds", lambda hours, log: asked.append(hours) or list(items))
    return asked, items


def test_one_file_per_day_since_the_last_one(feeds):
    asked, items = feeds
    monday = datetime(2027, 1, 4, 11, 47, tzinfo=UTC)
    items[:] = [world.item("SK Hynix raises HBM output", "2027-01-04", summary="More."), world.item("Old", "2026-12-30")]
    saver.save(monday)
    saved = json.loads((SAVER / "2027-01-04.json").read_text())
    assert [s["title"] for s in saved["stories"]] == ["SK Hynix raises HBM output"]
    assert saved["down"] == ["DRAM contract prices"]
    saver.save(monday + timedelta(days=1))
    assert asked == [96, 30]            # the first file looks back four days, the next one a day and the overlap


def test_the_report_gets_the_stories_since_the_last_one(feeds):
    _, items = feeds
    for day in (1, 4, 6):
        items[:] = [world.item(f"Story of {day} January", f"2027-01-0{day}")]
        saver.save(datetime(2027, 1, day, 12, tzinfo=UTC))
    got = saver.stories(datetime(2027, 1, 1, 22, 20, tzinfo=UTC))
    assert [s.title for s in got] == ["Story of 1 January", "Story of 4 January", "Story of 6 January"]
    assert got[0].published == datetime(2027, 1, 1, 9, tzinfo=UTC)      # sorted out by its time later on
    assert [s.title for s in saver.stories(datetime(2027, 1, 5, tzinfo=UTC))] == ["Story of 6 January"]


def test_files_are_kept_for_eight_weeks(feeds):
    SAVER.mkdir(parents=True)
    for day in ("2026-11-10", "2026-11-12"):
        (SAVER / f"{day}.json").write_text(json.dumps({"at": f"{day}T12:00:00+00:00", "stories": []}))
    saver.save(datetime(2027, 1, 6, 12, tzinfo=UTC))
    assert sorted(p.stem for p in SAVER.glob("*.json")) == ["2026-11-12", "2027-01-06"]
