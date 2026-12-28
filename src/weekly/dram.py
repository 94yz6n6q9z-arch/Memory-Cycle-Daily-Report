"""DRAM prices of the period and their place in the matrix, judged day by day.

The rule is src/data/cycle_matrix.py, as in the daily report. Here it is given
only what it may look at: twelve weeks by date instead of twelve rows, and the
newest TrendForce release instead of the first one ever saved.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Optional

import pandas as pd

from src.analysis.llm_summarizer import (
    extract_dram_forecasts_from_press_release,
    extract_dram_signal_from_article,
)
from src.data import news
from src.data.cycle_matrix import PRIMARY_SPOT_SKU, MatrixVerdict, evaluate_matrix
from src.data.news import NewsItem
from src.diagnostics import DiagnosticsCollector
from src.fast_tier import (
    CYCLE_MATRIX_CONTRACT_ACTUALS_CSV as CONTRACTS,
    CYCLE_MATRIX_FORECASTS_CSV as FORECASTS,
    CYCLE_MATRIX_SIGNALS_CSV as SIGNALS,
    CYCLE_MATRIX_SPOT_CSV as SPOT,
    _is_dram_relevant_v3397 as is_about_dram,
    _load_processed_signal_urls as read_before,
)
from src.weekly import readings
from src.weekly.changes import Step
from src.weekly.collect import Log, published
from src.weekly.cost import Meter
from src.weekly.layout import day_text, signed
from src.weekly.model import Dram
from src.weekly.period import Period

logger = logging.getLogger(__name__)

WEEKS = 12
ARTICLES, TRIES = 30, 60            # read per run, and addresses tried for them
QUARTERS = ("server_ddr5", "conventional_dram_aggregate")       # segments with a growth per quarter
# Releases with quarterly forecasts that the daily report never managed to read.
MISSED = (
    ("AI Server Demand Continues to Support Memory Prices in 3Q26, but Gains Moderate as Consumer Demand "
     "Weakens and High Base Effects Take Hold, Says TrendForce",
     "https://www.trendforce.com/presscenter/news/20260703-13134.html"),
    ("Long-Term Agreements Cap Price Increases; Server DRAM Contract Prices Expected to Rise 13-18% QoQ in 3Q26, "
     "Says TrendForce", "https://www.trendforce.com/presscenter/news/20260709-13140.html"),
    ("TrendForce forecast of DRAM contract prices for 4Q26 and 1Q27",
     "https://www.trendforce.com/presscenter/news/20261127-13327.html"),
)
OLD_QUARTERS = '"Q1_2026" | "Q2_2026" | "Q3_2026" | "Q4_2026"'     # in the extraction question


# ------------------------------------------------------------------ fetching

def fetch_prices(log: Log) -> Optional[str]:
    """Saves today's price tables. Returns the direction of LPDDR contract prices.

    The weekday saver calls this too, so the weekly average rests on every day.
    """
    seen = DiagnosticsCollector()
    for name, scrape, keep, path in (
            ("DRAM spot prices", news.scrape_trendforce_spot_structured, news.persist_spot_to_history, SPOT),
            ("DRAM contract prices", news.scrape_trendforce_contract, news.persist_contract_to_history, CONTRACTS)):
        table = log.attempt(name, lambda: scrape(collector=seen))
        if table is None or not table.rows:
            log.missing(name)
        else:
            keep(table, path)
    mobile = log.attempt("LPDDR contract prices", lambda: news.scrape_trendforce_lpddr_contract(collector=seen))
    log.seen(seen.all())
    if mobile is None or not mobile.signals:
        return None
    news.persist_lpddr_contract_to_history(mobile)
    return mobile.latest_signal.direction if mobile.latest_signal else None


def quarter(day: date, ahead: int = 0) -> str:
    n = day.year * 4 + (day.month - 1) // 3 + ahead
    return f"Q{n % 4 + 1}_{n // 4}"


def _asking_for(client: Any, day: date) -> Any:
    """The extraction question names the quarters of 2026; ask for those around `day`."""
    names = " | ".join(f'"{quarter(day, n)}"' for n in range(-1, 5))

    def create(**question):
        if OLD_QUARTERS not in question["system"]:
            raise RuntimeError("the forecast question has changed: check the list of quarters")
        return client.messages.create(**{**question, "system": question["system"].replace(OLD_QUARTERS, names)})
    return SimpleNamespace(messages=SimpleNamespace(create=create))


def read_articles(stories: list[NewsItem], meter: Meter) -> int:
    """Reads new articles about DRAM prices, newest first, and saves what they say."""
    done = read_before(SIGNALS)
    waiting = [NewsItem(title, url, "TrendForce press center", None) for title, url in MISSED]
    waiting += sorted((s for s in stories if is_about_dram(s.title) and "news.google.com" not in s.url),
                      key=lambda s: ("trendforce.com" in s.url, s.published), reverse=True)
    texts: list[tuple[NewsItem, str]] = []
    for story in [s for s in waiting if s.url not in done][:TRIES]:
        story.published = published(story)
        body = news.fetch_article_body(story.url) if story.published else None
        if body:
            texts.append((story, body))
        if len(texts) == ARTICLES:
            break

    said = meter.ask_through("price articles", {
        f"article-{n}": lambda client, s=s, body=body: extract_dram_signal_from_article(
            client, s.title, body, s.url, s.published.date())
        for n, (s, body) in enumerate(texts)})
    forecasts = meter.ask_through("price articles", {
        f"forecast-{n}": lambda client, s=s, body=body: extract_dram_forecasts_from_press_release(
            _asking_for(client, s.published.date()), s.title, body, s.url, s.published.date())
        for n, (s, body) in enumerate(texts)
        if "/presscenter/" in s.url or (said.get(f"article-{n}") or {}).get("is_quarterly_forecast")})
    news.upsert_contract_signals([row for row in said.values() if row], SIGNALS)
    news.upsert_contract_forecasts([row for rows in forecasts.values() for row in rows or []], FORECASTS)
    return len(texts)


# ------------------------------------------------------------------- judging

def _rows(path: Any, column: str, until: date) -> pd.DataFrame:
    if not path.exists() or not path.stat().st_size:
        return pd.DataFrame()
    rows = pd.read_csv(path)
    rows[column] = pd.to_datetime(rows[column]).dt.date
    return rows[rows[column] <= until]


def spot_rows(until: date, sku: str = PRIMARY_SPOT_SKU) -> pd.DataFrame:
    rows = _rows(SPOT, "date", until)
    return rows[rows["sku"] == sku].sort_values("date") if len(rows) else rows


def first_day(day: date) -> date:
    """Monday of the first of the twelve weeks that end with this one."""
    return day - timedelta(days=day.weekday() + 7 * (WEEKS - 1))


def in_force(forecasts: pd.DataFrame, day: date) -> pd.DataFrame:
    """The newest release with quarterly growth, for the running quarter if it covers it.

    The rule takes the first server forecast ever saved before any newer general one.
    Rows about single suppliers go along unchanged; they only correct the figure.
    """
    if forecasts.empty:
        return forecasts
    general = forecasts["segment"].isin(QUARTERS)
    newest = forecasts[general & (forecasts["published_date"] == forecasts.loc[general, "published_date"].max())]
    now = quarter(day)[3:] + quarter(day)[1]                    # "20264" sorts by time
    order = newest["quarter"].str[3:] + newest["quarter"].str[1]
    if len(order):
        coming = order[order >= now]
        newest = newest[order == (coming.min() if len(coming) else order.max())]
    revised = newest["notes"].astype(str).str.startswith("REVISION")
    return pd.concat([newest[revised] if revised.any() else newest, forecasts[~general]])


def judge(day: date) -> MatrixVerdict:
    """The matrix as of the evening of `day`, from what was published by then."""
    spot = _rows(SPOT, "date", day)
    return evaluate_matrix(
        spot_history=spot[spot["date"] >= first_day(day)] if len(spot) else spot,
        contract_forecasts=in_force(_rows(FORECASTS, "published_date", day), day),
        contract_signals=_rows(SIGNALS, "date", day),
        as_of=datetime.combine(day, time(23, 59)))


def growths(day: date, now: float) -> list[tuple[date, float]]:
    """Expected contract growth on the day of each quarterly forecast, and as of `day`. For the chart."""
    rows = _rows(FORECASTS, "published_date", day)
    if len(rows):
        rows = rows[rows["segment"].isin(QUARTERS)]
    out = {}
    for published_on in sorted(set(rows["published_date"])) if len(rows) else []:
        newest = in_force(rows[rows["published_date"] <= published_on], published_on)
        out[published_on] = float(newest["central_pct"].fillna((newest["low_pct"] + newest["high_pct"]) / 2).mean())
    return [*((d, v) for d, v in out.items() if d < day), (day, now)]


def picture(day: date, after: date, last: Optional[Dram] = None) -> Dram:
    """Prices and matrix as of `day`, compared with the last report (`after`).

    What the last report printed is taken from it, not computed again.
    """
    verdict = judge(day)
    spot, contract = verdict.spot, verdict.contract
    if last is None:
        then = judge(after)
        before = (then.spot.drawdown_pct, then.contract.synthetic_central_pct or 0.0,
                  (then.contract_row, then.spot_col))
    else:
        before = (last.fall, last.growth, last.cell)
    old = spot_rows(after)
    return Dram(
        spot=spot.current_session_avg, spot_day=spot.as_of_date,
        spot_before=float(old["session_avg"].iloc[-1]) if len(old) else spot.current_session_avg,
        average=spot.weekly_mean_current, high=spot.rolling_peak_price, high_week=spot.rolling_peak_date,
        fall=spot.drawdown_pct, fall_before=before[0],
        growth=contract.synthetic_central_pct or 0.0, growth_before=before[1],
        contract_source=(f"a TrendForce forecast of {day_text(contract.anchor_published_date, weekday=False)}"
                         if contract.has_anchor else "no forecast"),
        contract_age_days=contract.anchor_age_days or 0,
        cell=(verdict.contract_row, verdict.spot_col), cell_before=before[2])


def steps(period: Period, last: Optional[Dram] = None) -> list[Step]:
    """The status of “DRAM price” on every day of the period that has a spot price.

    A contract forecast read for the first time counts from the first of these days,
    so the last day is always judged, also in a week without spot prices.
    """
    days = [d for d in spot_rows(period.end)["date"] if d > period.after] or [period.end]
    out = []
    for day in days:
        now = picture(day, period.after, last)
        reason = readings.dram_price(now)[0]
        if last and last.contract_source != now.contract_source:
            reason += f". The growth is now from {now.contract_source}, before from {last.contract_source}"
        out.append(Step(day, judge(day).cell.value, reason))
    return out


def gaps(day: date) -> str:
    """Names the weeks without spot prices among the last twelve."""
    found = {d - timedelta(days=d.weekday()) for d in spot_rows(day)["date"] if d >= first_day(day)}
    missing = [m for m in (first_day(day) + timedelta(weeks=n) for n in range(WEEKS)) if m not in found]
    if not missing:
        return ""
    return (f"DRAM spot prices: no data for {len(missing)} of the last {WEEKS} weeks "
            f"(from {', '.join(day_text(m, weekday=False) for m in missing[:4])}"
            f"{' and later' if len(missing) > 4 else ''}). The 12-week high rests on the others.")


# --------------------------------------------------------- for the other steps

def story(period: Period) -> Optional[NewsItem]:
    """The week's price tables as one news item, for the questions about the signals.

    Built from the saved prices, so a report built on Sunday sees the same as on Friday.
    """
    spot = _rows(SPOT, "date", period.end)
    if spot.empty or spot["date"].max() <= period.after:
        return None
    lines = []
    for sku, rows in spot.sort_values("date").groupby("sku", sort=False):
        old, new = rows[rows["date"] <= period.after], rows[rows["date"] > period.after]
        if len(old) and len(new):
            start, end = old["session_avg"].iloc[-1], new["session_avg"].iloc[-1]
            lines.append(f"{sku.replace('_', ' ')}: {start:g} to {end:g} USD ({signed((end / start - 1) * 100)})")
    last = spot["date"].max()
    text = f"Spot prices from {day_text(period.after)} to {day_text(last)}: " + "; ".join(lines)
    contracts = _rows(CONTRACTS, "update_date", period.end)
    if len(contracts):
        newest = contracts[contracts["update_date"] == contracts["update_date"].max()]
        text += (f". Contract prices, {newest['period_label'].iloc[0]}, change against the period before: "
                 + "; ".join(f"{r.sku.replace('_', ' ')} {r.price_usd:g} USD ({signed(r.average_change_pct)})"
                             for r in newest.itertuples()))
    return NewsItem(
        title=f"TrendForce DRAM spot and contract prices, {day_text(last, year=True)}",
        url=news.TRENDFORCE_SPOT_URL, source="TrendForce DRAM Spot (price table)",
        published=datetime.combine(last, time(10, 10), timezone.utc), summary=text)
