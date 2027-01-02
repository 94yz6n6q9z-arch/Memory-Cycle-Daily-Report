"""Fetches everything a report needs, for the whole period instead of one day.

The fetchers are those of the daily report. What differs: the window starts at
the last report, a search returns up to 50 stories, a story counts once, and a
source that could not be reached is named instead of passing for "no news".
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Callable, Iterable, Optional

import feedparser
import pandas as pd
import requests
import yfinance

from src.analysis import digester, signal_scoring, tape_circuit_breaker
from src.config import (
    ALL_TICKERS, CORE_TICKERS, FMP_API_KEY, GOOGLE_NEWS_QUERIES, HYPERSCALERS, INDICATORS,
    IR_SOURCES, MOTLEY_FOOL_TICKERS, RSS_FEEDS, WATCH_GOOGLE_QUERIES, YAHOO_TRANSCRIPT_TICKERS,
)
from src.data import (
    dart, estimates, finnhub, lab_blog_scrapers, naver_finance, news, prices, transcript_sources,
)
from src.data.news import NewsItem
from src.diagnostics import DiagnosticsCollector, status_from_retry_meta
from src.state import DIGESTS_DIR, Criticality, fetch_with_retry, write_digest
from src.weekly import analysts, publishers
from src.weekly.calendar import AHEAD, COMPANIES
from src.weekly.catalog import INSIDERS
from src.weekly.layout import SALES, day_text
from src.weekly.model import Source
from src.weekly.period import CLOSED, Period
from src.weekly.replay import BENCHMARK, MAIN, tidy, up_to
from src.weekly.words import plain

logger = logging.getLogger(__name__)

OVERLAP = timedelta(hours=6)            # news feeds deliver some stories late
RESULTS = 50                            # stories per Google search
PAUSE, LONG_PAUSE = 2.0, 60.0           # seconds between searches, and before the second round
# On 2 January 2027, after three builds in one morning, Google refused all searches of the fourth. It asked on for 95 minutes.
# In 40 daily runs before that at most 41 of 78 were refused. The next start runs on another machine, so an early end helps.
BLOCKED = 6                             # refusals in a row that end a round
ENOUGH = 0.5                            # share of the searches without which the report waits for the next start
SHORT = {"Samsung Electronics": "Samsung"}
CALL_DAYS = 14                          # a transcript can appear this long after the results
BROKER = "Mirae Asset Securities"
NOT_OPEN = ("The notes of Mirae Asset could not be read. Since 23 December 2026 its page is open to visitors from abroad "
            "only on Korean working days from 7:30 to 18:00.")
SAME_DOCUMENT = timedelta(days=75)      # the same address again within these days is a repetition
PRICES = {**ALL_TICKERS, "Nasdaq 100": "^NDX"}          # the daily report does not follow this index
# Three searches of the daily report only follow the share listing in New York. It is over.
LISTING = {"SK Hynix F-1 SEC filing", "SK Hynix ADR roadshow", "SK Hynix US listing pricing"}
SEARCHES = [query for query in GOOGLE_NEWS_QUERIES if query not in LISTING]
# Read for the analyst houses only (houses.py). The daily report searches for no price target of Micron, and it only reads
# English, while the targets for SK Hynix and Samsung stand in Korean papers first. In seven weeks of 2026 with 39 known
# steps its searches brought 10 of them, and together with these 37. The last two are there for the two leaders.
CALLS = [("Micron price target", "en"), ("Micron price target cut", "en"), ("Samsung Electronics price target", "en"),
         ("SK하이닉스 목표주가 하향", "ko"), ("SK하이닉스 목표주가", "ko"), ("마이크론 목표주가", "ko"),
         ("모건스탠리 SK하이닉스 목표주가", "ko"), ("골드만삭스 SK하이닉스 목표주가", "ko")]
EDITIONS = {"en": dict(hl="en", gl="US", ceid="US:en"), "ko": dict(hl="ko", gl="KR", ceid="KR:ko")}
SALES_DAYS = 180                        # share sales are read for this time, so the page can name the last one
REPORTING = {"MU": "Micron", "SKHY": "SK Hynix"}        # memory makers with a share in the US, which Finnhub follows
QUARTER = 100                           # days in which each of them reports once
LARGE_SALE = next(i for i in INDICATORS if i.id == INSIDERS).trigger_numeric["form4_value_usd"]["trigger_above"]
PATIENCE = timedelta(hours=14)          # a report waits this long for prices and searches


class NotYet(RuntimeError):
    """Something the report cannot do without is not there. The next start tries again."""


class Log:
    """What was not reached, in the words of the report, and how every source answered."""

    def __init__(self) -> None:
        self.down: list[str] = []
        self.health: list[str] = []
        self.sources: list[Source] = []

    def seen(self, statuses: Iterable) -> None:
        """Keeps what the fetchers noted. The page counts the good ones and lists the others."""
        self.sources += [Source(s.source_name, s.source_type, s.health, int(s.items_returned or 0),
                                int(s.latency_ms or 0), _safe(s.error or s.detail)) for s in statuses]

    def answered(self, name: str, kind: str, payload: Any, meta: dict, items: int, failed: str = "") -> None:
        """The same for a source that is asked several times until it answers. `failed`: what went wrong although the
        fetcher calls it an answer."""
        if failed:
            self.sources.append(Source(name, kind, "fail", items, 0, _safe(failed)))
        else:
            self.seen([status_from_retry_meta(name, kind, payload, meta, items)])

    def attempt(self, name: str, fetch: Callable[[], Any], empty: Any = None) -> Any:
        try:
            return fetch()
        except Exception as error:          # one dead source must not end the run
            logger.warning(f"{name}: {error!r}")
            self.missing(name)
            return empty

    def missing(self, name: str) -> None:
        if name not in self.down:
            self.down.append(name)

    def say(self, line: str) -> None:
        if line and line not in self.health:
            self.health.append(line)


def _safe(text: Optional[str]) -> str:
    """An error may quote the address that was asked, with a key in it. Such parts are left out, and so is the
    name of the program that asked."""
    text = re.sub(r"\bclient=\w+", "", text or "")
    return re.sub(r"\S*(?:://|[?&]\w+=|\bapikey\b|\btoken\b)\S*", "…", text, flags=re.I).strip()[:160]


@dataclass
class Sale:
    """What one manager of Micron sold on one day."""
    name: str
    day: date
    filed: date                         # when the SEC published it
    shares: int
    dollars: float

    @property
    def price(self) -> str:
        return f"${self.dollars / 1e6:,.1f}M"


@dataclass
class Beat:
    """Earnings per share of the last quarter against what analysts had expected. All amounts are in the currency of
    the company."""
    company: str
    day: date
    earned: float
    expected: float
    revenue: Optional[float] = None
    awaited: Optional[float] = None     # revenue analysts had expected
    ahead: Optional[float] = None       # revenue they expect for the quarter that is running

    @property
    def percent(self) -> float:
        return (self.earned / self.expected - 1) * 100


@dataclass
class Harvest:
    now: datetime
    since: datetime                     # stories from here on belong to this report
    closes: pd.DataFrame                # by name, up to the last day of the period
    tape: pd.DataFrame                  # SK Hynix with high, low and volume
    benchmark: Optional[pd.Series]
    long: Optional[pd.Series] = None    # five years of SK Hynix closes: the parabola mode of the circuit breaker
                                        # needs a 3-year high
    news: list[NewsItem] = field(default_factory=list)
    calls: list[NewsItem] = field(default_factory=list)         # more headlines, for the analyst houses only
    searches: tuple[int, int] = (0, 0)  # answered, asked
    sales: list[Sale] = field(default_factory=list)             # large ones at Micron, the newest first
    disclosures: dict = field(default_factory=dict)             # Korean filings
    documents: list[dict] = field(default_factory=list)
    acts: list[analysts.Act] = field(default_factory=list)      # steps of analyst houses, from tables and notes
    pe: dict[str, float] = field(default_factory=dict)
    cash: dict[str, float] = field(default_factory=dict)        # percent of cash flow
    results: dict[str, list[date]] = field(default_factory=dict)    # ticker → past and coming
    beats: list[Beat] = field(default_factory=list)             # of the memory makers, the last one of each


# ---------------------------------------------------------------------- news

def hours_since(since: datetime, now: datetime) -> int:
    return math.ceil((now - since).total_seconds() / 3600)


def direct_feeds(hours: int, log: Log) -> list[NewsItem]:
    """All news that needs no search. The weekday saver keeps the same list."""
    seen = DiagnosticsCollector()
    items = list(news.fetch_rss_feeds(RSS_FEEDS, hours, collector=seen))
    for name, fetch in (("ChosunBiz", news.scrape_chosun_biz),
                        ("TrendForce news page", news.scrape_trendforce),
                        ("TrendForce press center", news.scrape_trendforce_presscenter),
                        ("AI lab blogs", lab_blog_scrapers.fetch_lab_blog_scrapes)):
        items += log.attempt(name, lambda: fetch(hours_back=hours, collector=seen), []) or []
    log.seen(seen.all())
    for status in seen.all():
        if status.health == "fail":
            log.missing(status.source_name)
    return items


def google(since: datetime, now: datetime, log: Log,
           sleep: Callable = time.sleep) -> tuple[list[NewsItem], int]:
    """Stories of all searches and how many searches were answered.

    One search at a time, with a pause. Those that were refused get a second
    chance at the end; the ones still missing then are counted in the report.
    """
    hours = hours_since(since, now)

    def ask(query: str, seen: DiagnosticsCollector) -> list[NewsItem]:
        return news.fetch_google_news([query], hours, collector=seen, watch_queries=WATCH_GOOGLE_QUERIES,
                                      per_query=RESULTS, window=_window(hours))
    items, waiting = _rounds(SEARCHES, ask, log, sleep)
    if waiting:
        some = "; ".join(waiting[:3]) + (" and others" if len(waiting) > 3 else "")
        log.say(f"News: {len(waiting)} of {len(SEARCHES)} Google searches were refused twice ({some}).")
    return items, len(SEARCHES) - len(waiting)


def analyst_calls(since: datetime, now: datetime, log: Log, sleep: Callable = time.sleep) -> list[NewsItem]:
    """Headlines on price targets and ratings, in English and in Korean."""
    def ask(search: tuple[str, str], seen: DiagnosticsCollector) -> list[NewsItem]:
        words, language = search
        try:
            with seen.track(f"Google News: {words}", "google_news") as note:
                answer = requests.get("https://news.google.com/rss/search", headers=news.HEADERS, timeout=20, params={
                    "q": f"{words} when:{_window(hours_since(since, now))}", **EDITIONS[language]})
                answer.raise_for_status()
                entries = feedparser.parse(answer.content).entries
                note.items_returned = len(entries)
        except requests.RequestException as error:
            logger.warning(f"search for {words!r}: {error!r}")
            return []
        return [NewsItem(e.get("title", "").strip(), e.get("link", ""), f"Google News ({words})",
                         datetime(*e.published_parsed[:6], tzinfo=timezone.utc) if e.get("published_parsed") else None)
                for e in entries]
    items, waiting = _rounds(CALLS, ask, log, sleep)
    if waiting:
        log.say(f"Analyst houses: {len(waiting)} of {len(CALLS)} searches for their steps were refused twice.")
    return items


def _window(hours: int) -> str:
    return f"{math.ceil(hours / 24)}d"


def _rounds(searches: list, ask: Callable, log: Log, sleep: Callable) -> tuple[list[NewsItem], list]:
    """All stories, and the searches that were refused twice. Some refusals in a row stand for all that would follow."""
    items: list[NewsItem] = []
    waiting = list(searches)
    for last_round in (False, True):
        refused, row = [], 0
        for n, search in enumerate(waiting):
            if row == BLOCKED:
                refused += waiting[n:]
                logger.warning(f"Google News refused {row} searches in a row, {len(waiting) - n} more were not asked")
                break
            if n:
                sleep(PAUSE)
            seen = DiagnosticsCollector()
            items += ask(search, seen)
            row = 0 if all(s.reached for s in seen.all()) else row + 1
            if row:
                refused.append(search)
            if last_round or not row:
                log.seen(seen.all())
        waiting = refused
        if not waiting:
            break
        if not last_round:
            sleep(LONG_PAUSE)
    return items, waiting


DATE_IN_ADDRESS = re.compile(r"/(20\d\d)[/-]?([01]\d)[/-]?([0-3]\d)(?=[/_.-]|$)")


def published(item: NewsItem) -> Optional[datetime]:
    """The story's own date, else the one in its address."""
    if item.published:
        return item.published if item.published.tzinfo else item.published.replace(tzinfo=timezone.utc)
    found = DATE_IN_ADDRESS.search(item.url or "")
    try:
        return datetime(*map(int, found.groups()), 12, tzinfo=timezone.utc) if found else None
    except ValueError:
        return None


