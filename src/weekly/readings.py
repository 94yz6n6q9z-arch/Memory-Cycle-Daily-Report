"""One line per computed signal: the figure behind it and what is still missing.

`near` stays empty unless little is missing to the next status. The thresholds
come from the rule modules, so a changed rule changes the line as well.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from src.analysis.capex_ledger import company_stance
from src.analysis.tape_circuit_breaker import DEESC_DD_RECOVERY, DEESC_SESSIONS_ABOVE_MA50
from src.config import EPS_SCORING_THRESHOLDS, PHASE_5_DETECTION
from src.data.cycle_matrix import MATRIX
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import FIRED, PARTIAL, RANK, Dram

EPS_LIMIT = abs(EPS_SCORING_THRESHOLDS["rolling_30d_fire_threshold"])
PE_LIMIT = {"SK Hynix": 5.0, "Samsung": 6.0, "Micron": 8.0}
CASH_ON, CASH_OFF = 50.0, 40.0
BEHIND, SPOT_STEPS = -10.0, {2: 0.0, 3: -5.0, 4: -10.0, 5: -20.0}
RIVALS_PARTLY, RIVALS_ON = 10.0, 20.0

Line = tuple[str, str]          # reading, near


def dram_price(dram: Dram) -> Line:
    reading = (f"Weekly average {signed(dram.fall)} from its 12-week high, "
               f"contract growth about {signed(dram.growth, 0)} per quarter")
    row, col = dram.cell
    now = RANK[MATRIX[(row, col)].value]
    for step in range(col + 1, 6):
        status = MATRIX[(row, step)].value
        if RANK[status] > now:
            missing = dram.fall - SPOT_STEPS[step]
            if missing <= 5:
                level = dram.high * (1 + SPOT_STEPS[step] / 100)
                return reading, (f"“{status}” at a weekly average of {money(level, '$')}, "
                                 f"now {money(dram.average, '$')}")
            break
    return reading, ""


def estimates(scores: dict[str, tuple[float, float]], status: str) -> Line:
    """Points of analyst cuts in 30 days. Raises never hide a cut."""
    cuts = {stock: abs(cut) for stock, (cut, _) in scores.items()}
    reading = "Points of analyst cuts in 30 days: " + ", ".join(
        f"{stock} {number(value, 1)}" for stock, value in cuts.items())
    stock = max(cuts, key=cuts.get)
    if status != FIRED and EPS_LIMIT - 5 <= cuts[stock] <= EPS_LIMIT:
        return reading, f"{stock} at {number(cuts[stock], 1)} points of cuts, on above {number(EPS_LIMIT)}"
    return reading, ""


def price_earnings(values: dict[str, float], as_of: Optional[date], status: str) -> Line:
    reading = "P/E on next year's profit: " + ", ".join(
        f"{stock} {number(value, 1)}" for stock, value in values.items())
    if as_of:
        reading += f" (figures of {day_text(as_of, weekday=False)})"
    close = [f"{s} at {number(v, 1)}, on under {number(PE_LIMIT[s])}"
             for s, v in values.items() if PE_LIMIT[s] <= v <= PE_LIMIT[s] * 1.1]
    return reading, "; ".join(close) if status != FIRED else ""


def cash_flow(mean: float, companies: dict[str, float], status: str) -> Line:
    reading = (f"{number(mean)}% of operating cash flow over two quarters ("
               + ", ".join(f"{c} {number(v)}%" for c, v in companies.items()) + ")")
    if abs(mean - CASH_ON) <= 3:
        return reading, f"{'only partly on under' if status == FIRED else 'on above'} {number(CASH_ON)}%"
    if abs(mean - CASH_OFF) <= 3:
        return reading, f"{'off under' if status == PARTIAL else 'partly on above'} {number(CASH_OFF)}%"
    return reading, ""


def strength(gaps: dict[str, tuple[float, float]], status: str, calm_days: int = 0) -> Line:
    """Points against the S&P 500 over 5 and 20 days."""
    reading = "Against the S&P 500 over 5 and 20 days: " + ", ".join(
        f"{stock} {signed(five, 1, '')} and {signed(twenty, 1, '')} points"
        for stock, (five, twenty) in gaps.items())
    if status == FIRED:
        return reading, (f"{calm_days} of 5 calm sessions, then it switches off"
                         if calm_days >= 3 else "")
    for stock, (five, twenty) in gaps.items():
        if max(five, twenty) <= BEHIND + 3:
            return reading, f"{stock}: on at 10 points behind over both 5 and 20 days"
    return reading, ""


def levelling_off(holding: list[str], status: str) -> Line:
    """How many of the four large cloud companies hold or cut their guidance."""
    if not holding:
        return "None of the four holds or cuts its guidance", ""
    reading = f"{len(holding)} of 4 hold or cut their guidance: {', '.join(holding)}"
    return reading, "one more of the four turns it on" if len(holding) == 2 else ""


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


def captive_ratio(score: int, before: Optional[int]) -> Line:
    text = f"{score} of 100, where 100 means that AI needs ever more HBM"
    if before is not None:
        text += ", unchanged" if score == before else f", last report {before}"
    return text, ""


def listing(stage: str, at_peak: bool) -> Line:
    text = {"pre_event": "Not filed yet", "f1_filed": "Filed", "roadshow": "On offer to investors",
            "pricing": "Priced", "trading": "Done, the shares trade", "completed": "Done, the shares trade",
            "canceled": "Called off"}[stage]
    return text + (". It landed at the peak of the cycle" if at_peak else ""), ""


def competitors(parts: dict[str, float], status: str) -> Line:
    """Share of SK Hynix's profit that each rival would cost, in percent."""
    share = sum(parts.values())
    largest = ", ".join(f"{name} {number(value, 1)}" for name, value in
                        sorted(parts.items(), key=lambda p: -p[1]) if value >= 1)
    reading = (f"Rivals would cost SK Hynix about {number(share, 1)}% of its profit"
               + (f" ({largest})" if largest else ""))
    limit = RIVALS_ON if share >= RIVALS_PARTLY else RIVALS_PARTLY
    word = "on" if limit == RIVALS_ON else "partly on"
    return reading, f"{word} at {number(limit)}%" if limit - share <= 3 and status != FIRED else ""


