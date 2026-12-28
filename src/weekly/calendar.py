"""Coming events that can move a signal.

Three sources: dates a company has confirmed for this quarter (Finnhub), events
that return every month, and the list below. Entries marked `about` follow last
year's pattern and are shown as "about". `gap` says when this list, or the one
of market holidays, needs new entries, so neither can run empty unnoticed.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from src.weekly.model import Event
from src.weekly.period import CALENDAR_UNTIL

AHEAD = 45              # days shown
SOON = 28               # `gap` speaks up when a list ends earlier than this


def _on(day: str, title: str, why: str) -> Event:
    return Event(date.fromisoformat(day), title, why, True)


def _about(day: str, title: str, why: str) -> Event:
    return Event(date.fromisoformat(day), title, why, False)


CAPEX = "Spending plans decide “Cloud spending levelling off” and “Cloud spending vs cash flow”"
MEMORY = "Outlook, prices and stocks: “Memory maker cuts its outlook” and “Profit miss, outlook kept”"
TOOLS = "Orders decide “Chip equipment orders falling”"

LISTED = [
    _on("2026-12-31", "US approvals for the Korean fabs in China end",
        "Samsung in Xi'an, SK Hynix in Wuxi and Dalian need new ones to bring in US equipment"),
    _on("2027-01-02", "US chip export act becomes law at the latest",
        "China has warned it will respond; Samsung and SK Hynix run large fabs there"),
    _on("2027-01-06", "CES in Las Vegas, until 9 January", "Samsung and SK Hynix show new memory chips"),
    _about("2027-01-08", "Samsung: first figures for the fourth quarter", MEMORY),
    _on("2027-01-14", "TSMC: fourth-quarter results", "Its spending plan is the first hint for AI chip demand in 2027"),
    _about("2027-01-27", "ASML: fourth-quarter results", TOOLS),
    _about("2027-01-28", "SK Hynix: fourth-quarter results", MEMORY),
    _about("2027-01-28", "Microsoft and Meta: results", CAPEX),
    _about("2027-01-29", "Samsung: full fourth-quarter results", MEMORY),
    _about("2027-02-04", "Alphabet and Amazon: results", CAPEX),
    _about("2027-02-11", "Applied Materials: results", TOOLS),
    _about("2027-02-24", "NVIDIA: results", "Orders and outlook for AI chips, the largest buyer of HBM"),
    _about("2027-03-16", "NVIDIA GTC conference", "New chips and how much HBM they carry"),
    _about("2027-03-18", "Micron: results", MEMORY),
    _about("2027-04-07", "Samsung: first figures for the first quarter", MEMORY),
    _about("2027-04-15", "TSMC: first-quarter results", "Its spending plan is a hint for AI chip demand"),
    _about("2027-04-21", "ASML: first-quarter results", TOOLS),
    _about("2027-04-22", "SK Hynix: first-quarter results", MEMORY),
    _about("2027-04-29", "Microsoft, Meta, Alphabet and Amazon: results", CAPEX),
    _about("2027-05-13", "Applied Materials: results", TOOLS),
    _about("2027-05-26", "NVIDIA: results", "Orders and outlook for AI chips, the largest buyer of HBM"),
    _about("2027-06-24", "Micron: results", MEMORY),
    _about("2027-07-07", "Samsung: first figures for the second quarter", MEMORY),
    _about("2027-07-15", "TSMC: second-quarter results", "Its spending plan is a hint for AI chip demand"),
    _about("2027-07-21", "ASML: second-quarter results", TOOLS),
    _about("2027-07-28", "SK Hynix: second-quarter results", MEMORY),
    _about("2027-07-29", "Microsoft, Meta, Alphabet and Amazon: results", CAPEX),
]

# Companies whose confirmed date replaces the "about" date, by the word in the title.
COMPANIES = {"MU": "Micron", "NVDA": "NVIDIA", "MSFT": "Microsoft", "META": "Meta",
             "GOOGL": "Alphabet", "AMZN": "Amazon", "AMAT": "Applied Materials", "ASML": "ASML",
             "TSM": "TSMC"}
SAME_EVENT = 21         # days between the expected and the confirmed date


def _monthly(day: date, until: date) -> list[Event]:
    """Korean exports on the 1st, TrendForce contract prices at the end of a month."""
    out, month = [], day.replace(day=1)
    while month <= until:
        following = (month + timedelta(days=32)).replace(day=1)
        out.append(Event(month, "Korean exports of the past month",
                         "Chip exports are the first hard figure on volume and price"))
        out.append(Event(following - timedelta(days=1), "TrendForce contract prices of the month",
                         "Decides “Contract prices falling” and feeds the DRAM matrix", False))
        month = following
    return out


def coming(day: date, confirmed: Optional[dict[str, date]] = None, days: int = AHEAD,
           listed: Optional[list[Event]] = None) -> list[Event]:
    """Events after `day`, in date order."""
    until = day + timedelta(days=days)
    events = list(LISTED if listed is None else listed)
    for ticker, exact in (confirmed or {}).items():
        name = COMPANIES.get(ticker)
        near = [e for e in events if name and not e.exact and name in e.title
                and "GTC" not in e.title and abs((e.day - exact).days) <= SAME_EVENT]
        if near:
            old = min(near, key=lambda e: abs((e.day - exact).days))
            title = f"{name}: {old.title.split(': ', 1)[-1]}"
            events.append(Event(exact, title, old.why, True))
            events[events.index(old)] = _less(old, name)
        elif name:
            events.append(Event(exact, f"{name}: results", CAPEX if ticker in ("MSFT", "META", "GOOGL", "AMZN")
                                else MEMORY if ticker == "MU" else TOOLS if ticker in ("AMAT", "ASML")
                                else "Outlook for AI chips", True))
    events += _monthly(day, until)
    return sorted((e for e in events if e.title and day < e.day <= until), key=lambda e: (e.day, e.title))


def _less(event: Event, name: str) -> Event:
    """The expected entry without the company that has confirmed its own date."""
    names, _, rest = event.title.partition(": ")
    left = [n for n in names.replace(" and ", ", ").split(", ") if n != name]
    if not left:
        return Event(event.day, "", "", False)
    joined = left[0] if len(left) == 1 else f"{', '.join(left[:-1])} and {left[-1]}"
    return Event(event.day, f"{joined}: {rest}", event.why, event.exact)


def gap(day: date) -> str:
    """A line for the report when a list is about to run out."""
    lists = {"events": max(e.day for e in LISTED), "market holidays": CALENDAR_UNTIL}
    return " ".join(f"The list of {name} ends on {last.day} {last:%B %Y} and needs new entries."
                    for name, last in lists.items() if last - day <= timedelta(days=SOON))
