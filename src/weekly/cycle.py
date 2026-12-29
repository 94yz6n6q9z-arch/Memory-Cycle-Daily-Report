"""When the boom ends: the warning, the call to get out, and the way back.

The tiers say how ripe the cycle is, not when to leave. On 22 June 2026, the day of SK Hynix's record, 4 of the 6 signals
of Tier 1 and 5 of the 7 of Tier 2 were on, and none of the 6 of Tier 3, which was meant to turn on at the peak. The first
two came on 8 August, 51% below the record. The rule of the daily report waits for Tier 3 or for the analysts, whose
moves it could not see, and called the end of the boom on that day.

So the tiers only open the door here. The cycle is ripe while many of their signals are on. Then those who move first
decide: the large analyst houses (analysts.py) and the price itself (the tape alarm).

  Warning   ripe, and the analysts have begun to turn
  Get out   ripe, and on two trading days one of these holds: the tape alarm says SELL, the analysts have turned, or the
            price is 20% below its high of 90 days while the analysts have begun to turn
  Back      on two trading days the price is within 10% of its record, none of these reasons is left, and Tier 3 is calm

Played back over 2026 the warning comes on 29 June, 10% below the record, and the call on 3 July, 17% below it. The tape
alarm was set after this very fall, so this shows that the rule fits, not that it will be as early the next time.

The old rule went back to a boom as soon as the price passed its high of 90 days. From January 2027 on that would have
been any bounce, with the shares still more than half below their record.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Optional

import pandas as pd

from src.analysis.phase_detector import PHASE_4_LABEL, PHASE_5_LABEL
from src.weekly.catalog import ESTIMATES, LABEL, TIER, WATCH_ONLY
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import FIRED, NOT_FIRED
from src.weekly.replay import trading_days, up_to

RIPE = {1: 3, 2: 4}                     # tier → signals fully fired
RIPE_FOR = timedelta(days=90)           # after the last day on which so many were
SELL = 3                                # level of the tape alarm
HIGH = timedelta(days=90)
FALL = 20                               # percent below the highest close of that time
LATE = 2                                # signals of Tier 3 fully fired
NEAR = 10                               # percent below the record
ALARM, ANALYSTS, PRICE, TIER_3 = "alarm", "analysts", "price", "tier 3"
SENTIMENT = f"“{LABEL[ESTIMATES]}”"


@dataclass
class View:
    """What the rule looks at on the evening of one trading day."""
    close: float
    high: float                         # highest close of 90 days
    record: float                       # highest close of all
    alarm: int                          # level of the tape alarm
    analysts: str                       # status of the signal
    fired: dict[int, int]               # tier → signals fully fired
    ripe: bool = False

    @property
    def fall(self) -> float:
        return round((1 - self.close / self.high) * 100, 6)

    @property
    def full(self) -> bool:
        """So many signals are on today that the cycle is ripe."""
        return all(self.fired[tier] >= least for tier, least in RIPE.items())

    @property
    def reasons(self) -> list[str]:
        """To leave. Without a ripe cycle only a full Tier 3 with a falling price counts, as in the old rule."""
        if not self.ripe:
            return [TIER_3] if self.fired[3] >= LATE and self.fall >= FALL else []
        return [name for name, holds in ((ALARM, self.alarm >= SELL), (ANALYSTS, self.analysts == FIRED),
                                         (PRICE, self.fall >= FALL and self.analysts != NOT_FIRED)) if holds]

    @property
    def recovered(self) -> bool:
        return (self.close >= self.record * (1 - NEAR / 100) and self.alarm < SELL and self.analysts != FIRED
                and self.fired[3] < LATE)


def look(closes: pd.Series, day: date, statuses: dict[str, str], alarm: int) -> View:
    past = up_to(closes, day).dropna()
    fired = {tier: sum(TIER[i] == tier and s == FIRED and i not in WATCH_ONLY for i, s in statuses.items() if i in TIER)
             for tier in (1, 2, 3, 4)}
    return View(float(past.iloc[-1]), float(past.loc[pd.Timestamp(day - HIGH):].max()), float(past.max()), alarm,
                statuses.get(ESTIMATES, NOT_FIRED), fired)


def phase(closes: pd.Series, state: dict, until: date, statuses_on: Callable[[date], dict[str, str]],
          alarm_on: Callable[[date], int]) -> tuple[list[dict], dict]:
    """The phase on every session after the last one judged (`through`), and the state for the next report.

    The state keeps the names of the daily report, so that it can take over. Own names: ripe_iso, the last day with
    enough signals on; warned_iso, since when the warning stands; seen_iso, the first of the two days a change needs.
    """
    state, out = dict(state), []
    for day in trading_days(closes, date.fromisoformat(state["through"]), until):
        view, today, was = look(closes, day, statuses_on(day), alarm_on(day)), day.isoformat(), state.get("current_phase", 4)
        if view.full:
            state["ripe_iso"] = today
        view.ripe = bool(state.get("ripe_iso")) and day - date.fromisoformat(state["ripe_iso"]) <= RIPE_FOR
        if was != 5:
            warned = view.ripe and view.analysts != NOT_FIRED
            state["warned_iso"] = (state.get("warned_iso") or today) if warned else None
        turns = view.recovered if was == 5 else bool(view.reasons)
        new = 9 - was if turns and state.get("seen_iso") else was
        state["seen_iso"] = today if turns and new == was else None
        if new != was:
            state.update(current_phase=new, current_phase_label=PHASE_5_LABEL if new == 5 else PHASE_4_LABEL,
                         phase_5_detected_date_iso=today if new == 5 else None,
                         cycle_peak_price_at_detection=view.record if new == 5 else None,
                         warned_iso=state.get("warned_iso") if new == 5 else None,
                         last_summary_line=f"Phase {was} → {new} on {today} by the rules of the weekly report")
        state.update(through=today, condition_a_first_seen_iso=None, anti_flicker_pending_condition=None,
                     anti_flicker_pending_first_seen_iso=None)
        out.append({"day": day, "phase": new, "changed": new != was, "view": view})
    return out, state


# -------------------------------------------------------------------- texts

def why(day: dict) -> str:
    """What decided a change of phase. `day`: the session of the change."""
    view = day["view"]
    if day["phase"] != 5:
        return (f"On two trading days SK Hynix closed within {NEAR}% of its record, and none of the reasons to stay out "
                "was left.")
    said = {ALARM: "the tape alarm stands at SELL", ANALYSTS: f"{SENTIMENT} is fully fired",
            PRICE: f"SK Hynix is {number(view.fall)}% below its high of 90 days and {SENTIMENT} has begun to fire",
            TIER_3: f"{view.fired[3]} signals of Tier 3 are fully fired and SK Hynix is {number(view.fall)}% below its "
                    "high of 90 days"}
    text = "; ".join(said[r] for r in view.reasons)
    return f"{text[0].upper()}{text[1:]}."


def ahead(view: View, phase: int, alarm: str) -> str:
    """What ends phase 5 or, in phase 4, what starts it, with where each condition stands. `alarm`: its level in words."""
    if phase == 5:
        return (f"Phase 5 ends when SK Hynix closes above {money(round(view.record * (1 - NEAR / 100), -3))} on two days, "
                f"which is {NEAR}% below its record, with the tape alarm off SELL (now {alarm}), {SENTIMENT} not fully fired "
                f"(now: {view.analysts}) and fewer than {LATE} signals of Tier 3 on (now {view.fired[3]}).")
    need = " and ".join(f"{least} of Tier {tier} (now {view.fired[tier]})" for tier, least in RIPE.items())
    if not view.ripe:
        return (f"The cycle is not ripe. It is when so many signals are fully fired: {need}. Until then phase 5 only begins "
                f"with {LATE} signals of Tier 3 (now {view.fired[3]}) and a price {FALL}% below its high of 90 days (now "
                f"{signed(-view.fall)}).")
    return (f"The cycle is ripe. Phase 5 begins when one of these holds on two trading days: the tape alarm at SELL (now "
            f"{alarm}); {SENTIMENT} fully fired (now: {view.analysts}); or SK Hynix {FALL}% below its high of 90 days (now "
            f"{signed(-view.fall)}) while that signal has at least begun to fire.")


def called(state: dict, closes: pd.Series) -> str:
    """When the warning and the call came in this decline, and how far the price had fallen by then."""
    if state.get("current_phase") != 5 or not state.get("phase_5_detected_date_iso"):
        return ""

    def below(iso: str) -> str:
        past = up_to(closes, date.fromisoformat(iso)).dropna()
        return f"{day_text(date.fromisoformat(iso), weekday=False)} ({number((1 - past.iloc[-1] / past.max()) * 100)}% below it)"
    call = f"the call to get out on {below(state['phase_5_detected_date_iso'])}"
    return f"The warning came on {below(state['warned_iso'])}, {call}." if state.get("warned_iso") else (
        f"{call[0].upper()}{call[1:]}.".replace("get out on", "get out came on"))
