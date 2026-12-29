"""The weekday saver: what a source no longer shows at the weekend is still in the report."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import collect, saver
from src.weekly.start import NOTES, SAVER

UTC = timezone.utc


@pytest.fixture
def feeds(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    asked, items = [], []
    monkeypatch.setattr(saver.dram, "fetch_prices", lambda log: log.missing("DRAM contract prices"))
    monkeypatch.setattr(saver.collect, "direct_feeds", lambda hours, log: asked.append(hours) or list(items))
    monkeypatch.setattr(saver.collect, "analyst_calls", lambda since, now, log: [])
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


def test_headlines_on_analyst_houses_are_saved_every_day(feeds, monkeypatch):
    """29 December 2026: Raymond James's cut of Micron stood in the answer of 01:23 and was missing in the one of 01:29."""
    found = lambda title, day: world.item(f"{title} - Moomoo", day, "Google News (Micron price target)")
    answers = {4: [found("Raymond James Adjusts Price Target on Micron to $990", "2027-01-04"), found("Micron opens a plant", "2027-01-04")],
               5: [found("UBS cuts Micron target", "2027-01-05"), found("UBS cuts Micron target", "2026-12-20")], 6: RuntimeError("503")}

    def search(since, now, log):
        if isinstance(answers[now.day], Exception):
            raise answers[now.day]
        return answers[now.day]
    monkeypatch.setattr(saver.collect, "analyst_calls", search)
    SAVER.mkdir(parents=True)
    (SAVER / "2027-01-01.json").write_text(json.dumps({"at": "2027-01-01T12:00:00+00:00", "stories": []}))     # as before 29 December
    for day in answers:
        saver.save(datetime(2027, 1, day, 12, tzinfo=UTC))
    begin = datetime(2027, 1, 1, 22, 20, tzinfo=UTC)
    assert [collect.headline(s) for s in saver.calls(begin)] == [
        ("Raymond James Adjusts Price Target on Micron to $990", "Moomoo"), ("UBS cuts Micron target", "Moomoo")]
    assert saver.stories(begin) == []                                   # they would cost money as news
    assert json.loads((SAVER / "2027-01-06.json").read_text())["down"][-1] == "searches for analyst houses"


def test_files_are_kept_for_eight_weeks(feeds):
    SAVER.mkdir(parents=True)
    for day in ("2026-11-10", "2026-11-12"):
        (SAVER / f"{day}.json").write_text(json.dumps({"at": f"{day}T12:00:00+00:00", "stories": []}))
    saver.save(datetime(2027, 1, 6, 12, tzinfo=UTC))
    assert sorted(p.stem for p in SAVER.glob("*.json")) == ["2026-11-12", "2027-01-06"]


# ---------------------------------------------------------------- broker notes

TEXT = "The text belongs to the broker. " * 10


@pytest.fixture
def mirae(feeds, monkeypatch):
    """The page of Mirae Asset. `listed`: what it shows; an error instead if it does not answer."""
    monkeypatch.setattr(saver.digester, "client", world.AI())
    asked, listed = [], []

    def fetch(days_back, limit):
        asked.append(days_back)
        if listed and isinstance(listed[0], Exception):
            raise listed[0]
        return listed[0] if listed and "error" in listed[0] else {"broker": "Mirae Asset Securities", "notes": list(listed)}
    monkeypatch.setattr(saver.korean_brokers, "fetch_mirae_notes", fetch)
    return asked, listed


def note(number, day):
    copy = Path("state/cache/broker_html") / f"{number}.html"
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(TEXT)
    return {"title": f"SK Hynix {number}", "url": f"https://b/{number}", "listed_date_iso": day, "published_date_iso": "x",
            "extracted_text": TEXT, "html_path": str(copy), "rating": "Buy"}


def test_broker_notes_are_read_while_their_page_is_open(mirae, feeds):
    asked, listed = mirae
    listed[:] = [note(1, "2027-01-04")]
    monday = datetime(2027, 1, 3, 23, 17, tzinfo=UTC)               # Monday, 8:17 in Seoul
    saver.save(monday)
    saved = json.loads((NOTES / "2027-01-04.json").read_text())
    assert [(n["title"], n["raw_url"], n["published_date_iso"], n["key_quotes"]) for n in saved["notes"]] == [
        ("SK Hynix 1", "https://b/1", "2027-01-04", ["HBM demand stays firm"])]
    assert feeds[0] == [] and not list(SAVER.glob("*.json"))        # the prices of Monday are not out yet

    saver.save(monday + timedelta(hours=2))                         # read already
    saver.save(datetime(2027, 1, 4, 12, 17, tzinfo=UTC))            # 21:17 in Seoul: closed
    listed.append(note(2, "2027-01-05"))
    saver.save(monday + timedelta(days=1))
    assert [n["raw_url"] for n in json.loads((NOTES / "2027-01-05.json").read_text())["notes"]] == ["https://b/2"]
    assert asked == [26, 6]             # the first time three weeks, then from the last reading on, and some days more

    assert [len(r["notes"]) for r in saver.notes(monday)] == [1, 1]
    assert [r["notes"][0]["raw_url"] for r in saver.notes(monday + timedelta(hours=1))] == ["https://b/2"]


def test_the_text_of_a_broker_note_is_not_saved(mirae):
    """The repository is public. Only what the AI took from the note is kept, as the overnight job keeps it."""
    mirae[1][:] = [note(1, "2027-01-04")]
    saver.save(datetime(2027, 1, 4, 1, 17, tzinfo=UTC))
    saved = [p for p in Path("state").rglob("*") if p.is_file()]
    assert NOTES / "2027-01-04.json" in saved and not [p for p in saved if TEXT[:30] in p.read_text() or p.suffix == ".html"]


def test_a_note_the_daily_report_has_read_is_not_paid_for_again(mirae, monkeypatch):
    folder = Path("state/digests/2026-12-31")
    folder.mkdir(parents=True)
    (folder / "broker_Mirae.json").write_text(json.dumps(
        {"source_type": "korean_broker_pdf", "raw_url": "https://b/1", "published_date_iso": "2026-12-31"}))
    mirae[1][:] = [note(1, "2026-12-31"), note(2, "2027-01-04")]
    monkeypatch.setattr(saver.digester, "client", ai := world.AI())
    monday = datetime(2027, 1, 4, 1, 17, tzinfo=UTC)
    saver.save(monday)
    assert [n["raw_url"] for n in saver.notes(monday)[0]["notes"]] == ["https://b/2"] and ai.kinds() == ["document"]


def test_a_note_the_ai_did_not_answer_about_is_asked_for_again_on_the_next_day(mirae, monkeypatch):
    mirae[1][:] = [note(1, "2027-01-04"), note(2, "2027-01-04")]
    for hours, fails, read in ((0, ("SK Hynix 2",), ["https://b/1"]), (24, (), ["https://b/2"]), (48, (), [])):
        monkeypatch.setattr(saver.digester, "client", world.AI(fails=fails))
        now = datetime(2027, 1, 4, 1, 17, tzinfo=UTC) + timedelta(hours=hours)
        saver.save(now)
        assert [n["raw_url"] for n in saver.notes(now)[-1]["notes"]] == read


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