def headline(item: NewsItem) -> tuple[str, str]:
    """Title and publisher. Google puts the publisher at the end of the title."""
    if item.source.startswith("Google News"):
        title, dash, publisher = item.title.rpartition(" - ")
        if dash and title and len(publisher) <= 60:
            return title.strip(), KOREAN_PAPERS.get(publisher.strip(), publisher.strip())
    return item.title.strip(), item.source


KOREAN_PAPERS = {
    "경향신문": "Kyunghyang Shinmun", "국민일보": "Kookmin Ilbo", "글로벌이코노믹": "Global Economic", "뉴스1": "News1",
    "뉴스웍스": "Newsworks", "뉴스핌": "Newspim", "뉴시스": "Newsis", "더구루": "The Guru", "더벨": "The Bell",
    "동아일보": "Dong-A Ilbo", "디일렉": "The Elec", "디지털데일리": "Digital Daily", "디지털타임스": "Digital Times",
    "디지털투데이": "Digital Today", "딜사이트": "Dealsite", "마켓인": "Edaily Market In", "매일경제": "Maeil Business",
    "매일경제 마켓": "Maeil Business", "머니S": "Money S", "머니투데이": "Money Today", "문화일보": "Munhwa Ilbo",
    "블로터": "Bloter", "블루밍비트": "bloomingbit", "비즈니스포스트": "Business Post", "비즈워치": "BizWatch",
    "서울경제": "Seoul Economic Daily", "서울경제TV": "Seoul Economic TV", "서울신문": "Seoul Shinmun", "세계일보": "Segye Ilbo",
    "아시아경제": "Asia Business Daily", "아이뉴스24": "iNews24", "아주경제": "Aju Business Daily", "연합뉴스": "Yonhap",
    "연합뉴스TV": "Yonhap News TV", "연합인포맥스": "Yonhap Infomax", "이데일리": "Edaily", "이데일리TV": "Edaily TV",
    "이투데이": "Etoday", "전자신문": "ETNews", "조선비즈": "Chosun Biz", "조선일보": "Chosun Ilbo", "중앙일보": "JoongAng Ilbo",
    "지디넷코리아": "ZDNet Korea", "파이낸셜뉴스": "Financial News", "한겨레": "Hankyoreh", "한국경제": "Korea Economic Daily",
    "한국경제TV": "Korea Economic TV", "한국일보": "Hankook Ilbo", "헤럴드경제": "Herald Business", "富途牛牛": "Futu"}


