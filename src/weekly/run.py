"""One run of the weekly workflow: build the report, save it, send it.

Every stage is pushed before the next one begins, so a later start always knows
how far this one came:

  building   before anything is paid for. It also keeps a second start away.
  sending    the report is saved. Only now the email goes out.
  sent       the mail server has taken it.

A try that ends early leaves only its state, its cost, a contract price it found
and, in weekly mode, the documents it paid for. A trial saves nothing but its own
files in state/weekly, so the daily report that runs beside it never notices.
"""
from __future__ import annotations

import base64
import logging
import os
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import anthropic

from src import config
from src.analysis import digester
from src.weekly import before as last_report
from src.weekly import (analysts, charts, collect, contracts, dram, handover, history, houses, layout, mail, records, repo,
                        report, saver, seen, signals, stories, store)
from src.weekly.collect import Log, NotYet
from src.weekly.cost import LimitReached, Meter, is_outage
from src.weekly.model import Carry, Report
from src.weekly.period import WEEKLY, Period, latest
from src.weekly.start import BUSY, PREVIEW, SEND, notes_due
from src.weekly.words import Words

logger = logging.getLogger(__name__)

OWN = ("state/weekly",)
ALL = repo.DATA
# Prices looked up, headlines read and steps of analyst houses: kept in every mode.
FOUND = (contracts.FILE.as_posix(), seen.FILE.as_posix(), analysts.FILE.as_posix())
PAID = (*FOUND, "state/digests", "state/cache")     # and documents read, with the list of what was read
FOR_SIGNALS, FOR_TEXT = 0.45, 0.15          # USD kept back for the later steps
DOCUMENT_WAIT = 20 * 60                     # seconds for each of the two batches of documents
NOTES_LIMIT = 0.30                          # USD for the broker notes of one weekday; one note costs about a cent
PREVIEW_PAGE = Path("out/weekly_report.html")
BANNER = {
    PREVIEW: "Preview. Nothing was sent, and no report was saved.",
    "trial": "Trial. This report runs beside the daily one and changes nothing in it."}
FIRST = "From this week on, this report comes once a week, in place of the daily one."


def banner_of(mode: str) -> str:
    """The line under the title. The first report that goes to everybody says what it is: not all have seen the trials."""
    went_to_all = any(e["state"] in records.DONE and not e.get("trial") for e in records.sent().values())
    return BANNER.get(mode, "") if mode != "weekly" or went_to_all else FIRST


def now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------- build

@contextmanager
def booked(meter: Meter) -> Iterator[None]:
    """The shared document steps open their own AI client. Here they get the meter's."""
    old = digester.client, anthropic.Anthropic, config.BATCH_POLL_CAP_SECONDS
    digester.client, anthropic.Anthropic = meter.client, lambda **_: meter.client
    config.BATCH_POLL_CAP_SECONDS, meter.step = DOCUMENT_WAIT, "documents"
    try:
        yield
    finally:
        digester.client, anthropic.Anthropic, config.BATCH_POLL_CAP_SECONDS = old


def build(period: Period, begun: datetime, meter: Meter, banner: str = "") -> tuple[Report, Words, Carry]:
    log = Log()
    before = last_report.last(period.after)
    since = before.carry.collected_at
    meter.keep = FOR_SIGNALS
    with booked(meter):
        if notes_due(begun):
            saver.save_notes(begun)
        harvest = collect.collect(period, since, begun, log, before.known | seen.before((since - collect.OVERLAP).date()),
                                  saver.stories(since), saver.notes(since), saver.calls(since))
    mobile = dram.fetch_prices(log)
    contracts.update(period.end, meter, log)
    found = stories.read_news(harvest, meter)
    analysts.add([*harvest.acts, *houses.read([*harvest.news, *harvest.calls], meter)], log)
    seen.add(((s.day, s.title) for s in found), begun.date())
    found += [stories.from_document(d, harvest.results) for d in harvest.documents]
    found += stories.from_filings(harvest, before.known)
    found += stories.from_results(harvest, period.after)
    table = dram.story(period)
    if table:
        found.append(stories.price_table(table))

    meter.keep = FOR_TEXT
    outcome = signals.judge(period, before, harvest, found, mobile, meter, log)
    page = report.build(period, before, harvest, outcome, found, log)
    meter.keep = 0.0
    words = report.write(page, outcome, before.brief, meter, log)
    kept = report.carry(period, before, harvest, outcome)
    try:
        handover.save(page, kept, harvest)
    except Exception as error:                      # this report does not need it, only a way back to daily
        logger.exception("hand-over to the daily report")
        log.say(f"The files for a way back to the daily report were not updated ({type(error).__name__}).")
    page.down, page.health, page.sources, page.sample = log.down, log.health, before.dated(log.sources), banner
    page.cost_usd = sum(records.spent_on(period.key)) + records.spent_on_notes(period.key) + meter.total
    page.cost_month = records.spent(begun) + meter.total
    return page, words, kept


