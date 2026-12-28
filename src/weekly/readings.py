"""Where a signal stands, in one line, if a figure says it. The limit stands beside it on the page (catalog.py).

What is said here about the tape alarm and the phase comes from the rule modules, so a changed rule changes the text.
"""
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Optional

from src.analysis.capex_ledger import company_stance
from src.analysis.tape_circuit_breaker import DEESC_DD_RECOVERY, DEESC_SESSIONS_ABOVE_MA50
from src.config import PHASE_5_DETECTION
from src.data.cycle_matrix import MATRIX
from src.weekly.catalog import ESTIMATES, LABEL
from src.weekly.changes import Step
from src.weekly.layout import day_text, money, number, signed
from src.weekly.model import FIRED, PARTIAL, RANK, Contract, Dram

if TYPE_CHECKING:
    from src.weekly.collect import Beat, Sale

SPOT_STEPS = {2: 0.0, 3: -5.0, 4: -10.0, 5: -20.0}      # percent below the high where a column of the matrix begins
NEXT = {FIRED: "Fires fully", PARTIAL: "Fires partly"}
CUTS = f"“{LABEL[ESTIMATES]}”"


def last_time(now: str, before: str = "") -> str:
    """What the same figures were in the last report, if they were others."""
    return f"Last report: {before}" if before and before != now else ""


def each(values: dict[str, float]) -> str:
    return ", ".join(f"{name} {number(value, 1)}" for name, value in values.items())


def dram_price(dram: Dram) -> str:
    """Both sides of the matrix, and the spot price at which its field brings the next status."""
    row, col = dram.cell
    text = f"Weekly spot average {signed(dram.fall)} from its 12-week high, contract price {growth(dram.contract)}"
    for step in range(col + 1, 6):
        status = MATRIX[(row, step)].value
        if RANK[status] > RANK[MATRIX[(row, col)].value]:
            level = dram.high * (1 + SPOT_STEPS[step] / 100)
            return f"{text}. {NEXT[status]} when the average falls below {money(level, '$')}, now {money(dram.average, '$')}"
    return text


def growth(price: Contract) -> str:
    return f"{signed(price.growth)} in three months ({price.month:%B})"


def dram_change(dram: Dram) -> str:
    spot, before = money(dram.spot, "$"), f"Last report: {signed(dram.fall_before)} from the high"
    text = (f"Spot {signed((dram.spot / dram.spot_before - 1) * 100)} to {spot}" if dram.spot != dram.spot_before
            else f"Spot unchanged at {spot}")
    if dram.contract.month != dram.contract_before.month:
        before += f", contract price {growth(dram.contract_before)}"
    return f"{text}. {before}"


def contract_price(price: Contract) -> str:
    return (f"DDR5 contract price of {price.month:%B}: {money(price.usd, '$')}, {signed(price.in_a_month)} in a month, "
            f"{signed(price.growth)} in three")


def contract_change(now: Contract, before: Contract) -> str:
    """Only in the week in which a new price came out."""
    return "" if now.month == before.month else (
        f"The price of {now.month:%B} is new. Last report: {money(before.usd, '$')} in {before.month:%B}")


def against_last_year(price: Contract) -> str:
    return "" if price.in_a_year is None else (
        f"DDR5 contract price of {price.month:%B}: {signed(price.in_a_year, 0)} against a year ago")


def spread_reason(status: str, spot: float, price: Contract, fall: float) -> str:
    """One day of “Spot/contract inverted”. `fall`: percent the spot price has lost in four weeks."""
    contract = f"{money(price.usd, '$')}, the contract price of {price.month:%B}"
    if status == FIRED:
        return f"DDR5 16Gb costs {money(spot, '$')} on the spot market, less than {contract}"
    if status == PARTIAL:
        return f"DDR5 spot lost {number(abs(fall), 1)}% in four weeks, while contract prices still rose"
    return f"DDR5 16Gb costs {money(spot, '$')} on the spot market, more than {contract}"


def spread(dram: Dram) -> str:
    price = dram.contract
    since = f", since {day_text(price.above_spot_since, weekday=False)}" if price.above_spot_since else ""
    return (f"DDR5 spot price {money(dram.spot, '$')}, contract price {money(price.usd, '$')} ({price.month:%B}): spot is "
            f"{_apart(dram.spot, price)}{since}")


