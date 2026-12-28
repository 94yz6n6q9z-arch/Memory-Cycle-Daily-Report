"""The weekday saver: what a source no longer shows at the weekend is still in the report."""
import json
from datetime import datetime, timedelta, timezone

import pytest

import weekly_world as world
from src.weekly import saver
from src.weekly.start import NOTES, SAVER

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


# ---------------------------------------------------------------- broker notes

@pytest.fixture
def mirae(feeds, monkeypatch):
    """The page of Mirae Asset. `listed`: what it shows; an error instead if it does not answer."""
    asked, listed = [], []

    def fetch(days_back, limit):
        asked.append(days_back)
        if listed and isinstance(listed[0], Exception):
            raise listed[0]
        return listed[0] if listed and "error" in listed[0] else {"broker": "Mirae Asset Securities", "notes": list(listed)}
    monkeypatch.setattr(saver.korean_brokers, "fetch_mirae_notes", fetch)
    return asked, listed


def note(number, day):
    return {"title": f"SK Hynix {number}", "url": f"https://b/{number}", "listed_date_iso": day, "published_date_iso": "x",
            "extracted_text": "Text of the note.", "html_path": "state/cache/x.html", "rating": "Buy"}


def test_broker_notes_are_read_while_their_page_is_open(mirae, feeds):
    asked, listed = mirae
    listed[:] = [note(1, "2027-01-04")]
    monday = datetime(2027, 1, 3, 23, 17, tzinfo=UTC)               # Monday, 8:17 in Seoul
    saver.save(monday)
    saved = json.loads((NOTES / "2027-01-04.json").read_text())
    assert saved["notes"] == [{"title": "SK Hynix 1", "url": "https://b/1", "listed_date_iso": "2027-01-04",
                               "extracted_text": "Text of the note."}]
    assert feeds[0] == [] and not list(SAVER.glob("*.json"))        # the prices of Monday are not out yet

    saver.save(monday + timedelta(hours=2))                         # read already
    saver.save(datetime(2027, 1, 4, 12, 17, tzinfo=UTC))            # 21:17 in Seoul: closed
    listed.append(note(2, "2027-01-05"))
    saver.save(monday + timedelta(days=1))
    assert [n["url"] for n in json.loads((NOTES / "2027-01-05.json").read_text())["notes"]] == ["https://b/2"]
    assert asked == [26, 6]             # the first time three weeks, then from the last reading on, and some days more

    assert [len(r["notes"]) for r in saver.notes(monday)] == [1, 1]
    assert [r["notes"][0]["url"] for r in saver.notes(monday + timedelta(hours=1))] == ["https://b/2"]


def test_a_page_that_does_not_answer_is_asked_again_at_the_next_start(mirae):
    asked, listed = mirae
    tuesday = datetime(2027, 1, 5, 1, 17, tzinfo=UTC)
    for listed[:] in ([{"error": "Listing fetch failed: ConnectTimeout", "notes": []}], [ValueError("new page")]):
        saver.save(tuesday)
        assert not NOTES.exists() and saver.notes(tuesday) == []
    listed[:] = []
    saver.save(tuesday)                                             # it answers, but has nothing new
    assert saver.notes(tuesday) == [{"at": "2027-01-05T01:17:00+00:00", "notes": []}] and len(asked) == 3


def test_broker_notes_are_kept_for_three_weeks(mirae):
    NOTES.mkdir(parents=True)
    for day in ("2026-12-14", "2026-12-16"):
        (NOTES / f"{day}.json").write_text(json.dumps({"at": f"{day}T01:00:00+00:00", "notes": []}))
    saver.save(datetime(2027, 1, 5, 1, 17, tzinfo=UTC))
    assert sorted(p.stem for p in NOTES.glob("*.json")) == ["2026-12-16", "2027-01-05"]
