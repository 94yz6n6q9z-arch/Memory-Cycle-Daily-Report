"""Does the weekly report itself read the DRAM prices on GitHub's machines? Third round: its own code, not a copy.

Temporary. Runs inside a checkout of the branch weekly-migration. No AI, no email, no secrets.
Writes access_check.txt.
"""
import csv
import logging
import os
import sys
import time
from datetime import date
from pathlib import Path

OUT = Path("access_check.txt").resolve()
os.chdir("weekly")
sys.path.insert(0, ".")
logging.basicConfig(level=logging.WARNING, stream=sys.stdout)

from src.weekly import contracts, dram  # noqa: E402
from src.weekly.collect import Log  # noqa: E402

lines = []


def say(text):
    print(text)
    lines.append(text)


def rows(path):
    with open(path, encoding="utf-8") as file:
        return list(csv.DictReader(file))


for month, usd in ((date(2026, 11, 30), "51"), (date(2026, 10, 31), "50")):
    begun = time.monotonic()
    found = contracts.press(month)
    hits = [p for p in found if f"{usd}달러" in p or f"${usd}" in p or f"{usd}.0" in p]
    say(f"\n### contract price of {month:%B %Y}: {len(found)} passages, {len(hits)} with ${usd}, "
        f"{time.monotonic() - begun:.1f} s")
    for passage in found:
        say(f"  {passage[:700]}")

begun, log = time.monotonic(), Log()
before = len(rows(dram.SPOT))
mobile = dram.fetch_prices(log)
spot = rows(dram.SPOT)
say(f"\n### price tables of TrendForce, read as in the report: {time.monotonic() - begun:.1f} s, not reachable: {log.down or 'none'}")
say(f"  LPDDR contracts: {mobile}; {len(spot) - before} new spot rows")
for row in spot[-12:]:
    say("  " + " | ".join(str(row.get(k, "")) for k in ("date", "sku", "session_avg")))
for source in log.sources:
    say(f"  {source.name}: {source.health}, {source.items} items, {source.milliseconds} ms {source.detail}")
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
