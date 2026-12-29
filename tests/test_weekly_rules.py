"""Status changes and the figure printed beside each computed signal."""
from datetime import date

import pytest

from src.weekly import readings
from src.weekly.changes import Step, moves
from src.weekly.collect import Beat, Sale
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Contract, Dram
from weekly_world import D

DAY = D("2027-01-08")


# -------------------------------------------------------------------- changes

def days(*statuses):
    return [Step(date(2027, 1, 4 + n), s, f"reason {n}") for n, s in enumerate(statuses)]


def test_several_steps_become_one_change():
    move, = moves("x", NOT_FIRED, days(NOT_FIRED, PARTIAL, FIRED, FIRED))
    assert (move.before, move.after, move.day.day, move.reason, move.undone) == (NOT_FIRED, FIRED, 6, "reason 2", False)


def test_a_change_that_was_undone_is_kept_and_marked():
    there, back = moves("x", PARTIAL, days(FIRED, FIRED, PARTIAL))
    assert there.undone and back.undone and (there.day.day, back.day.day) == (4, 6)


def test_nothing_changed():
    assert moves("x", FIRED, days(FIRED, FIRED)) == [] == moves("x", FIRED, [])


# ------------------------------------------------------------------- readings

def dram(**changes):
    return Dram(**{**dict(spot=49.17, spot_day=DAY, spot_before=51.33, average=49.5, high=60.0, high_week=DAY,
                          fall=-17.5, fall_before=-14.0, contract=NOVEMBER, contract_before=NOVEMBER, cell=(1, 4),
                          cell_before=(1, 4)), **changes})


NOVEMBER = Contract(51.0, D("2026-11-30"), D("2026-12-01"), growth=9.7, in_a_month=2.0, in_a_year=161.5)
DECEMBER = Contract(50.0, D("2026-12-31"), D("2027-01-01"), growth=4.2, in_a_month=-2.0, above_spot_since=D("2026-12-21"))


def test_dram_shows_both_sides_and_the_price_of_the_next_status():
    both = "Weekly spot average −17.5% from its 12-week high, contract price +9.7% in three months (November)"
    assert readings.dram_price(dram()) == f"{both}. Fires fully when the average falls below $48.00, now $49.50"
    assert ". Fires partly when the average falls below $54.00" in readings.dram_price(dram(cell=(1, 1)))
    assert readings.dram_price(dram(cell=(4, 4))) == both                   # already at the highest status


def test_what_the_week_changed_in_the_dram_price():
    assert readings.dram_change(dram()) == "Spot −4.2% to $49.17. Last report: −14.0% from the high"
    assert readings.dram_change(dram(spot_before=49.17)).startswith("Spot unchanged at $49.17. Last report:")
    assert readings.dram_change(dram(contract=DECEMBER)).endswith(
        "−14.0% from the high, contract price +9.7% in three months (November)")


def test_the_contract_price_always_comes_with_its_month():
    assert readings.contract_price(NOVEMBER) == (
        "DDR5 contract price of November: $51.00, +2.0% in a month, +9.7% in three")
    assert readings.contract_change(NOVEMBER, NOVEMBER) == ""
    assert readings.contract_change(DECEMBER, NOVEMBER) == "The price of December is new. Last report: $51.00 in November"
    assert readings.against_last_year(NOVEMBER) == "DDR5 contract price of November: +162% against a year ago"
    assert readings.against_last_year(DECEMBER) == ""                       # no price on file from a year before


def test_spot_against_contract_price():
    assert readings.spread(dram(contract=DECEMBER)) == (
        "DDR5 spot price $49.17, contract price $50.00 (December): spot is 1.7% lower, since 21 Dec")
    assert readings.spread(dram(spot=60.0)).endswith("spot is 17.6% higher")
    assert readings.spread_change(dram(contract=DECEMBER)) == "Last report: 0.6% higher"
    assert readings.spread_change(dram(spot_before=49.17)) == ""            # the same as in the last report