# ------------------------------------------------------------ phase and alarm

def alarm_release(level: int, close: float, average: Optional[float], high: float) -> str:
    """When the tape alarm steps down."""
    if not level:
        return ""
    back = high * (1 + DEESC_DD_RECOVERY)
    now = f" ({money(round(average, -3))}, {_from_close(average, close)})" if average else ""
    return (f"The tape alarm steps down when SK Hynix closes {DEESC_SESSIONS_ABOVE_MA50} sessions in "
            f"a row above its 50-day average{now} and is back above {money(round(back, -3))}, "
            f"{number(-DEESC_DD_RECOVERY * 100)}% below its high.")


def _from_close(level: float, close: float) -> str:
    far = (level / close - 1) * 100
    return f"{number(abs(far), 1)}% {'above' if far > 0 else 'below'} the last close"


def alarm_reason(parts: dict) -> str:
    """The figures behind the tape alarm, from its own components."""
    fall, shock, average = (parts.get(k) or {} for k in ("drawdown", "shock", "trend_break"))
    said = []
    if fall.get("fired"):
        said.append(f"SK Hynix is {number(abs(fall['drawdown_pct']), 1)}% below its high of "
                    f"{day_text(date.fromisoformat(fall['peak_date']), weekday=False)}")
    if average.get("fired"):
        said.append(f"it closed under a falling 50-day average ({money(round(average['ma50'], -3))})")
    if shock.get("fired") and shock.get("worst_day"):
        said.append(f"it lost {number(abs(shock['worst_ret_pct']), 1)}% on "
                    f"{day_text(date.fromisoformat(shock['worst_day']), weekday=False)} alone")
    if (parts.get("distribution") or {}).get("fired"):
        said.append("it fell on several days of heavy trading")
    if not said:
        return ""
    text = said[0] if len(said) == 1 else f"{', '.join(said[:-1])}, and {said[-1]}"
    return f"{text[0].upper()}{text[1:]}."


def alarm_parts(parts: dict) -> str:
    """The same components as a list, for the banner on top of the page."""
    shock, fall, selling, average = (parts.get(k) or {} for k in ("shock", "drawdown", "distribution", "trend_break"))
    said = []
    if shock.get("fired") and shock.get("worst_day"):
        said.append(f"shock day {signed(shock['worst_ret_pct'])} on "
                    f"{day_text(date.fromisoformat(shock['worst_day']), weekday=False)}")
    if fall.get("fired"):
        said.append(f"drawdown {signed(fall['drawdown_pct'])} from the peak")
    if selling.get("fired"):
        said.append(f"distribution: {selling['days']} heavy-volume down days in 20 sessions")
    if average.get("fired"):
        said.append(f"trend break: close below a falling 50-day average of {money(round(average['ma50'], -3))}")
    return "; ".join(said)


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
              f"fired, “Profit estimates cut” among them, and {below.format(number(rule['drawdown_threshold_b_pct']))}."),
        "C": (f"“Profit estimates cut” is fully fired and {below.format(number(rule['drawdown_threshold_c_pct']))}, "
              f"a high that is {rule['stale_high_min_days_c']} days old or more."),
    }[day["met"][0]]


def phase_step(phase: int, tier3_on: int, close: float, high_90: Optional[float] = None,
               high_age: Optional[int] = None, estimates_on: bool = False,
               true_since: Optional[date] = None) -> list[str]:
    """What ends phase 5 or, in phase 4, what starts it. Same rules as phase_detector.

    `true_since` is the first day on which the first way was met.
    """
    rule = PHASE_5_DETECTION
    if phase == 5:
        far = f" ({money(round(high_90, -3))}, {_from_close(high_90, close)})" if high_90 else ""
        return [f"Phase 5 ends when SK Hynix makes a new 90-day high{far} on two trading days while "
                f"fewer than {rule['t3_fire_count_threshold']} Tier 3 signals are fully fired "
                f"(now {tier3_on})."]
    fall = f", now {signed((close / high_90 - 1) * 100)}" if high_90 else ""
    age = f", now {high_age}" if high_age is not None else ""
    met = f" Both are true since {day_text(true_since, weekday=False)}." if true_since else ""
    return [
        f"Phase 5, the decline, begins when {rule['t3_fire_count_threshold']} Tier 3 signals are "
        f"fully fired (now {tier3_on}) and SK Hynix is {number(rule['drawdown_threshold_a_pct'])}% "
        f"below its 90-day high{fall}. Both must hold for {rule['anti_whipsaw_days_a']} days.{met}",
        f"It also begins when “Profit estimates cut” is fully fired (now {'yes' if estimates_on else 'no'}), "
        f"the price is {number(rule['drawdown_threshold_c_pct'])}% below that high and the high is "
        f"{rule['stale_high_min_days_c']} days old{age}."]
