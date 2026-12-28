"""Is the page of Mirae Asset open to GitHub's machines right now? Fourth round, prepared on 28 December.

Temporary. Reads the page exactly as the weekday saver does, in a checkout of main. No AI, no email,
no secrets. Writes access_check.txt: titles, dates and lengths only, never the text of a note.
Useful only in Korean office hours (7:30 to 18:00, that is 22:30 to 9:00 UTC, Monday to Friday).
"""
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROUND = 5                       # raise this number to start the check again

OUT = Path("access_check.txt").resolve()
os.chdir("weekly")
sys.path.insert(0, ".")
logging.basicConfig(level=logging.INFO, stream=sys.stdout)

from src.data import korean_brokers  # noqa: E402

begun = time.monotonic()
found = korean_brokers.fetch_mirae_notes(days_back=26, limit=15)
lines = [f"round {ROUND}, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, {time.monotonic() - begun:.1f} s",
         f"error: {found.get('error', 'none')}", f"notes about memory makers or chips in 26 days: {len(found['notes'])}"]
lines += [f"  {n['listed_date_iso']} | {n['title']} | {len(n['extracted_text'])} characters" for n in found["notes"]]
print("\n".join(lines))
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