def test_each_computed_line_says_where_the_signal_stands():
    """The limit is not repeated: it stands beside the line, under “What we look for”."""
    assert readings.cash_flow(114.6) == (
        "The four spend 115% of their operating cash flow, average of the last two quarters")
    values = {"SK Hynix": 5.2, "Micron": 9.5}
    assert readings.price_earnings(values, None) == "P/E on next year's profit: SK Hynix 5.2, Micron 9.5"
    assert readings.price_earnings(values, D("2026-12-25")).endswith("(figures of 25 Dec)")


def test_the_figure_of_the_last_report_is_named_only_if_it_was_another():
    assert readings.last_time("115%", "102%") == "Last report: 102%"
    assert readings.last_time("115%", "115%") == "" == readings.last_time("115%")


def test_the_last_results_in_full():
    """They tell the writer which figures in the news are from an older quarter."""
    day = D("2026-12-17")
    full, short = Beat("Micron", day, 39.93, 38.5, 63.61e9, 62.3e9, 68.4e9), Beat("SK Hynix", day, 88_000, 81_000.5, 104.3e12)
    assert readings.results([full, short]) == [
        "Micron, Thu 17 Dec 2026: earned 39.93 per share, analysts had expected 38.50. Revenue 63.6 billion, expected "
        "62.3 billion. For the quarter that is running analysts expect revenue of 68.4 billion.",
        "SK Hynix, Thu 17 Dec 2026: earned 88,000.00 per share, analysts had expected 81,000.50. Revenue 104.3 trillion."]


def test_the_last_share_sale_says_who_how_much_and_when():
    sale = Sale("Scott Deboer", D("2026-10-16"), D("2026-10-20"), 28_545, 25_690_500.0)
    assert readings.share_sale(sale) == "Last sale above $1M at Micron: Scott Deboer, $25.7M on 16 Oct"


def test_strength_and_rivals():
    points = {"SK Hynix": (-8.0, -14.0), "Micron": (3.0, 1.0)}
    assert readings.gaps(points) == "SK Hynix −8.0 and −14.0, Micron +3.0 and +1.0"
    assert readings.strength(points, PARTIAL) == f"Against the S&P 500 over 5 and 20 days: {readings.gaps(points)} points"
    assert readings.strength(points, FIRED, 2).endswith("points; ends after 5 calm sessions in a row, now 2")
    assert readings.competitors({"CXMT": 8.0, "Samsung": 0.5, "Micron": 0.0}) == (
        "Rivals would cost SK Hynix about 8.5% of its profit (CXMT 8.0, Samsung 0.5)")
    assert readings.competitors({"CXMT": 0.0}) == "Rivals would cost SK Hynix about 0.0% of its profit"


def test_spending_plans_in_words():
    plan = dict(low=195, high=205, mid=200, prior_mid=180, period="CY2026", event_date="2026-10-28")
    said = readings.spending_plans({"Alphabet": plan, "Amazon": {**plan, "low": 220, "high": 220, "mid": 220, "prior_mid": 220},
                                    "Meta": {}})
    assert said["Alphabet"] == "Alphabet raised its plan: $195–205B for CY2026 after $180B (call of 28 Oct)."
    assert said["Amazon"].startswith("Amazon held its plan: $220B for CY2026")
    assert said["Meta"] == "Meta gave no figure."
    assert readings.levelling_off(["Amazon", "Meta"]) == (
        "2 of 4 cloud companies hold or cut their spending plans: Amazon and Meta")
    assert readings.levelling_off([]) == "None of 4 cloud companies hold or cut their spending plans"


def test_the_reason_for_an_alarm():
    parts = {"drawdown": {"fired": True, "drawdown_pct": -41.1, "peak_date": "2026-06-22"},
             "trend_break": {"fired": True, "ma50": 2_100_400.0},
             "shock": {"fired": True, "worst_day": "2026-07-27", "worst_ret_pct": -14.0}}
    assert readings.alarm_reason(parts) == (
        "SK Hynix is 41.1% below its high of 22 Jun, it closed under a falling 50-day average, "
        "and it lost 14.0% on 27 Jul alone.")
    assert readings.alarm_reason({}) == ""
