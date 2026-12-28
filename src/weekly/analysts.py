"""Analyst moves, each counted once, whatever the number of runs or sources.

The daily report adds one point per run for the same monthly consensus reading,
and a target change counts twice when it arrives from two sources. Here a
reading counts once per stock, month and direction, and a broker's change of a
target counts once. The points themselves come from signal_scoring unchanged.
"""
from __future__ import annotations

from datetime import date

from src.analysis.signal_scoring import BrokerAction, EpsRevisionsState, compute_rolling_score
from src.config import EPS_REVISIONS_TICKERS
from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.model import Analyst

STOCKS = {"000660.KS": "SK Hynix", "MU": "Micron", "005930.KS": "Samsung"}
CONSENSUS = "Finnhub"
REPEAT_DAYS = 30        # the same broker with the same new target: one move
FULL = ("Korea Investment", "NH Investment", "DS Investment")       # too short without the word
GROUPS = ("Samsung", "SK", "KB", "DB", "LS", "iM", "Hyundai Motor")     # would read as the company


def broker_name(action: BrokerAction) -> str:
    """One English name per broker, so two spellings cannot count twice."""
    raw = (action.broker_raw_name or action.broker_canonical or "").strip()
    name = KOREAN_TO_ENGLISH_BROKER.get(raw, raw)
    for word in (" & Securities", " Securities", " Financial"):
        name = name.replace(word, "")
    if name not in FULL:
        name = name.replace(" Investment", "")
    return f"{name} Securities" if name in GROUPS else name


def each_once(actions: list[BrokerAction]) -> list[BrokerAction]:
    """The list without repeats, in date order.

    Of two entries for the same move the one with more points stays: a broker's
    own note also carries its profit estimate, the price table does not.
    """
    kept: dict[tuple, BrokerAction] = {}
    for a in sorted(actions, key=lambda x: x.action_date_iso):
        if a.source == CONSENSUS:
            key = (a.ticker, a.action_date_iso[:7], a.rating_change)
        else:
            key = (a.ticker, broker_name(a), a.target_price_new, a.score > 0, a.score < 0)
            before = kept.get(key)
            if not a.score or before and _days(before, a) > REPEAT_DAYS:
                key += (a.action_date_iso,)         # a note of its own
        first = kept.get(key)
        if first is None or abs(a.score) > abs(first.score):
            kept[key] = a
    return sorted(kept.values(), key=lambda x: x.action_date_iso)


def _days(a: BrokerAction, b: BrokerAction) -> int:
    return (date.fromisoformat(b.action_date_iso[:10]) - date.fromisoformat(a.action_date_iso[:10])).days


def balance(actions: list[BrokerAction], day: date) -> dict[str, tuple[float, float]]:
    """Points of all cuts and of all raises in the 30 days up to `day`, per stock.

    Only the cuts can switch the signal on, so raises never hide them.
    """
    past = EpsRevisionsState([a for a in each_once(actions)
                              if a.action_date_iso[:10] <= day.isoformat()])
    out = {}
    for ticker in EPS_REVISIONS_TICKERS:
        score = compute_rolling_score(past, 30, ticker=ticker, today=day)
        out[STOCKS[ticker]] = (score["score_bearish"], score["score_bullish"])
    return out


def in_period(actions: list[BrokerAction], after: date, until: date) -> list[Analyst]:
    """Broker notes of the period on the three memory makers, by day, largest first."""
    out = []
    for a in each_once(actions):
        day = date.fromisoformat(a.action_date_iso[:10])
        if a.source == CONSENSUS or a.ticker not in STOCKS or not after < day <= until:
            continue
        out.append(Analyst(day, broker_name(a), STOCKS[a.ticker], a.target_price_prior,
                           a.target_price_new, "$" if a.ticker == "MU" else "₩",
                           a.rating_change_label or "", a.score))
    return sorted(out, key=lambda x: (x.day, -abs(x.points)))
