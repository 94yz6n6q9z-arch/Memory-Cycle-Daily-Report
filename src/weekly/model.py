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

from src.config import PHASE5_TROUGH_ANCHORS_FROM_PEAK
from src.weekly.catalog import CATALOG, ORDER, TIER, WATCH_ONLY
from src.weekly.period import Period

FIRED, PARTIAL, NOT_FIRED = "Fired", "Partially fired", "Not fired"
RANK = {NOT_FIRED: 0, PARTIAL: 1, FIRED: 2}
CASES = ("base", "bull", "bear")
SWING = 0.05            # how much longer than the weekly change a swing must be to be shown


@dataclass
class Signal:
    id: str
    status: str
    before: Optional[str] = None        # status in the last report, None for a new signal
    since: Optional[date] = None        # day the present status began
    reading: str = ""                   # the computed figure behind it, if there is one
    near: str = ""                      # what little is missing to the next status

    @property
    def name(self) -> str:
        return CATALOG[self.id].name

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
class Scenario:
    case: str                           # base, bull, bear
    chance: int
    chance_before: Optional[int]
    window: tuple[str, str]             # as saved, e.g. ("Q3 2027", "Q4 2027")
    window_before: Optional[tuple[str, str]]
    from_high: float                    # percent, fixed
    level: float                        # price at that depth
    from_here: float                    # percent from the last close, positive if already below


@dataclass
class Price:
    name: str
    close: Optional[float]
    currency: str
    day: Optional[date]
    week: Optional[float]
    month: Optional[float] = None
    quarter: Optional[float] = None
    year: Optional[float] = None
    note: str = ""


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
    growth: float                       # estimated contract growth, percent per quarter
    growth_before: float
    contract_source: str
    contract_age_days: int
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
    why: str = ""


@dataclass
class Analyst:
    day: date
    broker: str
    stock: str
    before: Optional[float]
    after: Optional[float]
    currency: str
    label: str                          # what the broker did, in words
    points: float


@dataclass
class Event:
    day: date
    title: str
    why: str
    exact: bool = True                  # False: expected around this date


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
    scenarios: list[Scenario]
    prices: list[Price]
    big_days: list[dict]
    main_closes: list[tuple[date, float]]
    high: float                         # highest close of SK Hynix in the cycle
    high_day: date
    dram: Dram
    dram_days: list[tuple[date, float]]
    news: list[News] = field(default_factory=list)
    analysts: list[Analyst] = field(default_factory=list)
    # Points of analyst cuts and of raises in 30 days, per stock. Cuts are negative.
    scores: dict[str, tuple[float, float]] = field(default_factory=dict)
    scores_before: dict[str, tuple[float, float]] = field(default_factory=dict)
    events: list[Event] = field(default_factory=list)
    distances: list[str] = field(default_factory=list)
    down: list[str] = field(default_factory=list)                   # sources that failed
    health: list[str] = field(default_factory=list)
    cost_usd: Optional[float] = None
    cost_month: Optional[float] = None  # all weekly reports of the last 30 days
    alarm_reason: str = ""              # the figures behind the tape alarm
    phase_reason: str = ""              # what decided a change of phase
    sample: str = ""                    # says on the page that this is a sample

    def signal(self, signal_id: str) -> Signal:
        return next(s for s in self.signals if s.id == signal_id)

    @property
    def last_moves(self) -> list[Move]:
        """Changes that still stand at the end of the period."""
        return [m for m in self.moves if not m.undone]

    @property
    def target_changes(self) -> str:
        """Counted by code: "SK Hynix 8 cut, 2 raised; Samsung 2 cut"."""
        out = []
        for stock in dict.fromkeys(a.stock for a in self.analysts):
            steps = [a.after - a.before for a in self.analysts if a.stock == stock and a.before and a.after]
            said = [f"{n} {word}" for n, word in ((sum(s < 0 for s in steps), "cut"),
                                                  (sum(s > 0 for s in steps), "raised")) if n]
            if said:
                out.append(f"{stock} {', '.join(said)}")
        return "; ".join(out)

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

    @property
    def carded(self) -> list[Signal]:
        """Signals that get a detail card: moved, partially fired or close to a change."""
        moved = {m.id for m in self.moves}
        return [s for s in self.signals
                if s.id in moved or s.status == PARTIAL or s.near]

    @property
    def quiet(self) -> bool:
        return not self.moves and self.phase == self.phase_before \
            and self.alarm_level == self.alarm_before