def listed(item: NewsItem) -> bool:
    """From a feed that was chosen for the report, or by a publisher whose word counts."""
    return not item.source.startswith("Google News") or publishers.known(headline(item)[1])


def keys(title: str, url: str) -> set[str]:
    """What makes two stories the same: the title, or the address without its tail."""
    words = plain(title)
    address = re.sub(r"^https?://(www\.)?", "", url or "").split("#")[0].split("?")[0].rstrip("/")
    return {k for k in (f"t:{words}" if words else "", f"u:{address}" if "/" in address else "") if k}


def each_once(items: Iterable[NewsItem], since: datetime, now: datetime,
              known: Iterable[str] = ()) -> list[NewsItem]:
    """Stories of the period, newest first, without repeats.

    `known` are the keys of the stories the last report printed and of older headlines (seen.py).
    A story without any date is left out: nobody could say whether it belongs to this period.
    """
    met, kept = set(known), []
    for item in items:
        day = published(item)
        if day is None or not since <= day <= now + timedelta(hours=1):
            continue
        same = keys(headline(item)[0], item.url)
        if met & same:
            continue
        met |= same
        item.published = day
        kept.append(item)
    return sorted(kept, key=lambda i: i.published, reverse=True)


# ------------------------------------------------------------------- numbers

def closing_prices(end: date, log: Log) -> pd.DataFrame:
    """Closes by name up to `end`, without rows made up for a holiday."""
    seen = DiagnosticsCollector()
    try:
        frame = prices.fetch_price_history(PRICES, period="3y", collector=seen,
                                           fmp_api_key=FMP_API_KEY or None)
    except Exception as error:
        raise NotYet("no closing prices") from error
    frame = _ask_again(frame)
    for status in seen.all():
        if status.source_type == "yfinance":        # the shared step counts too late, so its own note always says 0
            status.items_returned = int(frame.notna().any().sum())
    log.seen(seen.all())
    if any(name not in frame or not frame[name].notna().any() for name in (MAIN, BENCHMARK)):
        raise NotYet(f"no closing prices of {MAIN} or the {BENCHMARK}")
    frame = tidy(frame)
    for name in frame:
        ticker = PRICES.get(name, "")
        closed = CLOSED["KR" if ticker.endswith(".KS") or ticker == "^KS11" else "US"]
        holiday = pd.Series([stamp.date() in closed for stamp in frame.index], frame.index)
        frame.loc[holiday & (frame[name] == frame[name].ffill().shift(1)), name] = float("nan")
    return up_to(frame, end).dropna(how="all")


