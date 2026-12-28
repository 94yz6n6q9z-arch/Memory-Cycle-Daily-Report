"""From everything collected to numbered, dated pieces of evidence.

Articles run through the lean steps of src/analysis/lean_news.py: known words,
score, sort. Documents and filings join them in the same form, so that each
status can name the one piece that decided it, and the page can link to it.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Sequence

from src.analysis import lean_news as lean
from src.analysis.capex_ledger import COMPANIES as CLOUD
from src.analysis.adr_filing_detector import detect_and_log_adr_events
from src.data.news import NewsItem
from src.state import DIGESTS_DIR
from src.weekly.calendar import COMPANIES
from src.weekly.catalog import CATALOG
from src.weekly.collect import Harvest, headline
from src.weekly.cost import Meter, text_of
from src.weekly.model import News

logger = logging.getLogger(__name__)

# Headlines about the product count too. The daily report reads a headline only
# if it names a company, bank or term from its lists.
PRODUCT_WORDS = tuple("""dram nand hbm ddr4 ddr5 ddr6 lpddr gddr ymtc trendforce wafer ssd semiconductor
smartphone chipmaker chipmaking""".split()) + (
    "memory chip", "memory price", "memory market", "memory maker", "memory contract", "memory shortage",
    "memory supply", "memory demand", "memory semiconductor", "memory stock", "memory cycle", "memory glut",
    "memory outlook", "memory spot", "memory cost", "spot price", "contract price", "export control",
    "chip export", "chip curb", "chip maker", "chip stock", "chip tool", "ai server", "ai chip",
    "data center", "pc shipment", "server shipment")
BEST = 250                      # stories read for the signals
PRINTED = 80                    # of them for the writer
SURE = 10                       # score of a story that needs none
LOG_DAYS = 10                   # an event already logged in these days is not logged again
CALLS = timedelta(days=100)     # one quarter of earnings calls
ON_PRICES = ["t1_price_cuts_no_demand", "t2_spot_contract_spread", "t3_contract_decline", "t4_yoy_asp_negative"]
STATE = Path("state")
MAKERS = {"skhynix": "SK Hynix", "samsung": "Samsung"}
TICKERS = {name: ticker for ticker, name in COMPANIES.items()}
SELLS = re.compile(r"\b(?:sells?|selling|sold|sales?|offload\w*|unload\w*)\b", re.I)
AT_HYNIX = re.compile(r"hynix|\bsk (?:group|square)\b", re.I)


@dataclass
class Story:
    """One article, document or filing."""
    title: str
    source: str
    url: str
    day: date
    note: str = ""              # what it says, in one line
    signals: list[str] = field(default_factory=list)
    score: int = SURE
    facts: str = ""             # documents: figures and quotes, for the questions
    printable: bool = True      # may be shown to the reader

    @property
    def text(self) -> str:
        return f"{self.title} {self.note}".lower()


def _texts(answers: dict[str, Any]) -> dict[str, str]:
    return {k: text_of(a) for k, a in answers.items()}


def read_news(harvest: Harvest, meter: Meter) -> list[Story]:
    """The best stories of the period, each with a note and its signals.

    Also logs the events found in them (competitors, share listing, spending
    plans), which the fixed rules read afterwards.
    """
    sure, to_score, dropped = lean.split_by_keywords(harvest.news, PRODUCT_WORDS)
    answers = _texts(meter.ask("news", lean.score_requests(to_score)))
    scores, unread = lean.read_scores(answers, to_score)
    rated = [(i, SURE) for i in sure] + [r for r in zip(to_score, scores) if r[1] >= lean.KEEP_FROM]
    best = sorted(rated, key=lambda r: (r[1], r[0].published), reverse=True)[:BEST]
    chosen = [item for item, _ in best]
    logger.info(f"news: {len(harvest.news)} stories, {len(dropped)} without a known word, {len(rated)} scored "
                f"{lean.KEEP_FROM} or more, {len(best)} read, {unread} without a readable score")

    answers = _texts(meter.ask("news", lean.sort_requests(best) + lean.event_requests(chosen)))
    found = {row["index"]: row for row in lean.read_sorted(answers, best, limit=BEST)["relevant_news"]}
    log_events([e for e in lean.read_events(answers, chosen, f"{harvest.now:%Y-%m-%dT%H:%M:%SZ}")
                if not _other_insiders(e)], harvest)

    out = []
    for n, (item, score) in enumerate(best):
        title, publisher = headline(item)
        row = found.get(n)
        out.append(Story(title, publisher, item.url, item.published.date(), score=score,
                         note=row["summary"] if row else (item.summary or "")[:200],
                         signals=[i for i in row["indicators"] if i in CATALOG] if row else [],
                         printable=row is not None))
    return out


def _other_insiders(event: dict) -> bool:
    """Part 8D counts what insiders of SK Hynix sell. The daily report also counts their purchases and Micron's sales."""
    title = event.get("evidence") or ""
    return bool((event.get("adr_signals") or {}).get("insider_sale_event")) and not (
        SELLS.search(title) and AT_HYNIX.search(title))


def price_table(item: NewsItem) -> Story:
    """The price tables of the week as evidence for the signals about prices."""
    return Story(item.title, item.source, item.url, item.published.date(), signals=ON_PRICES,
                 facts=item.summary or "", printable=False)