@dataclass
class Carry:
    """What the next run needs and no page shows. Saved in the same file as the report."""
    collected_at: datetime              # stories up to this moment were seen
    alarm: dict                         # level, level_since and through (last session judged)
    phase: dict                         # state of the phase rule, also with through
    notes: dict[str, str] = field(default_factory=dict)         # the last assessment of each signal
    pe: dict[str, float] = field(default_factory=dict)          # the last live P/E values
    pe_day: Optional[date] = None
    captive: Optional[int] = None       # score of “HBM demand vs efficiency gains”


def in_order(signals: list[Signal]) -> list[Signal]:
    return sorted(signals, key=lambda s: ORDER.index(s.id))


def scenarios(chances: dict[str, int], windows: dict[str, tuple[str, str]],
              high: float, close: float,
              chances_before: Optional[dict[str, int]] = None,
              windows_before: Optional[dict[str, tuple[str, str]]] = None) -> list[Scenario]:
    """All three cases from one function, one high and one close.

    The depth below the high is fixed, the price level follows from it, and only
    then the distance from today's price. So nothing is counted twice when the
    price has already fallen part of the way.
    """
    out = []
    for case in CASES:
        depth = PHASE5_TROUGH_ANCHORS_FROM_PEAK[case]
        level = high * (1 + depth / 100)
        out.append(Scenario(case, chances[case], (chances_before or {}).get(case),
                            windows[case], (windows_before or {}).get(case),
                            depth, level, (level / close - 1) * 100))
    return out


QUARTER = re.compile(r"Q([1-4])\s*(20\d\d)")
MONTHS = ("January February March April May June July August September October "
          "November December").split()


def window_start(text: str) -> Optional[date]:
    """First day of `Q3 2027` or `September 2026`."""
    quarter = QUARTER.search(text or "")
    if quarter:
        return date(int(quarter[2]), 3 * int(quarter[1]) - 2, 1)
    month = re.search(r"([A-Z][a-z]+)\s+(20\d\d)", text or "")
    if month and month[1] in MONTHS:
        return date(int(month[2]), MONTHS.index(month[1]) + 1, 1)
    return None


# How far one change of status may move the chances of the bear and the bull
# case, in points. From the rules the daily writer follows; here they are the
# outer limit that code enforces.
UP = {1: (4, 2), 2: (6, 3), 3: (8, 5), 4: (8, 5)}       # a signal turns on: bear +, bull −
DOWN = {1: (4, 2), 2: (6, 4), 3: (8, 5), 4: (8, 8)}     # it steps back: bear −, bull +


def allowed_chances(before: dict[str, int], moves: list[Move],
                    alarm_change: int = 0) -> dict[str, tuple[int, int]]:
    """Lowest and highest chance for the bear and the bull case.

    Without a change of status nothing may move. A change of the tape alarm
    counts like one Tier 3 signal.
    """
    bear, bull = [before["bear"]] * 2, [before["bull"]] * 2
    steps = [(TIER[m.id], m.up) for m in moves if not m.undone and m.id not in WATCH_ONLY]
    if alarm_change:
        steps.append((3, alarm_change > 0))
    for tier, up in steps:
        on_bear, on_bull = (UP if up else DOWN)[tier]
        bear[1 if up else 0] += on_bear if up else -on_bear
        bull[0 if up else 1] += -on_bull if up else on_bull
    return {"bear": (max(1, bear[0]), bear[1]), "bull": (max(1, bull[0]), bull[1])}


def settle_chances(proposed: dict[str, int], before: dict[str, int], moves: list[Move],
                   alarm_change: int = 0) -> tuple[dict[str, int], list[str]]:
    """The writer's chances, corrected to the limits. Also says what was corrected."""
    limits = allowed_chances(before, moves, alarm_change)
    asked = {case: int(round(float(proposed.get(case, before[case])))) for case in limits}
    out = {case: min(max(asked[case], low), high) for case, (low, high) in limits.items()}
    # The base case is what remains, and always the most likely one.
    while 100 - out["bear"] - out["bull"] <= max(out.values()):
        out[max(out, key=out.get)] -= 1
    notes = [f"{case} case: {asked[case]}% corrected to {out[case]}%"
             for case in limits if out[case] != asked[case]]
    out["base"] = 100 - out["bear"] - out["bull"]
    return out, notes
