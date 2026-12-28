"""One line per computed signal: the figure behind it and the limit it is judged by.

The limits come from the rule modules, so a changed rule changes the line as well.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from src.analysis.capex_ledger import company_stance
from src.analysis.tape_circuit_breaker import DEESC_DD_RECOVERY, DEESC_SESSIONS_ABOVE_MA50
from src.config import PHASE_5_DETECTION
from src.data.cycle_matrix import MATRIX
from src.weekly.catalog import CUTS_ON, LABEL
from src.weekly.changes import Step
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import FIRED, PARTIAL, RANK, Dram

PE_LIMIT = {"SK Hynix": 5.0, "Samsung": 6.0, "Micron": 8.0}
CASH_ON, CASH_OFF = 50.0, 40.0
BEHIND, SPOT_STEPS = -10.0, {2: 0.0, 3: -5.0, 4: -10.0, 5: -20.0}
HOLDING_ON = 3          # of the four large cloud companies
RIVALS_PARTLY, RIVALS_ON = 10.0, 20.0
NEXT = {FIRED: "Fires fully", PARTIAL: "Fires partly"}
ESTIMATES = f"“{LABEL['t2_eps_revisions']}”"


def dram_price(dram: Dram) -> str:
    """The weekly average, and the price at which the field of the matrix brings the next status."""
    fall = f"{signed(dram.fall)} from its 12-week high"
    row, col = dram.cell
    for step in range(col + 1, 6):
        status = MATRIX[(row, step)].value
        if RANK[status] > RANK[MATRIX[(row, col)].value]:
            level = dram.high * (1 + SPOT_STEPS[step] / 100)
            return (f"{NEXT[status]} when the weekly spot average falls below {money(level, '$')}, "
                    f"now {money(dram.average, '$')} ({fall})")
    return f"Weekly spot average {fall}, contracts about {signed(dram.growth, 0)} a quarter"


def estimates(scores: dict[str, tuple[float, float]], last: Step) -> str:
    """Points of analyst cuts in 30 days. Raises never hide a cut. Half way to Fired, the reason comes first."""
    reason = f"{last.reason}. " if last.status == PARTIAL else ""
    points = ", ".join(f"{stock} {number(abs(cut), 1)}" for stock, (cut, _) in scores.items())
    return f"{reason}Analyst cuts in 30 days: {points} points; fires above {number(CUTS_ON)}"


def price_earnings(values: dict[str, float], as_of: Optional[date]) -> str:
    old = f" (figures of {day_text(as_of, weekday=False)})" if as_of else ""
    return ("P/E on next year's profit: " + ", ".join(
        f"{stock} {number(value, 1)} (fires below {number(PE_LIMIT[stock])})" for stock, value in values.items()) + old)


def cash_flow(mean: float) -> str:
    """Mean of the four large cloud companies over two quarters."""
    return (f"The four large cloud companies spend {number(mean)}% of their operating cash flow; "
            f"fires above {number(CASH_ON)}%")


def strength(gaps: dict[str, tuple[float, float]], status: str, calm_days: int = 0) -> str:
    """Points against the S&P 500 over 5 and 20 days."""
    text = "Against the S&P 500 over 5 and 20 days: " + ", ".join(
        f"{stock} {signed(five, 1, '')} and {signed(twenty, 1, '')}" for stock, (five, twenty) in gaps.items())
    if status == FIRED:
        return f"{text} points; ends after 5 calm sessions in a row, now {calm_days}"
    return f"{text} points; fires below {signed(BEHIND, 0, '')} in both"


def levelling_off(holding: list[str]) -> str:
    """How many of the four large cloud companies hold or cut their guidance."""
    names = f": {' and '.join(holding) if len(holding) < 3 else ', '.join(holding)}" if holding else ""
    return f"{len(holding) or 'None'} of 4 cloud companies hold or cut their spending plans{names}; fires at {HOLDING_ON}"


def spending_plans(ledger: dict[str, dict]) -> dict[str, str]:
    """One sentence per cloud company about its own newest plan."""
    said = {"accelerating": "raised its plan", "stable": "held its plan", "cutting": "cut its plan",
            "awaiting print": "gave no figure"}
    out = {}
    for company, plan in ledger.items():
        text = f"{company} {said[company_stance(plan)[0]]}"
        if plan.get("mid"):
            low, high = plan["low"], plan["high"]
            text += f": ${low:g}{f'–{high:g}' if high != low else ''}B for {plan['period']}"
            if plan.get("prior_mid"):
                text += f" after ${plan['prior_mid']:g}B"
        if plan.get("event_date"):
            text += f" (call of {day_text(date.fromisoformat(plan['event_date']), weekday=False)})"
        out[company] = text + "."
    return out


def captive_ratio(score: int, before: Optional[int]) -> str:
    return f"{score} of 100" + ("" if before is None else ", unchanged" if score == before else f", last report {before}")


def competitors(parts: dict[str, float]) -> str:
    """Share of SK Hynix's profit that the rivals would cost, in percent."""
    shares = ", ".join(f"{name} {number(share, 1)}" for name, share in parts.items() if share)
    return (f"Rivals would cost SK Hynix about {number(sum(parts.values()), 1)}% of its profit"
            f"{f' ({shares})' if shares else ''}; fires above {number(RIVALS_ON)}%")