def _ask_again(frame: pd.DataFrame) -> pd.DataFrame:
    """Now and then Yahoo's library loses one of the many prices it fetches at once. The lost ones are asked again."""
    lost = [name for name in PRICES if name not in frame or not frame[name].notna().any()]
    if not lost:
        return frame
    logger.warning(f"no prices of {', '.join(lost)}: asked again")
    asked = dict.fromkeys([BENCHMARK, "Nasdaq 100", *lost])      # the shared step cannot read an answer about one alone
    try:
        return frame.combine_first(prices.fetch_price_history({name: PRICES[name] for name in asked}, period="3y"))
    except Exception as error:              # the page says which ones are missing
        logger.warning(f"prices: {error!r}")
        return frame


def not_ready(closes: pd.DataFrame, answered: int, period: Period) -> str:
    """What is still missing for a complete report, in words. Empty if nothing is."""
    for name, day in ((MAIN, period.kr_day), (BENCHMARK, period.us_day)):
        last = closes[name].dropna().index[-1].date()
        if last < day:
            return f"the last close of {name} is of {day_text(last)}, not of {day_text(day)}"
    if answered >= ENOUGH * len(SEARCHES):
        return ""
    return f"only {answered} of {len(SEARCHES)} Google searches were answered" if answered else "no Google search was answered"


