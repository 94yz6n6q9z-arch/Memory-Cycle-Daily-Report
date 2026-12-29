"""Keeps on weekdays what the report cannot get at the weekend, without paid services or email.

TrendForce shows only the DRAM prices of the day, some news feeds hold only their
last stories, and the page of Mirae Asset is closed to visitors from abroad at the
weekend. Google News answers the same search differently from one minute to the next,
so the steps of analyst houses are searched for every day as well: a headline that is
missing once is there the next time. One file per day in state/weekly/saver, kept for
eight weeks; the broker notes in its folder notes, kept for three.

The AI reads a new broker note at once, for about a cent, and only what it took from
the note is saved. The text belongs to the broker, and the repository is public.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from src.analysis import digester
from src.data import korean_brokers
from src.data.news import NewsItem
from src.weekly import collect, dram, houses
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
    calls = log.attempt("searches for analyst houses", lambda: collect.analyst_calls(since, now, log), [])
    calls = [call for call in collect.each_once(calls, since, now) if houses.names_both(call)]
    SAVER.mkdir(parents=True, exist_ok=True)
    (SAVER / f"{now:%Y-%m-%d}.json").write_text(json.dumps({
        "at": now.isoformat(timespec="seconds"), "down": log.down,
        **{kind: [{"title": s.title, "url": s.url, "source": s.source, "published": s.published.isoformat(),
                   "summary": s.summary} for s in items] for kind, items in (("stories", stories), ("calls", calls))}},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for old in files:
        if old.stem < f"{now - KEEP:%Y-%m-%d}":
            old.unlink()
    logger.info(f"saver: {len(stories)} stories and {len(calls)} headlines on analyst houses since {since:%d %b %H:%M}, "
                f"not reached: {log.down or 'none'}")


def save_notes(now: datetime) -> None:
    """What the AI takes from the new notes of Mirae Asset, in the form of the overnight job.

    If the page cannot be read, there is no file, and the next start tries again. A note the AI
    did not answer about is asked for again on the next day.
    """
    old = {path: json.loads(path.read_text(encoding="utf-8")) for path in sorted(NOTES.glob("*.json"))}
    last = max((datetime.fromisoformat(reading["at"]) for reading in old.values()), default=now - KEEP_NOTES)
    try:
        found = korean_brokers.fetch_mirae_notes(days_back=(now - last).days + NOTES_BACK, limit=MOST_NOTES)
    except Exception as error:
        found = {"error": repr(error)}
    if found.get("error"):
        logger.warning(f"broker notes: {found['error']}")
        return
    for note in found["notes"]:
        if note["html_path"]:
            Path(note["html_path"]).unlink(missing_ok=True)     # the shared step keeps a copy of the page
    known = collect.broker_notes_read() | {note["raw_url"] for reading in old.values() for note in reading["notes"]}
    fresh = [{**note, "published_date_iso": note["listed_date_iso"]} for note in found["notes"] if note["url"] not in known]
    read = [digest.to_dict() for digest in digester.digest_korean_broker_notes([{"broker": found["broker"], "notes": fresh}])]
    NOTES.mkdir(parents=True, exist_ok=True)
    (NOTES / f"{now.astimezone(KOREA):%Y-%m-%d}.json").write_text(json.dumps(
        {"at": now.isoformat(timespec="seconds"), "notes": read}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for path in old:
        if path.stem < f"{now - KEEP_NOTES:%Y-%m-%d}":
            path.unlink()
    logger.info(f"broker notes: {len(fresh)} new, {len(read)} read")


def notes(since: datetime) -> list[dict]:
    """Every reading since the last report, with the notes that were new then."""
    readings = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(NOTES.glob("*.json"))]
    return [reading for reading in readings if datetime.fromisoformat(reading["at"]) >= since]


def stories(since: datetime, kind: str = "stories") -> list[NewsItem]:
    """Everything saved from the day of the last report on. Repeats are sorted out later."""
    out = []
    for path in sorted(SAVER.glob("*.json")):
        if path.stem >= f"{since:%Y-%m-%d}":
            out += [NewsItem(s["title"], s["url"], s["source"], datetime.fromisoformat(s["published"]), s["summary"])
                    for s in json.loads(path.read_text(encoding="utf-8")).get(kind, [])]
    return out


def calls(since: datetime) -> list[NewsItem]:
    """The headlines on analyst houses."""
    return stories(since, "calls")
