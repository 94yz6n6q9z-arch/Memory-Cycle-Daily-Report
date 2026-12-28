"""Analyst moves, each counted once, and the signal that follows from them.

The daily report adds one point per run for the same monthly consensus reading,
and a target change counts twice when it arrives from two sources. Here a
reading counts once per stock, month and direction, and a broker's change of a
target counts once. The points themselves come from signal_scoring unchanged,
the limits from the settings.
"""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import date, timedelta

from src.analysis.signal_scoring import BrokerAction, EpsRevisionsState, compute_rolling_score
from src.config import (
    BROKER_AUTHORITY_TIERS, EPS_REVISIONS_TICKERS, EPS_SCORING_THRESHOLDS, INDICATORS, TIER_MULTIPLIERS,
)
from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.changes import Step
from src.weekly.layout import day_text, number
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Analyst

STOCKS = {"000660.KS": "SK Hynix", "MU": "Micron", "005930.KS": "Samsung"}
CONSENSUS = "Finnhub"
REPEAT_DAYS = 30        # the same broker with the same new target: one move
ON = -EPS_SCORING_THRESHOLDS["rolling_30d_fire_threshold"]              # points of cuts in 30 days
EARLY = -EPS_SCORING_THRESHOLDS["rolling_7d_early_warning"]             # points of cuts in 7 days
ONE_CUT = -next(i for i in INDICATORS if i.id == "t2_eps_revisions").trigger_numeric[
    "single_broker_target_cut_pct"]["trigger_below"]                    # percent, a single target
FULL = ("Korea Investment", "NH Investment", "DS Investment")       # too short without the word
AMOUNTS = re.compile(r"(?:PT )?[₩$][\d,.]+ → [₩$][\d,.]+")            # the page prints them itself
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


def weighed(action: BrokerAction) -> BrokerAction:
    """The Korean price table shortens the brokers' names, and the list of weights only knows the full ones.
    A cut by Mirae Asset, for example, then counted once instead of three times."""
    full = KOREAN_TO_ENGLISH_BROKER.get((action.broker_raw_name or "").strip(), "")
    grade = BROKER_AUTHORITY_TIERS.get(full, "C")
    if action.source == CONSENSUS or grade == "C" or action.tier != "C":
        return action
    return replace(action, tier=grade, score=round(action.score * TIER_MULTIPLIERS[grade], 2))


def each_once(actions: list[BrokerAction]) -> list[BrokerAction]:
    """The list without repeats, in date order.

    Of two entries for the same move the one with more points stays: a broker's
    own note also carries its profit estimate, the price table does not.
    """
    kept: dict[tuple, BrokerAction] = {}
    for a in sorted(map(weighed, actions), key=lambda x: x.action_date_iso):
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


def balance(actions: list[BrokerAction], day: date, window: int = 30) -> dict[str, tuple[float, float]]:
    """Points of all cuts and of all raises in the days up to `day`, per stock.

    Only the cuts can switch the signal on, so raises never hide them.
    """
    past = EpsRevisionsState([a for a in each_once(actions)
                              if a.action_date_iso[:10] <= day.isoformat()])
    out = {}
    for ticker in EPS_REVISIONS_TICKERS:
        score = compute_rolling_score(past, window, ticker=ticker, today=day)
        out[STOCKS[ticker]] = (score["score_bearish"], score["score_bullish"])
    return out


def judge(actions: list[BrokerAction], day: date) -> Step:
    """“Profit estimates cut” as of `day`, with the figure that decides."""
    month, week = balance(actions, day), balance(actions, day, 7)
    stock = min(month, key=lambda s: month[s][0])
    if month[stock][0] < -ON:
        return Step(day, FIRED, f"{stock} has {number(-month[stock][0], 1)} points of analyst cuts in 30 days, "
                                f"the limit is {number(ON)}")
    stock = min(week, key=lambda s: week[s][0])
    if week[stock][0] < -EARLY:
        return Step(day, PARTIAL, f"{stock} got {number(-week[stock][0], 1)} points of analyst cuts within 7 days")
    first = (day - timedelta(days=30)).isoformat()
    large = [a for a in each_once(actions) if a.ticker in STOCKS and first <= a.action_date_iso[:10] <= day.isoformat()
             and (a.target_price_pct_change or 0) < -ONE_CUT]
    if large:
        a = min(large, key=lambda a: a.target_price_pct_change)
        return Step(day, PARTIAL, f"{broker_name(a)} cut its {STOCKS[a.ticker]} target by "
                                  f"{number(-a.target_price_pct_change)}% on "
                                  f"{day_text(date.fromisoformat(a.action_date_iso[:10]), weekday=False)}")
    return Step(day, NOT_FIRED, f"No cut of a target by more than {number(ONE_CUT)}% in the last 30 days, and "
                                f"no stock with more than {number(ON)} points of cuts")


def steps(actions: list[BrokerAction], after: date, until: date) -> list[Step]:
    """The signal on every day of the period. Old cuts drop out on a day of their own."""
    return [judge(actions, after + timedelta(days=n)) for n in range(1, (until - after).days + 1)]


def in_period(actions: list[BrokerAction], after: date, until: date) -> list[Analyst]:
    """Broker notes of the period on the three memory makers, by day, largest first."""
    out = [_shown(a) for a in each_once(actions) if a.source != CONSENSUS and a.ticker in STOCKS
           and after < date.fromisoformat(a.action_date_iso[:10]) <= until]
    return sorted(out, key=lambda x: (x.day, -abs(x.points)))


def weightiest(actions: list[BrokerAction], day: date, most: int = 3) -> list[Analyst]:
    """Per stock the moves of the last 30 days with the most points, consensus readings included."""
    out = []
    for ticker in EPS_REVISIONS_TICKERS:
        own = [_shown(a) for a in each_once(actions) if a.ticker == ticker and a.score
               and timedelta(0) <= day - date.fromisoformat(a.action_date_iso[:10]) <= timedelta(days=30)]
        out += sorted(own, key=lambda a: -abs(a.points))[:most]
    return out


def _shown(a: BrokerAction) -> Analyst:
    before, after = a.target_price_prior, a.target_price_new
    what = AMOUNTS.sub("", a.rating_change_label or "").strip()
    if a.source == CONSENSUS:
        what = "more cuts than raises" if a.score < 0 else "more raises than cuts"
    elif not what and before and after:
        what = "Target cut" if after < before else "Target raised" if after > before else "Target kept"
    return Analyst(date.fromisoformat(a.action_date_iso[:10]),
                   "Consensus" if a.source == CONSENSUS else broker_name(a), STOCKS[a.ticker], before, after,
                   "$" if a.ticker == "MU" else "₩", what, a.score, str(a.tier or ""), a.fy27_eps_pct_change,
                   a.source or "")