def tape(end: date) -> tuple[pd.DataFrame, Optional[pd.Series]]:
    """SK Hynix with volume, and the S&P 500, for the tape alarm."""
    frame = None
    for period in ("2y", "1y", "6mo"):
        found = tape_circuit_breaker.fetch_tcb_ohlcv(period=period)
        frame = found if found is not None else frame
        if frame is not None and len(frame) >= 200:
            break
    if frame is None:
        raise NotYet("no SK Hynix prices with volume")
    benchmark = tape_circuit_breaker.fetch_benchmark_closes()
    return up_to(tidy(frame), end), None if benchmark is None else up_to(tidy(benchmark), end)


def long_closes(end: date) -> Optional[pd.Series]:
    """Five years of SK Hynix closes, from the source of the tape alarm, as the daily report asks for them. None if they
    cannot be had: the parabola mode of the circuit breaker then looks at the three years of the price table."""
    found = tape_circuit_breaker.fetch_tcb_ohlcv(period="5y")
    if found is None:
        logger.warning("no five years of SK Hynix closes for the parabola mode of the circuit breaker")
        return None
    return up_to(tidy(found), end)["close"]


def price_earnings(log: Log) -> dict[str, float]:
    """Forward P/E by company. The daily report looks these up by ticker and finds none."""
    seen = DiagnosticsCollector()
    found = estimates.fetch_all_estimates(CORE_TICKERS, fmp_api_key=FMP_API_KEY or None, collector=seen)
    log.seen(seen.all())
    out = {SHORT.get(name, name): round(float(snap.forward_pe), 2)
           for name, snap in found.items() if snap.forward_pe}
    if len(out) < len(CORE_TICKERS):
        log.missing("P/E values")
    return out


def cash_flow(log: Log) -> dict[str, float]:
    """Spending in percent of operating cash flow, mean of two quarters, by company."""
    seen = DiagnosticsCollector()
    found = estimates.fetch_all_hyperscaler_capex(HYPERSCALERS, collector=seen)
    log.seen(seen.all())
    out = {}
    for name, ticker in HYPERSCALERS.items():
        ratios = [q.capex_ocf_ratio for q in (found.get(ticker) or [])[:2] if q.capex_ocf_ratio is not None]
        if ratios:
            out[name] = 100 * sum(ratios) / len(ratios)
    if len(out) < len(HYPERSCALERS):
        log.missing("cash flow of the cloud companies")
    return out


def results_dates(end: date, log: Log) -> dict[str, list[date]]:
    """Confirmed results days per company, from two weeks back to the end of the calendar."""
    span = {"from": (end - timedelta(days=CALL_DAYS)).isoformat(),
            "to": (end + timedelta(days=AHEAD)).isoformat()}

    def fetch() -> dict[str, list[date]]:
        out = {}
        for ticker in COMPANIES:
            answer = finnhub._get("calendar/earnings", {"symbol": ticker, **span})
            days = {date.fromisoformat(e["date"]) for e in (answer or {}).get("earningsCalendar") or []
                    if e.get("date")}
            if days:
                out[ticker] = sorted(days)
        return out
    return log.attempt("results calendar (Finnhub)", fetch, {})


def share_sales(now: datetime, log: Log) -> list[Sale]:
    """Large share sales by managers and directors of Micron, the newest first.

    They must report each one to the SEC within two business days (Form 4). Finnhub reads these reports and
    gives the name, the number of shares and the price. The feed of the SEC itself, which the daily report
    asks, has headlines only, and refuses every request that names no contact.
    """
    span = {"symbol": "MU", "from": (now - timedelta(days=SALES_DAYS)).date().isoformat(),
            "to": now.date().isoformat()}

    def fetch() -> list[dict]:
        try:
            return finnhub._get("stock/insider-transactions", span)["data"] or []
        except Exception as error:      # its text holds the address with the key, and a retry logs the text
            raise RuntimeError(_safe(f"{type(error).__name__}: {error}")) from None
    rows, meta = fetch_with_retry("Finnhub_share_sales", fetch, Criticality.IMPORTANT)
    log.answered("Finnhub, share sales at Micron", "api", rows, meta, len(rows or []))
    if meta["status"] != "ok":
        log.missing(SALES)

    lots: dict[tuple, list[tuple[int, float]]] = {}
    for row in rows or []:              # S: sold on the market. Grants, gifts and shares kept for taxes do not count
        if row.get("transactionCode") == "S" and row.get("change") and row.get("transactionPrice"):
            form = row["filingDate"], row["transactionDate"], row["name"]
            lots.setdefault(form, []).append((abs(int(row["change"])), float(row["transactionPrice"])))
    found: dict[tuple, Sale] = {}
    for (filed, day, name), sold in sorted(lots.items()):
        sale = Sale(_person(name), date.fromisoformat(day), date.fromisoformat(filed),
                    sum(n for n, _ in sold), sum(n * price for n, price in sold))
        if (day, name) not in found or sale.dollars > found[day, name].dollars:     # else the same form, corrected
            found[day, name] = sale
    return sorted((s for s in found.values() if s.dollars > LARGE_SALE), key=lambda s: s.day, reverse=True)