def spread_change(dram: Dram) -> str:
    return last_time(_apart(dram.spot, dram.contract), _apart(dram.spot_before, dram.contract_before))


def _apart(spot: float, price: Contract) -> str:
    gap = (spot / price.usd - 1) * 100
    return f"{number(abs(gap), 1)}% {'lower' if gap < 0 else 'higher'}"


def estimates(scores: dict[str, tuple[float, float]], last: Step) -> str:
    """Points of analyst cuts in 30 days. Raises never hide a cut. Half way to Fired, the reason comes first."""
    reason = f"{last.reason}. " if last.status == PARTIAL else ""
    return f"{reason}Analyst cuts in 30 days: {each({stock: abs(cut) for stock, (cut, _) in scores.items()})} points"


def price_earnings(values: dict[str, float], as_of: Optional[date]) -> str:
    old = f" (figures of {day_text(as_of, weekday=False)})" if as_of else ""
    return f"P/E on next year's profit: {each(values)}{old}"


def cash_flow(mean: float) -> str:
    """Mean of the four large cloud companies over two quarters."""
    return f"The four spend {number(mean)}% of their operating cash flow, average of the last two quarters"


def gaps(points: dict[str, tuple[float, float]]) -> str:
    return ", ".join(f"{stock} {signed(five, 1, '')} and {signed(twenty, 1, '')}" for stock, (five, twenty) in points.items())


def strength(points: dict[str, tuple[float, float]], status: str, calm_days: int = 0) -> str:
    """Points against the S&P 500 over 5 and 20 days."""
    ends = f"; ends after 5 calm sessions in a row, now {calm_days}" if status == FIRED else ""
    return f"Against the S&P 500 over 5 and 20 days: {gaps(points)} points{ends}"


def levelling_off(holding: list[str]) -> str:
    """How many of the four large cloud companies hold or cut their guidance."""
    names = f": {' and '.join(holding) if len(holding) < 3 else ', '.join(holding)}" if holding else ""
    return f"{len(holding) or 'None'} of 4 cloud companies hold or cut their spending plans{names}"


def beats(last: list[Beat]) -> str:
    """The last results of the memory makers."""
    return "Profit per share against estimates: " + ", ".join(
        f"{b.company} {signed(b.percent)} ({day_text(b.day, weekday=False)})" for b in last)


def results(last: list[Beat]) -> list[str]:
    """The same results in full, for the writer and the second reader."""
    def amount(value: float) -> str:
        return f"{value / 1e12:,.1f} trillion" if value >= 1e12 else f"{value / 1e9:,.1f} billion"

    return [f"{b.company}, {day_text(b.day, year=True)}: earned {b.earned:,.2f} per share, analysts had expected "
            f"{b.expected:,.2f}."
            + (f" Revenue {amount(b.revenue)}" + (f", expected {amount(b.awaited)}" if b.awaited else "") + "."
               if b.revenue else "")
            + (f" For the quarter that is running analysts expect revenue of {amount(b.ahead)}." if b.ahead else "")
            for b in last]


def share_sale(sale: Sale) -> str:
    """`sale`: the newest large one at Micron."""
    return f"Last sale above $1M at Micron: {sale.name}, {sale.price} on {day_text(sale.day, weekday=False)}"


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


def competitors(parts: dict[str, float]) -> str:
    """Share of SK Hynix's profit that the rivals would cost, in percent."""
    shares = each({name: share for name, share in parts.items() if share})
    return f"Rivals would cost SK Hynix about {number(sum(parts.values()), 1)}% of its profit{f' ({shares})' if shares else ''}"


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
              f"fired, {CUTS} among them, and {below.format(number(rule['drawdown_threshold_b_pct']))}."),
        "C": (f"{CUTS} is fully fired and {below.format(number(rule['drawdown_threshold_c_pct']))}, "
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
            f"{rule['anti_whipsaw_days_a']} days. Or when {CUTS} is fully fired (now {'yes' if estimates_on else 'no'}), "
            f"with the price {number(rule['drawdown_threshold_c_pct'])}% below that high and the high "
            f"{rule['stale_high_min_days_c']} days old{age}.")
