"""Analyst points, status changes and the figure printed beside each computed signal."""
from datetime import date

import pytest

from src.weekly import analysts, readings
from src.weekly.catalog import CUTS_EARLY, CUTS_ON, ONE_CUT
from src.weekly.changes import Step, moves
from src.weekly.collect import Beat, Sale
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Contract, Dram
from weekly_world import D, action

DAY = D("2027-01-08")


# ------------------------------------------------------------------- analysts

@pytest.mark.parametrize("raw, name", [
    ("미래에셋", "Mirae Asset"), ("미래에셋증권", "Mirae Asset"), ("Mirae Asset Securities", "Mirae Asset"),
    ("한국투자", "Korea Investment"), ("NH투자증권", "NH Investment"), ("신한투자", "Shinhan"),
    ("삼성", "Samsung Securities"), ("KB증권", "KB Securities"), ("DB", "DB Securities"), ("UBS", "UBS")])
def test_every_broker_has_one_name(raw, name):
    assert analysts.broker_name(action("2027-01-05", -5.0, -1.0, broker=raw)) == name


def test_a_cut_from_two_sources_counts_once_and_the_richer_entry_stays():
    table = action("2027-01-04", -8.0, -4.0, broker="미래에셋", new=1_840_000)
    note = action("2027-01-06", -8.0, -6.0, broker="Mirae Asset Securities", source="Mirae PDF", new=1_840_000)
    assert analysts.each_once([note, table]) == [note]
    assert analysts.balance([table, note], DAY)["SK Hynix"] == (-6.0, 0.0)
    second = action("2027-01-07", -10.0, -5.0, broker="미래에셋", new=1_656_000)        # a further cut
    assert analysts.balance([table, note, second], DAY)["SK Hynix"] == (-11.0, 0.0)


@pytest.mark.parametrize("raw, tier, grade, points", [
    ("미래에셋", "C", "A", -6.0), ("삼성", "C", "B", -4.0), ("한국투자", "C", "B", -4.0), ("NH투자", "C", "B", -4.0),
    ("키움", "C", "C", -2.0), ("unknown", "C", "C", -2.0),
    ("미래에셋증권", "A", "A", -2.0), ("Mirae Asset Securities", "A", "A", -2.0)])
def test_a_shortened_korean_name_has_the_weight_of_its_broker(raw, tier, grade, points):
    """The daily report knows the weights by the full names only. What it has weighed is not weighed again."""
    got = analysts.weighed(action("2027-01-05", -8.0, -2.0, broker=raw, tier=tier))
    assert (got.tier, got.score) == (grade, points)


def test_the_consensus_of_the_month_has_no_broker_to_weigh():
    reading = action("2027-01-02", None, -1.0, source="Finnhub", ticker="MU", broker="Consensus", new=None, tier="C")
    assert analysts.weighed(reading) == reading


def test_the_same_target_after_a_month_is_a_new_statement():
    twice = [action("2026-11-20", -8.0, -4.0), action("2027-01-05", -8.0, -4.0)]
    assert len(analysts.each_once(twice)) == 2


def test_the_monthly_consensus_counts_once_per_month_and_direction():
    daily = [action(f"2027-01-{d:02d}", None, -3.0, source="Finnhub", ticker="MU", broker="Consensus", new=None)
             for d in range(2, 9)]
    december = action("2026-12-30", None, -3.0, source="Finnhub", ticker="MU", broker="Consensus", new=None)
    assert analysts.balance(daily, DAY)["Micron"] == (-3.0, 0.0)
    assert analysts.balance([december, *daily], DAY)["Micron"] == (-6.0, 0.0)
    assert analysts.in_period(daily, D("2027-01-01"), DAY) == []            # no broker behind it


def test_raises_never_hide_cuts():
    notes = [action("2027-01-04", -8.0, -16.0), action("2027-01-05", 20.0, 40.0, broker="UBS")]
    assert analysts.judge(notes, DAY).status == FIRED


def test_the_three_ways_to_a_status():
    assert analysts.judge([], DAY).status == NOT_FIRED
    week = [action("2027-01-04", -6.0, -5.5), action("2027-01-06", -6.0, -5.5, broker="UBS")]
    assert analysts.judge(week, DAY).reason == "SK Hynix got 11.0 points of analyst cuts within 7 days"
    assert analysts.judge(week, D("2027-01-14")).status == NOT_FIRED        # no longer within a week
    one = [action("2026-12-20", -12.0, -6.0)]
    assert analysts.judge(one, DAY).reason == "Mirae Asset cut its SK Hynix target by 12% on 20 Dec"
    assert analysts.judge(one, D("2027-01-20")).status == NOT_FIRED         # older than 30 days
    assert analysts.judge([action("2027-01-05", -10.0, -4.0)], DAY).status == NOT_FIRED


