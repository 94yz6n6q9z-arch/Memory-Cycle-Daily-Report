"""Coming events that can move a signal.

Three sources: dates a company has confirmed for this quarter (Finnhub), events
that return every month, and the list below. Entries marked `about` follow last
year's pattern and are shown as "about". `gap` says when this list, or the one
of market holidays, needs new entries, so neither can run empty unnoticed.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Iterable, Optional

from src.weekly.model import Event
from src.weekly.period import CALENDAR_UNTIL

AHEAD = 35              # days shown: five weeks, so the next results of SK Hynix or Micron are often among them
SOON = 60               # `gap` speaks up when a list ends earlier than this
EARNINGS, INDUSTRY, FAIR, MACRO = "Earnings", "Industry data", "Conference", "Macro"

# What a kind of event is about, and the signals it can move.
CAPEX = ("Spending plans for the coming quarters", EARNINGS, "t3_capex_plateau", "t2_hyperscaler_capex_revenue")
MEMORY = ("Outlook, prices and stocks of a memory maker", EARNINGS, "t4_guidance_cuts", "t3_eps_miss_guidance")
FIRST = ("The first hint at profit and prices", EARNINGS, "t4_guidance_cuts", "t3_eps_miss_guidance")
TOOLS = ("Orders for chip machines", EARNINGS, "t3_wfe_orders_crack")
AI_CHIPS = ("Orders and outlook for AI chips, the largest buyer of HBM", EARNINGS, "t2_capex_parabolic")
FOUNDRY = ("Its spending plan is a first hint at the demand for AI chips", EARNINGS, "t2_capex_parabolic")


def _on(day: str, title: str, why: str, kind: str, *signals: str) -> Event:
    return Event(date.fromisoformat(day), title, why, True, kind, list(signals))


def _about(day: str, title: str, why: str, kind: str, *signals: str) -> Event:
    return Event(date.fromisoformat(day), title, why, False, kind, list(signals))


LISTED = [
    _on("2026-10-28", "SK Hynix: third-quarter results", *MEMORY),
    _about("2026-10-29", "Samsung: full third-quarter results", *MEMORY),
    _on("2026-12-31", "US approvals for the Korean fabs in China end",
        "Samsung in Xi'an, SK Hynix in Wuxi and Dalian need new ones to bring in US equipment", MACRO),
    _on("2027-01-02", "US chip export act becomes law at the latest",
        "China has warned it will respond; Samsung and SK Hynix run large fabs there", MACRO, "t3_wfe_orders_crack"),
    _on("2027-01-06", "CES in Las Vegas, until 9 January", "Samsung and SK Hynix show new memory chips", FAIR,
        "t1_competitor_dynamics"),
    _about("2027-01-08", "Samsung: first figures for the fourth quarter", *FIRST),
    _on("2027-01-14", "TSMC: fourth-quarter results", *FOUNDRY),
    _about("2027-01-27", "ASML: fourth-quarter results", *TOOLS),
    _about("2027-01-28", "SK Hynix: fourth-quarter results", *MEMORY),
    _about("2027-01-28", "Microsoft and Meta: results", *CAPEX),
    _about("2027-01-29", "Samsung: full fourth-quarter results", *MEMORY),
    _about("2027-02-04", "Alphabet and Amazon: results", *CAPEX),
    _about("2027-02-11", "Applied Materials: results", *TOOLS),
    _about("2027-02-24", "NVIDIA: results", *AI_CHIPS),
    _about("2027-03-16", "NVIDIA GTC conference", "New chips and how much HBM they carry", FAIR,
           "t1_decode_hbm_captive_ratio"),
    _about("2027-03-18", "Micron: results", *MEMORY),
    _about("2027-04-07", "Samsung: first figures for the first quarter", *FIRST),
    _about("2027-04-15", "TSMC: first-quarter results", *FOUNDRY),
    _about("2027-04-21", "ASML: first-quarter results", *TOOLS),
    _about("2027-04-22", "SK Hynix: first-quarter results", *MEMORY),
    _about("2027-04-29", "Microsoft, Meta, Alphabet and Amazon: results", *CAPEX),
    _about("2027-05-13", "Applied Materials: results", *TOOLS),
    _about("2027-05-26", "NVIDIA: results", *AI_CHIPS),
    _about("2027-06-24", "Micron: results", *MEMORY),
    _about("2027-07-07", "Samsung: first figures for the second quarter", *FIRST),
    _about("2027-07-15", "TSMC: second-quarter results", *FOUNDRY),
    _about("2027-07-21", "ASML: second-quarter results", *TOOLS),
    _about("2027-07-28", "SK Hynix: second-quarter results", *MEMORY),
    _about("2027-07-29", "Microsoft, Meta, Alphabet and Amazon: results", *CAPEX),
]

# Companies whose confirmed date replaces the "about" date, by the word in the title.
COMPANIES = {"MU": "Micron", "NVDA": "NVIDIA", "MSFT": "Microsoft", "META": "Meta",
             "GOOGL": "Alphabet", "AMZN": "Amazon", "AMAT": "Applied Materials", "ASML": "ASML",
             "TSM": "TSMC"}
SAME_EVENT = 21         # days between the expected and the confirmed date
SAME_DAY = 3            # and between two exact dates of one event


def _monthly(day: date, until: date) -> list[Event]:
    """On the 1st South Korea publishes its exports and TrendForce's contract price of the month before."""
    out, month = [], day.replace(day=1)
    while month <= until:
        out.append(Event(month, f"Korean exports and the DDR5 contract price of {month - timedelta(days=1):%B}",
                         "The first hard figures on volume and price; the DRAM matrix follows this price", True, INDUSTRY,
                         ["t1_spot_decline", "t2_spot_contract_spread", "t3_contract_decline", "t4_yoy_asp_negative"]))
        month = (month + timedelta(days=32)).replace(day=1)
    return out


