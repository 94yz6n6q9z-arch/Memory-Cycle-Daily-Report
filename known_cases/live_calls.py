"""One live week: the searches for analyst houses from GitHub's machine, then the question to the AI. About 3 cents.
Nothing is saved or sent."""
import logging
from datetime import datetime, timedelta, timezone

import anthropic

from src.weekly import analysts, collect, houses
from src.weekly.cost import Meter

logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=9)
    log = collect.Log()
    found = collect.analyst_calls(since, now, log)
    for s in log.sources:
        print("SEARCH", s.health, s.items, s.name, s.detail, sep="\t")
    kept = collect.each_once([i for i in found if collect.headline(i)[1].lower() not in collect.REPRINTS], since, now)
    chosen = houses.chosen(kept)
    for i in chosen:
        print("HEADLINE", i.day, i.publisher, i.title, sep="\t")
    meter = Meter(anthropic.Anthropic())
    acts = houses.read(kept, meter)
    for a in acts:
        print("STEP", a.day, a.house, a.stock, a.what, a.before or ".", a.after, a.said, a.source, sep="\t")
    new = analysts.add(acts, log)
    for a in new:
        print("NEW", a.day, a.house, a.stock, a.what, a.before or ".", a.after, a.said, a.source, sep="\t")
    print(f"{len(found)} headlines, {len(kept)} of these days, {len(chosen)} with house and stock, {len(acts)} steps, "
          f"{len(new)} not on file; ${meter.total:.4f}; {log.health}")