def test_each_stock_has_the_status_of_the_same_rule():
    """The table of section 5b and the signal once disagreed: every stock "Not fired", the signal "Partially fired"."""
    notes = [action("2026-12-20", -12.0, -6.0), action("2027-01-04", -8.0, -16.0, ticker="MU", new=300)]
    assert analysts.by_stock(notes, DAY) == {"SK Hynix": PARTIAL, "Micron": FIRED, "Samsung": NOT_FIRED}
    assert analysts.judge(notes, DAY).status == FIRED
    week = [action("2027-01-04", -6.0, -5.5), action("2027-01-06", -6.0, -5.5, broker="UBS")]
    assert analysts.by_stock(week, DAY)["SK Hynix"] == PARTIAL and (CUTS_ON, CUTS_EARLY, ONE_CUT) == (15, 10, 10)


def test_an_old_cut_drops_out_on_its_own_day():
    steps = analysts.steps([action("2026-12-05", -12.0, -6.0)], D("2027-01-01"), DAY)
    assert [s.day.day for s in steps if s.status == PARTIAL] == [2, 3, 4]
    move, = moves("t2_eps_revisions", PARTIAL, steps)
    assert (move.day, move.after) == (D("2027-01-05"), NOT_FIRED)


def test_only_memory_makers_are_listed_by_day_and_weight():
    notes = [action("2027-01-06", -5.0, -2.0), action("2027-01-06", -20.0, -9.0, broker="UBS"),
             action("2027-01-04", 5.0, 2.0, ticker="MU", broker="Citi", new=900), action("2027-01-01", -5.0, -2.0, broker="KB"),
             action("2027-01-05", -5.0, -2.0, ticker="ASML")]
    found = analysts.in_period(notes, D("2027-01-01"), DAY)
    assert [(a.day.day, a.broker, a.stock, a.currency) for a in found] == [
        (4, "Citi", "Micron", "$"), (6, "UBS", "SK Hynix", "₩"), (6, "Mirae Asset", "SK Hynix", "₩")]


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
    scores = {"SK Hynix": (-13.0, 8.0), "Micron": (0.0, 20.0)}
    points = "Analyst cuts in 30 days: SK Hynix 13.0, Micron 0.0 points"
    assert readings.estimates(scores, Step(DAY, NOT_FIRED, "Nothing")) == points
    half_way = Step(DAY, PARTIAL, "Mirae Asset cut its SK Hynix target by 12% on 20 Dec")
    assert readings.estimates(scores, half_way) == f"{half_way.reason}. {points}"      # what decides comes first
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


def test_reasons_for_alarm_and_phase():
    parts = {"drawdown": {"fired": True, "drawdown_pct": -41.1, "peak_date": "2026-06-22"},
             "trend_break": {"fired": True, "ma50": 2_100_400.0},
             "shock": {"fired": True, "worst_day": "2026-07-27", "worst_ret_pct": -14.0}}
    assert readings.alarm_reason(parts) == (
        "SK Hynix is 41.1% below its high of 22 Jun, it closed under a falling 50-day average, "
        "and it lost 14.0% on 27 Jul alone.")
    assert readings.alarm_reason({}) == ""
    for way, words in (("A", "both for 5 days or more"), ("B", "A Tier 4 signal and at least 3 Tier 2"), ("C", "45 days old")):
        assert words in readings.phase_reason({"phase": 5, "met": [way]})
    assert "new 90-day high" in readings.phase_reason({"phase": 4, "met": []})


def test_the_way_into_and_out_of_phase_5():
    assert readings.phase_step(5, 1, 1_178_000, 1_486_000) == (
        "Phase 5 ends when SK Hynix closes at a new 90-day high (above ₩1,486,000) on two days while fewer than "
        "2 Tier 3 signals are fully fired (now 1).")
    before = readings.phase_step(4, 2, 1_718_000, 2_919_000, 38, True)
    assert before.startswith("Phase 5 begins when 2 Tier 3 signals are fully fired (now 2) and SK Hynix is ")
    for part in ("below its 90-day high (now −41.1%), both for", "is fully fired (now yes)", "days old (now 38)."):
        assert part in before
