"""Everything a weekly report states, final before a sentence is written.

The fixed rules and the signal step fill this in. The writer only adds text to
it, the page only shows it, and the check compares the two. So no status, date
or figure on the page can come from the writer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

from src.weekly.catalog import LABEL, ORDER, TIER, WATCH_ONLY
from src.weekly.period import Period

FIRED, PARTIAL, NOT_FIRED = "Fired", "Partially fired", "Not fired"
RANK = {NOT_FIRED: 0, PARTIAL: 1, FIRED: 2}
SWING = 0.05            # how much longer than the weekly change a swing must be to be shown
KOREAN = re.compile(r"[\uac00-\ud7a3]")


@dataclass
class Signal:
    id: str
    status: str
    before: Optional[str] = None        # status in the last report, None for a new signal
    since: Optional[date] = None        # day the present status began
    reading: str = ""                   # where it stands, if a figure says it
    fresh: str = ""                     # what the week changed in that figure
    stand: str = ""                     # where it stood in the last report, if the status is still the same

    @property
    def name(self) -> str:
        return LABEL[self.id]

    @property
    def tier(self) -> int:
        return TIER[self.id]

    @property
    def counted(self) -> bool:
        return self.id not in WATCH_ONLY

    @property
    def moved(self) -> bool:
        return self.before is not None and self.before != self.status


@dataclass
class Move:
    """One change of status, on the day it happened."""
    id: str
    before: str
    after: str
    day: date
    reason: str = ""                    # what the signal step or the rule recorded
    reversal: str = ""                  # downgrades: the stored reason for stepping back
    undone: bool = False                # the week ended where it began
    news: list[int] = field(default_factory=list)          # the item that decided it, by number

    @property
    def up(self) -> bool:
        return RANK[self.after] > RANK[self.before]


@dataclass
class Price:
    name: str
    close: Optional[float]
    currency: str
    day: Optional[date]
    session: Optional[float] = None     # percent on the last day alone
    week: Optional[float] = None        # percent since the last report
    month: Optional[float] = None
    quarter: Optional[float] = None
    half: Optional[float] = None
    year: Optional[float] = None
    note: str = ""
    ticker: str = ""


@dataclass
class Contract:
    """The contract price of a DDR5 16Gb chip, set once a month."""
    usd: float
    month: date                         # its last day
    known: date                         # when the price was published
    growth: float                       # percent in three months: the contract growth of the matrix
    in_a_month: float
    in_a_year: Optional[float] = None
    above_spot_since: Optional[date] = None     # first day of the present time with a lower spot price
    before_fall: Optional[float] = None         # the one from before its fall, if spot has to get above that (dram.to_reach)
    rises: int = 0                      # in the month of a first fall: how many months in a row it had risen before
    at_least: bool = False              # the file begins within those months


@dataclass
class Dram:
    spot: float
    spot_day: date
    spot_before: float
    average: float                      # weekly mean
    high: float                         # highest weekly mean in 12 weeks
    high_week: date
    fall: float                         # percent below that high
    fall_before: float
    contract: Contract
    contract_before: Contract
    cell: tuple[int, int]
    cell_before: tuple[int, int]
    note: str = ""


@dataclass
class News:
    number: int
    title: str
    source: str
    url: str
    day: date
    signals: list[str] = field(default_factory=list)
    why: str = ""                       # what the sorting step noted about it: a help, no source
    own: str = ""                       # the words of the source itself, as far as there are any besides the title

    @property
    def says(self) -> str:
        """What a sentence may rest on. With a Korean title its note as well: the checks by code read English."""
        return " ".join(x for x in (self.title, self.own, self.why if KOREAN.search(self.title) else "") if x)


@dataclass
class Crowd:
    """How many analyst houses have turned on a stock, or on the three memory makers together."""
    stock: str                          # empty: all three
    status: str                         # what the rule says about it
    turned: list[str]
    known: int                          # houses that follow it
    leaders: dict[str, str]             # Morgan Stanley and Goldman Sachs: why they have turned, empty if they have not
    average: str = ""                   # the average profit estimate, if it fell by 10%


@dataclass
class Event:
    day: date
    title: str
    why: str
    exact: bool = True                  # False: expected around this date
    kind: str = ""                      # Earnings, Industry data …
    signals: list[str] = field(default_factory=list)            # those it can move


@dataclass
class Use:
    """One kind of AI use in the half-yearly research."""
    name: str
    share: float                        # of all tokens, percent
    share_before: float                 # before the last research
    length: int                         # tokens of a typical request
    length_before: int
    found: Optional[int] = None         # what the research found, if a set minimum holds the length above it


@dataclass
class Research:
    """The half-yearly research behind the captive ratio."""
    day: date
    next: date
    uses: list[Use]
    average: int                        # tokens of an average request
    average_before: int
    average_found: int                  # without the set minimum
    score_found: int                    # the score that would follow from it
    memory: float                       # GB for a million tokens, of the most efficient large model
    memory_before: float
    model: str
    model_before: str


@dataclass
class Captive:
    """The HBM captive ratio: how much AI depends on HBM, from 0 to 100."""
    score: int
    before: Optional[int]               # score in the last report
    cell: tuple[int, int]               # row and column of its matrix, from 1: what the market buys
    needed: tuple[int, int]             # the same for what the AI models in use need
    memory: float                       # GB for a million tokens
    model: str                          # the AI model this is taken from
    context: int                        # tokens of an average request
    sales: float = 0.0                  # what the large cloud companies sell in AI, $ billion a year
    growth: Optional[float] = None      # against a year ago, percent
    quarter: str = ""                   # the newest one in these sales, "2026-Q1"
    others: list[tuple[str, str]] = field(default_factory=list)     # chips without HBM, their share of AI computing
    trend: str = ""                     # DRAM prices of 90 days: rising, flat or falling
    ahead: str = ""                     # what would move the score
    research: Optional[Research] = None


@dataclass
class Source:
    """One source and how it answered."""
    name: str
    kind: str
    health: str                         # ok, warn, fail, quiet, skipped
    items: int = 0
    milliseconds: int = 0
    detail: str = ""
    since: Optional[date] = None        # end of the first report in a row in which it failed or brought nothing


@dataclass
class Parabola:
    """The circuit breaker in parabola mode: the figures of the run, for the box on top and the writer."""
    state: str                          # "live": the stop holds · "exited": the stop was hit and the run is not over
    brand: date                         # the day SK Hynix was branded a parabola candidate
    entry: float                        # its close on that day
    high: float                         # highest close since, up to the exit
    high_day: date
    close: float                        # the last close judged
    stop: Optional[float] = None        # live: a close below this on the next session is the exit · exited: the stop
                                        # that the close of the exit day fell below
    first_stop: Optional[float] = None
    doubled: Optional[date] = None      # the day the highest close had doubled the entry
    excused: list[date] = field(default_factory=list)   # closes below the stop on market-wide shock days
    exit_day: Optional[date] = None
    exit_price: Optional[float] = None
    new_high: bool = False              # the price has made a new high since the exit
    run_high: Optional[float] = None    # highest close of the run, also after the exit
    alarm: int = 0                      # what the tape alarm reads on its own
    alarm_since: Optional[date] = None


@dataclass
class Report:
    period: Period
    signals: list[Signal]
    moves: list[Move]
    phase: int
    phase_since: Optional[date]
    phase_before: int
    alarm_level: int
    alarm_since: Optional[date]
    alarm_before: int
    prices: list[Price]
    big_days: list[dict]                # for the writer
    main_closes: list[tuple[date, float]]
    high: float                         # highest close of SK Hynix in the cycle
    high_day: date
    dram: Dram
    dram_days: list[tuple[date, float]] = field(default_factory=list)       # every saved spot price
    contracts: list[tuple[date, float]] = field(default_factory=list)       # contract price at the end of each month
    growths: list[tuple[date, float]] = field(default_factory=list)         # and its percent over three months
    news: list[News] = field(default_factory=list)
    crowds: list[Crowd] = field(default_factory=list)           # all three stocks together, then each alone
    crowd_days: list[tuple[date, int, int]] = field(default_factory=list)       # houses turned and known, one year
    leader_days: dict[str, date] = field(default_factory=dict)  # since when each leader has turned
    steps: list[tuple[str, date, str]] = field(default_factory=list)    # house, day, what it did; the leaders first
    steps_count: str = ""               # the same as a count
    events: list[Event] = field(default_factory=list)
    warned: Optional[date] = None       # since when the peak warning stands, in phase 5 the day it came
    phase_called: str = ""              # when the warning and the call to get out came, in phase 5
    phase_next: str = ""                # what ends phase 5 or starts it
    down: list[str] = field(default_factory=list)                   # sources that failed
    health: list[str] = field(default_factory=list)
    cost_usd: Optional[float] = None
    cost_month: Optional[float] = None  # all weekly reports of the last 30 days
    alarm_reason: str = ""              # the figures behind the tape alarm
    phase_reason: str = ""              # what decided a change of phase
    sample: str = ""                    # says on the page that this is a sample
    alarm_until: str = ""               # when the alarm steps down
    results: list[str] = field(default_factory=list)    # the last ones of the memory makers, for the writer
    weeks: list[tuple[date, float]] = field(default_factory=list)       # SK Hynix, one close a week since 2023
    captive: Optional[Captive] = None
    sources: list[Source] = field(default_factory=list)
    rules: int = 1                      # version of the rules behind it (signals.RULES)
    parabola: Optional[Parabola] = None         # set while the circuit breaker is in parabola mode

    def signal(self, signal_id: str) -> Signal:
        return next(s for s in self.signals if s.id == signal_id)

    @property
    def last_moves(self) -> list[Move]:
        """Changes that still stand at the end of the period."""
        return [m for m in self.moves if not m.undone]

    @property
    def signal_moves(self) -> list[Move]:
        """The same without the two that are only watched: there an indicator changed, no signal fired."""
        return [m for m in self.last_moves if m.id not in WATCH_ONLY]

    def news_on(self, signal: Signal) -> bool:
        """A change or a story of the week. Else there is nothing new to say."""
        return signal.moved or any(signal.id in n.signals for n in self.news)

    def tier_count(self, tier: int, before: bool = False) -> tuple[int, int, int]:
        """(fired or partially fired, of these partially, all) among counted signals."""
        states = [(s.before or NOT_FIRED) if before else s.status
                  for s in self.signals if s.tier == tier and s.counted]
        return (sum(s != NOT_FIRED for s in states), states.count(PARTIAL), len(states))

    @property
    def swing(self) -> Optional[tuple[tuple[date, float], tuple[date, float]]]:
        """Highest and lowest SK Hynix close of the period, in date order.

        None unless the way between them is much longer than the change over the
        whole period, so that a crash with a rebound cannot hide in a small number.
        """
        before = [c for c in self.main_closes if c[0] <= self.period.after][-1:]
        path = before + [c for c in self.main_closes if self.period.contains(c[0])]
        if len(path) < 3:
            return None
        ends = sorted((max(path, key=lambda c: c[1]), min(path, key=lambda c: c[1])))
        whole = path[-1][1] / path[0][1] - 1
        way = ends[1][1] / ends[0][1] - 1
        return (ends[0], ends[1]) if abs(way) - abs(whole) >= SWING else None


@dataclass
class Carry:
    """What the next run needs and no page shows. Saved in the same file as the report."""
    collected_at: datetime              # stories up to this moment were seen
    alarm: dict                         # level, level_since and through (last session judged); in parabola mode
                                        # also own (the tape alarm itself) and parabola (the figures of the run)
    phase: dict                         # state of the phase rule, also with through
    notes: dict[str, str] = field(default_factory=dict)         # the last assessment of each signal
    pe: dict[str, float] = field(default_factory=dict)          # the last live P/E values
    pe_day: Optional[date] = None
    cash: Optional[float] = None        # share of cash flow the cloud companies spend, percent
    captive: Optional[int] = None       # score of the HBM captive ratio
    analysts: Optional[int] = None      # lines in the memory of the analyst houses


def in_order(signals: list[Signal]) -> list[Signal]:
    return sorted(signals, key=lambda s: ORDER.index(s.id))