def coming(day: date, confirmed: Optional[dict[str, date]] = None, days: int = AHEAD,
           listed: Optional[list[Event]] = None) -> list[Event]:
    """Events after `day`, in date order."""
    until = day + timedelta(days=days)
    events = list(LISTED if listed is None else listed)
    for ticker, exact in (confirmed or {}).items():
        name = COMPANIES.get(ticker)
        if name and any(e.exact and name in e.title and abs((e.day - exact).days) <= SAME_DAY for e in events):
            continue            # the company has named the day itself; the service is off by a time zone
        near = [e for e in events if name and not e.exact and name in e.title
                and "GTC" not in e.title and abs((e.day - exact).days) <= SAME_EVENT]
        if near:
            old = min(near, key=lambda e: abs((e.day - exact).days))
            title = f"{name}: {old.title.split(': ', 1)[-1]}"
            events.append(replace(old, day=exact, title=title, exact=True))
            events[events.index(old)] = _less(old, name)
        elif name:
            why, kind, *moves = (CAPEX if ticker in ("MSFT", "META", "GOOGL", "AMZN") else MEMORY if ticker == "MU"
                                 else TOOLS if ticker in ("AMAT", "ASML") else FOUNDRY if ticker == "TSM" else AI_CHIPS)
            events.append(Event(exact, f"{name}: results", why, True, kind, moves))
    events += _monthly(day, until)
    return sorted((e for e in events if e.title and day < e.day <= until), key=lambda e: (e.day, e.title))


def _less(event: Event, name: str) -> Event:
    """The expected entry without the company that has confirmed its own date."""
    names, _, rest = event.title.partition(": ")
    left = [n for n in names.replace(" and ", ", ").split(", ") if n != name]
    if not left:
        return replace(event, title="")
    joined = left[0] if len(left) == 1 else f"{', '.join(left[:-1])} and {left[-1]}"
    return replace(event, title=f"{joined}: {rest}")


def last_results(day: date, known: Iterable[str] = ()) -> list[str]:
    """When SK Hynix and Samsung last reported. Articles repeat such figures for weeks, and without the day they pass
    for news. `known`: makers whose figures are on file."""
    out = []
    for name in ("SK Hynix", "Samsung"):
        told = [e for e in LISTED if e.day <= day and e.title.startswith(f"{name}: ") and e.title.endswith("results")]
        if told and name not in known:
            last = max(told, key=lambda e: e.day)
            out.append(f"{name}: {last.title.partition(': ')[2]} came {'on' if last.exact else 'about'} "
                       f"{last.day:%a} {last.day.day} {last.day:%b %Y}. What they said is known, not news.")
    return out


def gap(day: date) -> str:
    """A line for the report when a list is about to run out."""
    lists = {"events": max(e.day for e in LISTED), "market holidays": CALENDAR_UNTIL}
    return " ".join(f"The list of {name} ends on {last.day} {last:%B %Y} and needs new entries."
                    for name, last in lists.items() if last - day <= timedelta(days=SOON))