def log_events(entries: list[dict], harvest: Harvest) -> None:
    """Adds this period's events to the extraction log, those already logged left out.

    The rules that read the log look back 30 days and more, so one file per run
    is enough. Every entry keeps the day its article was published.
    """
    now = harvest.now
    known = set()
    for n in range(LOG_DAYS + 1):
        old = STATE / f"extraction_log_{now - timedelta(days=n):%Y-%m-%d}.jsonl"
        if old.exists():
            for line in old.read_text(encoding="utf-8").splitlines():
                try:
                    known.add(json.loads(line).get("source_id"))
                except ValueError:
                    continue
    fresh = [e for e in entries if e["source_id"] not in known]
    if fresh:
        with open(STATE / f"extraction_log_{now:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as file:
            file.writelines(json.dumps(e, ensure_ascii=False, default=str) + "\n" for e in fresh)
    detect_and_log_adr_events(harvest.filings + harvest.news, log_dir=STATE)
    logger.info(f"events: {len(entries)} found, {len(fresh)} new")


# ---------------------------------------------------- documents and filings

def call_day(document: dict, results: Iterable[date]) -> date:
    """Day of the call. Some sources date a transcript by the day it went online."""
    online = date.fromisoformat(document["published_date_iso"][:10])
    days = [d for d in results if timedelta(0) <= online - d <= timedelta(days=14)]
    return max(days, default=online)


def from_document(document: dict, results: dict[str, list[date]]) -> Story:
    """An earnings call or a broker note as one piece of evidence."""
    quotes = [str(q) for q in document.get("key_quotes") or []]
    facts = {k: document.get(k) for k in ("key_metrics", "key_quotes", "fired_status_evidence") if document.get(k)}
    title, source = str(document.get("title") or "").strip(), str(document.get("source_id") or "").split(" / ")[0]
    day = date.fromisoformat(document["published_date_iso"][:10])
    if document.get("source_type") == "earnings_transcript":
        company = company_of(document)
        day = call_day(document, results.get(TICKERS.get(company, ""), []))
        title = f"{company}: " + ("results, without the text of the call" if "MATERIALS ONLY" in document["source_id"]
                                  else "earnings call")
    return Story(title, source, document.get("raw_url") or "", day,
                 note=" / ".join(f"“{q}”" for q in quotes[:2]),
                 signals=[i for i in document.get("signal_relevance") or [] if i in CATALOG],
                 facts=json.dumps(facts, ensure_ascii=False, default=str),
                 printable=str(document.get("raw_url") or "").startswith("http"))


def company_of(document: dict) -> str:
    """`Yahoo Finance / Micron / 2026-12-21` → Micron."""
    parts = str(document.get("source_id") or "").split(" / ")
    return parts[1].strip() if len(parts) > 1 else ""


def cloud_calls(until: date, results: dict[str, list[date]]) -> list[Story]:
    """The newest earnings call of each large cloud company, whenever it was read.

    Two sources for the same call both stay, because one of them may be cut short.
    """
    out = []
    for company in CLOUD:
        found = [from_document(json.loads(path.read_text(encoding="utf-8")), results)
                 for path in sorted(DIGESTS_DIR.glob(f"*/transcript_{company}_*.json"))
                 if "_GAP" not in path.name]
        found = [s for s in found if until - CALLS <= s.day <= until]
        newest = max((s.day for s in found), default=until)
        out += [s for s in found if newest - s.day <= timedelta(days=3)]
    return out


def from_filings(harvest: Harvest) -> list[Story]:
    """Share sales and other filings of the memory makers, for “Insider sales”."""
    out = [Story(f.title, f.source, f.url, f.published.date(), signals=["t2_insider_sales"], printable=False)
           for f in harvest.filings
           if f.published and ("form 4" in f"{f.title} {f.source}".lower())]
    for name, company in (harvest.disclosures.get("tickers") or {}).items():
        maker = next((v for k, v in MAKERS.items() if k in re.sub(r"\W|_", "", name.lower())), name)
        rows = sorted(company.get("disclosures") or [], key=lambda r: not r.get("is_material"))
        for row in rows[:20]:
            filed = str(row.get("rcept_dt") or "")
            if re.fullmatch(r"\d{8}", filed):
                out.append(Story(f"{maker}: {row.get('report_nm', '').strip()} ({row.get('flr_nm') or 'company'})",
                                 "Korean filing (DART)", row.get("url") or "", datetime.strptime(filed, "%Y%m%d").date(),
                                 signals=["t2_insider_sales"], printable=False))
    return out


# ------------------------------------------------------------ for the writer

def printed(stories: list[Story], until: date, must: Sequence[Story] = (), limit: int = PRINTED) -> list[News]:
    """The numbered news of the report: what decided a change first, then the best.

    `until` is the day of collection. All stories were first seen after the last
    report. Some are older, such as a call whose text came out late; they keep their date.
    """
    first = [s for n, s in enumerate(must) if s.url and s not in must[:n]]
    rest = [s for s in stories if s.printable and s.day <= until and s not in first]
    rest.sort(key=lambda s: (s.score, bool(s.signals), s.day), reverse=True)
    chosen = sorted((first + rest)[:limit], key=lambda s: s.day, reverse=True)
    return [News(n, s.title, s.source, s.url, s.day, s.signals, s.note) for n, s in enumerate(chosen, 1)]