# ------------------------------------------------------------- save and send

def make(period: Period, client: Any, trial: bool = False, wish: str = "") -> str:
    """Builds and sends one report, or sends the one already saved. Returns its state."""
    key, mode = period.key, wish if wish == PREVIEW else "trial" if trial else "weekly"
    if wish != PREVIEW:
        if store.path_of(key).exists():
            return deliver(key, trial)              # written already: the AI is not asked again
        entry = records.sent().get(key, {})
        if entry.get("state") == "building" and now() - datetime.fromisoformat(entry["at"]) < BUSY:
            raise RuntimeError(f"another run is at work on the report of {key}")
        records.mark(key, "building", now(), trial=trial)
        repo.push(OWN, f"Weekly report {key}: begun")

    meter = Meter(client)
    try:
        page, words, carry = build(period, now(), meter, banner_of(mode))
        mail.message(page, words, trial)            # a chart that cannot be drawn must show here, not while sending
    except BaseException as error:
        repo.drop(PAID if mode == "weekly" else FOUND)
        waits = isinstance(error, NotYet) or is_outage(error)
        state = "waiting" if waits else "error"
        # Only own words are saved: an error of a source may contain an address with a key.
        why = str(error) if isinstance(error, (NotYet, LimitReached)) else type(error).__name__
        records.note_cost(meter, key, mode, state, now())
        if wish != PREVIEW:
            records.mark(key, state, now(), why=why)
        repo.push(OWN, f"Weekly report {key}: {state}")
        if not waits:
            raise
        print(f"::warning title=Weekly report::Not built yet: {why}. The next start tries again.")
        return state

    if mode != "weekly":
        repo.drop(FOUND)
    records.note_cost(meter, key, mode, "built", now())
    if wish == PREVIEW:
        store.save(page, words, carry)              # TEST BRANCH ONLY: to read the page here, never sent
        repo.push(OWN, f"Weekly report {key}: preview, saved on the test branch")
        PREVIEW_PAGE.parent.mkdir(exist_ok=True)
        PREVIEW_PAGE.write_text(page_with_charts(page, words), encoding="utf-8")
        return PREVIEW
    store.save(page, words, carry)
    history.add(page)
    return deliver(key, trial)


def deliver(key: str, trial: bool) -> str:
    """Sends the saved report. If “sending” cannot be saved, no email goes out."""
    page, words, _ = store.load(store.path_of(key))
    message = mail.message(page, words, trial)
    records.mark(key, "sending", now(), trial=trial, why="")
    repo.push(OWN if trial else ALL, f"Weekly report {key}")
    try:
        mail.send(message)
    except mail.NotSent as error:
        records.mark(key, "failed", now(), why=str(error))
        repo.push(OWN, f"Weekly report {key}: not sent")
        raise
    records.mark(key, "sent", now())
    repo.push(OWN, f"Weekly report {key}: sent")
    return "sent"


def page_with_charts(page: Report, words: Words) -> str:
    """The page with its charts inside, to open in a browser."""
    return layout.page(page, words, {name: "data:image/png;base64," + base64.b64encode(png).decode()
                                     for name, png in charts.drawn(page).items()})


def save_day(trial: bool) -> None:
    begun, meter = now(), Meter(anthropic.Anthropic(), NOTES_LIMIT)
    with booked(meter):
        saver.save(begun)
    if meter.total + meter.late:
        friday = begun.date() + timedelta(days=(4 - begun.weekday()) % 7)
        records.note_cost(meter, friday.isoformat(), records.NOTES, "read", begun)
    if trial:
        repo.commit(OWN, "Weekly report: weekday saver")
        repo.drop()                                 # the daily report saves the prices itself
    repo.push(OWN if trial else ALL, "Weekly report: weekday saver")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    trial = os.environ.get("REPORT_CADENCE") != WEEKLY
    if sys.argv[1:] == ["saver"]:
        return save_day(trial)
    wish = os.environ.get("WISH", "")
    if wish not in ("", PREVIEW, SEND):
        raise SystemExit(f"unknown choice: {wish}")
    period = latest(now(), WEEKLY, records.went_out())
    state = make(period, anthropic.Anthropic(), trial, wish)
    print(f"weekly report {period.key}: {state}")


if __name__ == "__main__":
    main()