def _person(name: str) -> str:
    """The SEC puts the family name first: `DEBOER SCOTT J` → Scott Deboer."""
    last, *first = name.split()
    said = " ".join([*(word for word in first if len(word.strip(".")) > 1), last])
    return said.title() if name.isupper() else said


# ----------------------------------------------------------------- analysts

def analyst_steps(documents: list[dict], log: Log) -> list[analysts.Act]:
    """The table of the Korean brokers and the broker notes, as steps for the memory (analysts.py).

    The list of the daily report is fed as well, for a way back to it. It measures a new target against the one before,
    so two cuts by one broker in a week must go in one after the other.
    """
    naver, meta = naver_finance.fetch_naver_with_retry()
    stocks = (naver or {}).get("tickers") or {}
    failed = {name.replace(" Electronics", ""): str(c["error"]) for name, c in stocks.items() if c.get("error")}
    log.answered("Naver Finance, analyst targets", "scraper", naver, meta,
                 sum(len(c.get("actions") or []) for c in stocks.values()), "; ".join(failed.values()))
    if meta.get("status") != "ok":
        log.missing("Korean analyst targets (Naver)")
    elif failed:
        log.missing(f"Korean analyst targets ({', '.join(failed)})")
    ratings, meta = finnhub.fetch_finnhub_with_retry()
    log.answered("Finnhub, analyst ratings", "api", ratings, meta, len((ratings or {}).get("tickers") or {}))
    if meta.get("status") != "ok":
        log.missing("US analyst ratings (Finnhub)")

    notes = [d for d in documents if d.get("source_type") == "korean_broker_pdf"]
    single = [(row.get("published_date_iso", ""), name, {**company, "actions": [row]})
              for name, company in stocks.items() for row in company.get("actions", [])]
    for _, name, company in sorted(single, key=lambda x: x[0]):
        signal_scoring.append_new_actions(signal_scoring.actions_from_naver(
            {"tickers": {name: company}}, signal_scoring.load_running_state()))
    signal_scoring.ingest_and_evaluate(None, ratings, notes)
    return [*analysts.from_table(stocks), *(act for note in notes for act in analysts.from_note(note))]


def averages(log: Log) -> dict[tuple[str, str], float]:
    """What moved within three months, by stock: the average estimate of next year's profit in percent, and the share of
    Buy ratings in points."""
    out, failed = {}, []
    for ticker, stock in analysts.STOCKS.items():
        try:
            yahoo = yfinance.Ticker(ticker)
            row = yahoo.eps_trend.loc["+1y"]
            now, then = float(row["current"]), float(row["90daysAgo"])
            if now == now and then > 0:         # not a number is not equal to itself
                out[stock, analysts.PROFIT] = (now / then - 1) * 100
            counts = yahoo.recommendations.set_index("period")
            share = 100 * (counts["strongBuy"] + counts["buy"]) / counts[
                ["strongBuy", "buy", "hold", "sell", "strongSell"]].sum(axis=1)
            old = "-3m" if "-3m" in share else "-2m"        # on the first days of a month Yahoo lists only three months
            if share["0m"] == share["0m"] and share[old] == share[old]:
                out[stock, analysts.BUYS] = float(share["0m"] - share[old])
        except Exception as error:              # an average nobody can read changes nothing
            logger.warning(f"averages of {stock}: {error!r}")
            failed.append(stock)
    logger.info("averages against three months ago: " + ", ".join(f"{s} {what} {x:+.1f}" for (s, what), x in out.items()))
    log.sources.append(Source("Yahoo Finance, averages of all analysts", "yfinance", "warn" if failed else "ok", len(out), 0,
                              f"no answer for {', '.join(failed)}" if failed else ""))
    if not out:
        log.missing("averages of all analysts (Yahoo)")
    return out


