"""Keeps on weekdays what would be gone by Friday, without AI, paid services or email.

TrendForce shows only the DRAM prices of the day, and some news feeds hold only
their last stories. One file per day in state/weekly/saver, kept for eight weeks.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from src.data.news import NewsItem
from src.weekly import collect, dram
from src.weekly.collect import OVERLAP, Log
from src.weekly.start import SAVER

logger = logging.getLogger(__name__)

KEEP = timedelta(weeks=8)
LONGEST = timedelta(days=4)             # as far back as one file looks


def save(now: datetime) -> None:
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


def stories(since: datetime) -> list[NewsItem]:
    """Everything saved from the day of the last report on. Repeats are sorted out later."""
    out = []
    for path in sorted(SAVER.glob("*.json")):
        if path.stem >= f"{since:%Y-%m-%d}":
            out += [NewsItem(s["title"], s["url"], s["source"], datetime.fromisoformat(s["published"]), s["summary"])
                    for s in json.loads(path.read_text(encoding="utf-8"))["stories"]]
    return out
