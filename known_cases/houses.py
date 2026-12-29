"""The question about the analyst houses on eight past weeks. About 15 cents. Nothing is saved or sent."""
import csv
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from src.data.news import NewsItem
from src.weekly import houses
from src.weekly.cost import Meter

weeks = defaultdict(list)
for row in csv.DictReader(open(Path(__file__).with_name("houses.tsv"), encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    day = datetime.fromisoformat(row["day"]).replace(hour=12, tzinfo=timezone.utc)
    weeks[row["week"]].append(NewsItem(title=row["title"], url=f"https://x.example/{len(weeks)}/{len(weeks[row['week']])}",
                                       source=row["publisher"], published=day))
left_out = defaultdict(list)


class Kept(logging.Handler):
    def emit(self, record):
        left_out[record.threadName].append(record.getMessage())


logging.getLogger("src.weekly.houses").addHandler(Kept())
logging.getLogger("src.weekly.houses").setLevel(logging.INFO)


def ask(week):
    import threading
    threading.current_thread().name = week
    meter = Meter(anthropic.Anthropic())
    try:
        return week, houses.read(weeks[week], meter), meter.total, ""
    except Exception as error:
        return week, [], meter.total, f"{type(error).__name__}: {error}"


if __name__ == "__main__":
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(ask, weeks))
    for week, acts, usd, wrong in answers:
        print(f"\n===== week to {week}: {len(weeks[week])} headlines, {len(acts)} steps, ${usd:.4f} {wrong}")
        for a in acts:
            print("STEP", a.day, a.house, a.stock, a.what, a.before or ".", a.after, a.said, a.source, sep="\t")
        for text in left_out[week]:
            print("  ", text)
    print(f"\n${sum(usd for _, _, usd, _ in answers):.4f} in all")