# ---------------------------------------------------------------- documents

def _saved_documents() -> list[dict]:
    """Every document ever read, in the order of reading."""
    out = []
    for path in DIGESTS_DIR.glob("*/*.json"):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError as error:
            logger.warning(f"{path}: {error}")
    return sorted(out, key=lambda d: (str(d.get("digested_at_iso") or ""), str(d.get("title"))))


def broker_notes_read() -> set[str]:
    """The addresses of all broker notes the AI has read so far, also for the daily report."""
    return {d.get("raw_url") for d in _saved_documents() if d.get("source_type") == "korean_broker_pdf"}


def fetch_documents(period: Period, log: Log, readings: Iterable[dict] = ()) -> None:
    """Reads new earnings calls and broker notes into state/digests, as the overnight job does.

    `readings`: the broker notes the weekday saver has read. At the weekend their page is closed.
    """
    placeholders = set(DIGESTS_DIR.glob("*/*_GAP.json"))
    calls, meta = transcript_sources.fetch_transcripts_with_retry(
        IR_SOURCES, MOTLEY_FOOL_TICKERS, YAHOO_TRANSCRIPT_TICKERS,
        days_back=max(10, period.days + 3), yahoo_window_days=CALL_DAYS)
    log.answered("Earnings calls", "transcript", calls, meta, len((calls or {}).get("results") or []))
    if calls:
        read = {d.raw_url for d in digester.digest_transcript_results(calls) if "[GAP" not in d.source_id}
        _try_again(calls, read, log)
    else:
        log.missing("earnings calls")

    readings = list(readings)
    notes = {n["raw_url"]: n for reading in readings for n in reading["notes"]}
    log.answered("Broker notes of Mirae Asset", "broker_pdf", readings, {"status": "ok"}, len(notes),
                 "" if readings else NOT_OPEN)
    old = broker_notes_read()
    for url, note in notes.items():
        if url not in old:
            _file(note)
    if not readings:
        log.missing("broker notes (Mirae Asset)")
        log.say(NOT_OPEN)
    for path in set(DIGESTS_DIR.glob("*/*_GAP.json")) - placeholders:
        path.unlink()           # "nothing found today" is no document


def _file(note: dict) -> None:
    """Puts a broker note the weekday saver has read where the overnight job puts its own. The saved answer of the AI
    goes through the shared step again, which also notes what it says about rivals and AI models."""
    answer = SimpleNamespace(content=[SimpleNamespace(text=json.dumps(note))])
    day, title = note["published_date_iso"], note["title"]
    read = digester._parse_digest_response(answer, note["source_id"], note["source_type"], day, title, "", note["raw_url"])
    name = re.sub(r"[^A-Za-z0-9._-]", "_", f"broker_{BROKER}_{day}_{title[:40]}")
    write_digest(name, {**read.to_dict(), "char_count_input": note["char_count_input"]})


def _try_again(calls: dict, read: set[str], log: Log) -> None:
    """A call that was downloaded but could not be read by the AI is not marked as read."""
    lost = [r for r in calls["results"]
            if r["availability"] in ("full_transcript", "materials_only") and r["source_url"] not in read]
    if lost:
        done = transcript_sources._load_seen_urls() - {r["source_url"] for r in lost}
        transcript_sources._save_seen_urls(done)
        log.say(f"The earnings call of {', '.join(sorted({r['company'] for r in lost}))} could not be read. "
                "The next report tries again.")


def beats(end: date, log: Log) -> list[Beat]:
    """The last results of the memory makers. Articles often leave out by how much they beat the estimates, and that
    figure decides “EPS miss / beat narrows”. The revenue shows which figures in the news are from an older quarter."""
    span = {"from": (end - timedelta(days=QUARTER)).isoformat(), "to": (end + timedelta(days=QUARTER)).isoformat()}

    def fetch() -> list[Beat]:
        out = []
        for ticker, name in REPORTING.items():
            answer = finnhub._get("calendar/earnings", {"symbol": ticker, **span})
            rows = sorted((e for e in (answer or {}).get("earningsCalendar") or [] if e.get("date")),
                          key=lambda e: e["date"])
            told = [e for e in rows if e["date"] <= end.isoformat() and e.get("epsActual") is not None
                    and (e.get("epsEstimate") or 0) > 0]
            coming = [e for e in rows if e["date"] > end.isoformat()]
            for e in told[-1:]:
                out.append(Beat(name, date.fromisoformat(e["date"]), float(e["epsActual"]), float(e["epsEstimate"]),
                                e.get("revenueActual"), e.get("revenueEstimate"),
                                coming[0].get("revenueEstimate") if coming else None))
        return out
    return log.attempt("results against estimates (Finnhub)", fetch, [])


