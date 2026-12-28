"""Test branch only: writes the texts of the saved report again, with the present code. No email.

Old stories under a new date go, as the collection now leaves them out. Statuses, prices and assessments stay.
"""
import logging
import re
import sys
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import anthropic

from src.analysis import capex_ledger
from src.weekly import before as last_report
from src.weekly import calendar, collect, editor, mail, readings, records, report, run, seen, signals, store
from src.weekly.ask import sources_of
from src.weekly.catalog import CAPTIVE, PLATEAU, RIVALS
from src.weekly.collect import Log, keys
from src.weekly.cost import Meter
from src.weekly.stories import Story
from src.weekly.words import sentences
from src.weekly.writer import Note

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
KEY = "2026-12-25"
page, _, kept = store.load(store.path_of(KEY))
before = last_report.last(page.period.after)
log, meter = Log(), Meter(anthropic.Anthropic() if len(sys.argv) < 2 else __import__(sys.argv[1]).client())

old = seen.before((before.carry.collected_at - collect.OVERLAP).date())
gone = [n for n in page.news if old & keys(n.title, n.url) or n.source.lower() in collect.REPRINTS]
news = [n for n in page.news if n not in gone]
numbers = {n.number: k for k, n in enumerate(news, 1)}
print("old stories left out:", [(n.day.isoformat(), n.title) for n in gone])
page = replace(
    page, news=[replace(n, number=numbers[n.number]) for n in news],
    moves=[replace(m, news=[numbers[x] for x in m.news if x in numbers]) for m in page.moves],
    results=readings.results(told := collect.beats(page.period.end, log))
    + calendar.last_results(page.period.end, {b.company for b in told}))
print("results:", page.results)

items = [Story(n.title, n.source, n.url, n.day, n.why, n.signals) for n in page.news]
notes = {}
for i, text in kept.notes.items():
    if "$50B" in text:              # Micron's outlook of June, from one of the old stories
        kept.notes[i] = text = " ".join(s for s in sentences(text) if "$50B" not in s)
        print("cleaned:", i, "|", text)
    if text.startswith("Assessment of "):
        text = text.partition(": ")[2]
        rests = [s for part in sentences(text) for s in sources_of(part, items)]
        notes[i] = Note(text, "", list({id(s): s for s in rests}.values())[:5], before.carry.notes.get(i, ""))
    else:
        notes[i] = Note(text)
# The daily report still has IDC's forecast of the summer. The newest one: idc.com, 2 December 2026.
notes["t1_demand_destruction"].file += (
    " Newest forecast, IDC of 2 Dec 2026: PC shipments −13.9% in 2026 and −11.2% in 2027, smartphones −14.0% in 2026 and "
    "−12.6% in 2027.")
notes[RIVALS] = signals._rivals(page.period).note
notes[CAPTIVE] = signals._captive_ratio(None, before.carry.captive, page.period)[0].note
notes[PLATEAU] = Note(" ".join(readings.spending_plans(
    {c: capex_ledger.load_ledger().get(c) or {} for c in capex_ledger.COMPANIES}).values()))

correct = editor.corrected


def noted(report_, words_, answer, given=""):
    """Keeps the answer of the second reader, for a look at its proofs."""
    Path("second_answer.json").write_text(answer, encoding="utf-8")
    return correct(report_, words_, answer, given)


editor.corrected = noted
writing = records.costs()[-1]["steps"]["writing"]
words = report.write(page, SimpleNamespace(notes=notes), before.brief, meter, log)
now = datetime.now(timezone.utc)
page.health = [h for h in page.health if not re.match(r"Text check|The second reading", h)] + log.health
page.cost_usd = page.cost_usd - writing + meter.total
page.cost_month = records.spent(now) + meter.total
mail.message(page, words, True)
records.note_cost(meter, KEY, "preview", "built", now)
store.save(page, words, kept)
seen.add(((n.day, n.title) for n in page.news), now.date())
print("cost of the texts:", round(meter.total, 4))
