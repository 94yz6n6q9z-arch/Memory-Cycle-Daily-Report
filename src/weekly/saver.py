"""Keeps on weekdays what the report cannot get at the weekend, without AI, paid services or email.

TrendForce shows only the DRAM prices of the day, some news feeds hold only their
last stories, and the page of Mirae Asset is closed to visitors from abroad at the
weekend. One file per day in state/weekly/saver, kept for eight weeks; the broker
notes in its folder notes, kept for three.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from src.data import korean_brokers
from src.data.news import NewsItem
from src.weekly import collect, dram
from src.weekly.collect import OVERLAP, Log
from src.weekly.start import KOREA, NOTES, SAVER, day_due, notes_due

logger = logging.getLogger(__name__)

KEEP = timedelta(weeks=8)
LONGEST = timedelta(days=4)             # as far back as one file looks
KEEP_NOTES = timedelta(weeks=3)
NOTES_BACK = 5                          # days; a note missed on one day is found on the next
MOST_NOTES = 15                         # of one reading


def save(now: datetime) -> None:
    if day_due(now):
        save_day(now)
    if notes_due(now):
        save_notes(now)


def save_day(now: datetime) -> None:
    log = Log()
    dram.fetch_prices(log)
    files = sorted(SAVER.glob("*.json"))
    last = datetime.fromisoformat(json.loads(files[-1].read_text(encoding="utf-8"))["at"]) if files else now - LONGEST
    since = max(last - OVERLAP, now - LONGEST)
    stories = collect.each_once(collect.direct_feeds(collect.hours_since(since, now), log), since, now)
    SAVER.mkdir(parents=True, exist_ok=True)
    (SAVER / f"{now:%Y-%m-%d}.json").write_text(json.dumps({
        "at": now.isoformat(timespec="seconds"), "down": log.down,
        "stories": [{"title": s.title, "url": s.url, "source": s.source, "published": s.published.isoformat(),
                     "summary": s.summary} for s in stories]}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for old in files:
        if old.stem < f"{now - KEEP:%Y-%m-%d}":
            old.unlink()
    logger.info(f"saver: {len(stories)} stories since {since:%d %b %H:%M}, not reached: {log.down or 'none'}")


def save_notes(now: datetime) -> None:
    """The new notes of Mirae Asset. If its page cannot be read, there is no file, and the next start tries again."""
    old = {path: json.loads(path.read_text(encoding="utf-8")) for path in sorted(NOTES.glob("*.json"))}
    last = max((datetime.fromisoformat(reading["at"]) for reading in old.values()), default=now - KEEP_NOTES)
    try:
        found = korean_brokers.fetch_mirae_notes(days_back=(now - last).days + NOTES_BACK, limit=MOST_NOTES)
    except Exception as error:
        found = {"error": repr(error)}
    if found.get("error"):
        logger.warning(f"broker notes: {found['error']}")
        return
    known = {note["url"] for reading in old.values() for note in reading["notes"]}
    fresh = [{name: note[name] for name in ("title", "url", "listed_date_iso", "extracted_text")}
             for note in found["notes"] if note["url"] not in known]
    NOTES.mkdir(parents=True, exist_ok=True)
    (NOTES / f"{now.astimezone(KOREA):%Y-%m-%d}.json").write_text(json.dumps(
        {"at": now.isoformat(timespec="seconds"), "notes": fresh}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for path in old:
        if path.stem < f"{now - KEEP_NOTES:%Y-%m-%d}":
            path.unlink()
    logger.info(f"broker notes: {len(fresh)} new")


def notes(since: datetime) -> list[dict]:
    """Every reading since the last report, with the notes that were new then."""
    readings = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(NOTES.glob("*.json"))]
    return [reading for reading in readings if datetime.fromisoformat(reading["at"]) >= since]


def stories(since: datetime) -> list[NewsItem]:
    """Everything saved from the day of the last report on. Repeats are sorted out later."""
    out = []
    for path in sorted(SAVER.glob("*.json")):
        if path.stem >= f"{since:%Y-%m-%d}":
            out += [NewsItem(s["title"], s["url"], s["source"], datetime.fromisoformat(s["published"]), s["summary"])
                    for s in json.loads(path.read_text(encoding="utf-8"))["stories"]]
    return out