def read_documents(since: datetime) -> list[dict]:
    """Documents first read since the last report, whatever folder they were filed in.

    The daily report reads a broker note again on every day it is listed, each
    time with a new date. Only the first copy counts.
    """
    begin = since.astimezone(timezone.utc).replace(tzinfo=None).isoformat()
    met: dict[str, date] = {}
    out = []
    for document in _saved_documents():
        if not (document.get("signal_relevance") or document.get("target_price_action")):
            continue
        address, day = document.get("raw_url"), date.fromisoformat(document["published_date_iso"][:10])
        if address in met and day - met[address] < SAME_DOCUMENT:
            continue
        if address:
            met[address] = day
        if str(document.get("digested_at_iso") or "") >= begin:
            out.append(document)
    return out


def missing_calls(end: date, results: dict[str, list[date]]) -> str:
    """Companies that published results lately, but whose earnings call is not in yet."""
    missing = []
    for ticker, days in results.items():
        last = max((d for d in days if d <= end), default=None)
        name = COMPANIES[ticker]
        if last is None or name not in {*MOTLEY_FOOL_TICKERS, *YAHOO_TRANSCRIPT_TICKERS}:
            continue
        found = [p for p in DIGESTS_DIR.glob(f"*/transcript_{name.replace(' ', '_')}_*.json")
                 if p.parent.name >= last.isoformat() and "_GAP" not in p.name and "_materials" not in p.name]
        if not found:
            missing.append(f"{name} ({day_text(last, weekday=False)})")
    return f"No text yet of the earnings call of {', '.join(missing)}." if missing else ""


# ---------------------------------------------------------------- everything

def collect(period: Period, since: datetime, now: datetime, log: Log,
            known: Iterable[str] = (), saved: Iterable[NewsItem] = (), notes: Iterable[dict] = (),
            saved_calls: Iterable[NewsItem] = (), sleep: Callable = time.sleep) -> Harvest:
    """`since`: when the last report collected its news. `saved`, `notes`, `saved_calls`: from the weekday saver.

    What is free comes first. If prices or searches are missing, the report waits
    for them up to PATIENCE, so nothing is paid for a report that has to wait.
    After that it goes out with the gap named. Without any price there is no report.
    """
    closes = closing_prices(period.end, log)
    frame, benchmark = tape(period.end)
    if benchmark is None:
        log.missing("S&P 500 for the tape alarm")

    begin, known = since - OVERLAP, set(known)
    found = direct_feeds(hours_since(begin, now), log)
    stories, answered = google(begin, now, log, sleep)
    everything = [*found, *saved, *stories]
    others = [i for i in everything if not listed(i)]
    everything = [i for i in everything if listed(i)]
    kept = each_once(everything, begin, now, known)
    old = {headline(i)[0] for i in each_once(everything, begin, now) if known & keys(headline(i)[0], i.url)}
    logger.info(f"news: {len(everything)} found, {len(kept)} different ones of the period, {len(old)} known from before, "
                f"{len(others)} more by unknown websites" + "".join(f"\n  known: {title}" for title in sorted(old)))
    missing = not_ready(closes, answered, period)
    if missing and now < period.opens + PATIENCE:
        raise NotYet(missing)
    calls = [*saved_calls, *log.attempt("searches for analyst houses", lambda: analyst_calls(begin, now, log, sleep), []),
             *others]
    met = {key for item in kept for key in keys(headline(item)[0], item.url)}

    fetch_documents(period, log, notes)
    documents = read_documents(since)
    korean, meta = dart.fetch_dart_with_retry(days_back=max(3, period.days + 1))
    log.answered("Korean filings (DART)", "api", korean, meta,
                 sum(len(c.get("disclosures") or []) for c in ((korean or {}).get("tickers") or {}).values()))
    if meta.get("status") != "ok":
        log.missing("Korean filings (DART)")
    results = results_dates(period.end, log)
    log.say(missing_calls(period.end, results))
    return Harvest(
        now=now, since=since, closes=closes, tape=frame, benchmark=benchmark,
        long=log.attempt("five years of SK Hynix closes", lambda: long_closes(period.end)),
        news=kept, searches=(answered, len(SEARCHES)),
        calls=each_once(calls, begin, now, known | met),
        sales=log.attempt(SALES, lambda: share_sales(now, log), []),
        disclosures=korean or {}, documents=documents,
        acts=[*log.attempt("price targets of the Korean brokers", lambda: analyst_steps(documents, log), []),
              *analysts.from_averages(averages(log), period.end)],
        pe=log.attempt("P/E values", lambda: price_earnings(log), {}),
        cash=log.attempt("cash flow of the cloud companies", lambda: cash_flow(log), {}),
        results=results, beats=beats(period.end, log))
