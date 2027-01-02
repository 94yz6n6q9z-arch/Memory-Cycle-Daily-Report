"""DRAM prices of the period and their place in the matrix, judged day by day.

The matrix and its limits are those of the daily report, src/data/cycle_matrix.py. Only the contract growth comes from
somewhere else: it is measured every month, as the change of the contract price over three months (contracts.py). The
daily report takes TrendForce's forecast for the quarter, and from April to December 2026 it read no new one.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Callable, Optional

import pandas as pd

from src.data import news
from src.data.cycle_matrix import (
    MATRIX, PRIMARY_SPOT_SKU, MatrixConfig, SpotState, classify_contract_row, evaluate_spot_state,
)
from src.data.news import NewsItem
from src.diagnostics import DiagnosticsCollector
from src.fast_tier import CYCLE_MATRIX_CONTRACT_ACTUALS_CSV as CONTRACTS, CYCLE_MATRIX_SPOT_CSV as SPOT
from src.weekly import contracts, readings
from src.weekly.changes import Step
from src.weekly.collect import Log
from src.weekly.layout import day_text, signed
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Contract, Dram
from src.weekly.period import Period

WEEKS = 12
FOUR_WEEKS, FALLING = timedelta(days=28), -3.0      # spot prices fall if they lost this many percent in that time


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


def spot_state(day: date) -> SpotState:
    """The spot price on the evening of `day` against its high of twelve weeks."""
    rows = _rows(SPOT, "date", day)
    return evaluate_spot_state(rows[rows["date"] >= first_day(day)], MatrixConfig())


def to_reach(day: date) -> Optional[float]:
    """The price at which the spot market stands above the contracts. Normally the newest contract price.

    On 1 January 2027 that one came down from $51 to $46, below a spot price that had fallen as well, and “Spot/contract
    inverted” went off although nothing had got better. So while the contract price falls, month after month, the last one
    before the fall counts, if the spot price was below it when the fall came out. A step back needs a real reversal.
    """
    months = list(contracts.on_file(day).values())
    first = len(months) - 1
    while first > 0 and months[first].usd < months[first - 1].usd:
        first -= 1
    if first + 1 < len(months):
        spot = spot_rows(months[first + 1].known - timedelta(days=1))
        if len(spot) and float(spot["session_avg"].iloc[-1]) < months[first].usd:
            return months[first].usd
    return months[-1].usd if months else None


def contract(day: date) -> Contract:
    """The newest contract price on `day`, how it moved, and since when the spot price has been below it."""
    prices, last, since, bar = contracts.on_file(day), contracts.newest(day), None, to_reach(day)
    for spot in spot_rows(day).iloc[::-1].itertuples():
        price = to_reach(spot.date)
        if price is None or spot.session_avg >= price:
            break
        since = spot.date
    growth, in_a_month, in_a_year = (contracts.change(prices, last.end, n) for n in (contracts.QUARTER, 1, 12))
    return Contract(last.usd, last.end, last.known, growth, in_a_month, in_a_year, since,
                    bar if bar != last.usd else None, *contracts.rises_before(day))


def cell(spot: SpotState, price: Contract) -> tuple[int, int]:
    """Row and column of the matrix."""
    return classify_contract_row(price.growth)[0], spot.spot_column


def picture(day: date, after: date, last: Optional[Dram] = None) -> Dram:
    """Prices and matrix as of `day`, compared with the last report (`after`).

    What the last report printed is taken from it, not computed again.
    """
    spot, price = spot_state(day), contract(day)
    if last is None:
        then, price_before = spot_state(after), contract(after)
        fall_before, cell_before = then.drawdown_pct, cell(then, price_before)
    else:
        fall_before, price_before, cell_before = last.fall, last.contract, last.cell
    old = spot_rows(after)
    return Dram(
        spot=spot.current_session_avg, spot_day=spot.as_of_date,
        spot_before=float(old["session_avg"].iloc[-1]) if len(old) else spot.current_session_avg,
        average=spot.weekly_mean_current, high=spot.rolling_peak_price, high_week=spot.rolling_peak_date,
        fall=spot.drawdown_pct, fall_before=fall_before, contract=price, contract_before=price_before,
        cell=cell(spot, price), cell_before=cell_before)


def days(period: Period) -> list[date]:
    """The days of the period that brought a price, spot or contract. A week without any is judged on its last day."""
    new = {*spot_rows(period.end)["date"], *(m.known for m in contracts.on_file(period.end).values())}
    return sorted(d for d in new if period.contains(d)) or [period.end]


def steps(period: Period) -> list[Step]:
    """The status of “DRAM price” on every day that brought a price."""
    found = [(day, picture(day, day)) for day in days(period)]
    return [Step(day, MATRIX[now.cell].value, readings.dram_price(now)) for day, now in found]


def spread(period: Period) -> list[Step]:
    """The status of “Spot/contract inverted” on every day that brought a price.

    The limits are the owner's: fired once DDR5 costs less on the spot market than its contract price, half way as
    long as it only gets cheaper there while contract prices still rise. A contract price that comes down to the spot
    price ends nothing (to_reach).
    """
    out = []
    for day in days(period):
        rows, price = spot_rows(day), contract(day)
        spot, old = float(rows["session_avg"].iloc[-1]), rows[rows["date"] <= rows["date"].iloc[-1] - FOUR_WEEKS]
        fall = (spot / float(old["session_avg"].iloc[-1]) - 1) * 100 if len(old) else 0.0
        status = (FIRED if spot < (price.before_fall or price.usd) else
                  PARTIAL if fall <= FALLING and price.in_a_month > 0 else NOT_FIRED)
        out.append(Step(day, status, readings.spread_reason(status, spot, price, fall)))
    return out


def standing(rule: Callable[[Period], list[Step]], day: date) -> tuple[str, Optional[date]]:
    """What a price rule says on `day`, and since when. None if that began before the twelve weeks."""
    steps = rule(Period(day - timedelta(weeks=WEEKS), day))
    began = [new.day for old, new in zip(steps, steps[1:]) if new.status != old.status]
    return steps[-1].status, began[-1] if began else None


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
    months = list(contracts.on_file(period.end).values())[-6:]
    if months:
        text += ". Contract price of a DDR5 16Gb chip by month: " + ", ".join(
            f"{m.end:%B} {m.usd:g} USD" for m in months)
    table = _rows(CONTRACTS, "update_date", period.end)
    if len(table):
        newest = table[table["update_date"] == table["update_date"].max()]
        text += (f". Contract prices of other products, {newest['period_label'].iloc[0]}, change against the period before: "
                 + "; ".join(f"{r.sku.replace('_', ' ')} {r.price_usd:g} USD ({signed(r.average_change_pct)})"
                             for r in newest.itertuples()))
    return NewsItem(
        title=f"TrendForce DRAM spot and contract prices, {day_text(last, year=True)}",
        url=news.TRENDFORCE_SPOT_URL, source="TrendForce DRAM Spot (price table)",
        published=datetime.combine(last, time(10, 10), timezone.utc), summary=text)