# ------------------------------------------------------------ phase and alarm

def alarm_release(level: int, average: Optional[float], high: float) -> str:
    """When the tape alarm steps down."""
    if not level:
        return ""
    line = f" ({money(round(average, -3))})" if average else ""
    return (f"Steps down after {DEESC_SESSIONS_ABOVE_MA50} closes in a row above the 50-day average{line} "
            f"and a price above {money(round(high * (1 + DEESC_DD_RECOVERY), -3))}.")


def alarm_reason(parts: dict) -> str:
    """The figures behind the tape alarm, from its own components."""
    fall, shock, average = (parts.get(k) or {} for k in ("drawdown", "shock", "trend_break"))
    said = []
    if fall.get("fired"):
        said.append(f"SK Hynix is {number(abs(fall['drawdown_pct']), 1)}% below its high of "
                    f"{day_text(date.fromisoformat(fall['peak_date']), weekday=False)}")
    if average.get("fired"):
        said.append("it closed under a falling 50-day average")
    if shock.get("fired") and shock.get("worst_day"):
        said.append(f"it lost {number(abs(shock['worst_ret_pct']), 1)}% on "
                    f"{day_text(date.fromisoformat(shock['worst_day']), weekday=False)} alone")
    if (parts.get("distribution") or {}).get("fired"):
        said.append("it fell on several days of heavy trading")
    if not said:
        return ""
    text = said[0] if len(said) == 1 else f"{', '.join(said[:-1])}, and {said[-1]}"
    return f"{text[0].upper()}{text[1:]}."


def phase_reason(day: dict) -> str:
    """Why the phase changed. `day` is the session of the change, from replay.phase."""
    rule = PHASE_5_DETECTION
    if day["phase"] != 5:
        return ("On two trading days SK Hynix closed at a new 90-day high while fewer than "
                f"{rule['t3_fire_count_threshold']} Tier 3 signals were fully fired.")
    below = "SK Hynix is at least {}% below its 90-day high"
    return {
        "A": (f"At least {rule['t3_fire_count_threshold']} Tier 3 signals are fully fired and "
              f"{below.format(number(rule['drawdown_threshold_a_pct']))}, both for "
              f"{rule['anti_whipsaw_days_a']} days or more."),
        "B": (f"A Tier 4 signal and at least {rule['t2_total_fire_count_threshold']} Tier 2 signals are fully "
              f"fired, {ESTIMATES} among them, and {below.format(number(rule['drawdown_threshold_b_pct']))}."),
        "C": (f"{ESTIMATES} is fully fired and {below.format(number(rule['drawdown_threshold_c_pct']))}, "
              f"a high that is {rule['stale_high_min_days_c']} days old or more."),
    }[day["met"][0]]


def phase_step(phase: int, tier3_on: int, close: float, high_90: Optional[float] = None,
               high_age: Optional[int] = None, estimates_on: bool = False) -> str:
    """What ends phase 5 or, in phase 4, what starts it. Same rules as phase_detector."""
    rule = PHASE_5_DETECTION
    if phase == 5:
        far = f" (above {money(round(high_90, -3))})" if high_90 else ""
        return (f"Phase 5 ends when SK Hynix closes at a new 90-day high{far} on two days while fewer than "
                f"{rule['t3_fire_count_threshold']} Tier 3 signals are fully fired (now {tier3_on}).")
    fall = f" (now {signed((close / high_90 - 1) * 100)})" if high_90 else ""
    age = f" (now {high_age})" if high_age is not None else ""
    return (f"Phase 5 begins when {rule['t3_fire_count_threshold']} Tier 3 signals are fully fired (now {tier3_on}) "
            f"and SK Hynix is {number(rule['drawdown_threshold_a_pct'])}% below its 90-day high{fall}, both for "
            f"{rule['anti_whipsaw_days_a']} days. Or when {ESTIMATES} is fully fired (now {'yes' if estimates_on else 'no'}), "
            f"with the price {number(rule['drawdown_threshold_c_pct'])}% below that high and the high "
            f"{rule['stale_high_min_days_c']} days old{age}.")
