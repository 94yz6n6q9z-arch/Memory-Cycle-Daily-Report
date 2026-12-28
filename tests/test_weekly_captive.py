"""The HBM captive ratio: the shared rule, one repair of its sales figure, and the research behind it."""
import json
import re
from datetime import date

import pytest

import weekly_world as world
from src.analysis import dhcr
from src.weekly import captive
from src.weekly.model import Use
from weekly_world import D

HISTORY = {                             # one company without a newer figure, one that later gave only its growth
    "microsoft_azure_ai": [dict(quarter="2026-Q1", revenue_usd_b_annualized=30.0, yoy_growth_pct=100.0)],
    "google_cloud_ai": [dict(quarter="2025-Q4", revenue_usd_b_annualized=8.0, yoy_growth_pct=40.0),
                        dict(quarter="2026-Q1", revenue_usd_b_annualized=10.0, yoy_growth_pct=60.0),
                        dict(quarter="2026-Q2", yoy_growth_pct=63.0), dict(quarter="2026-Q4", revenue_usd_b_annualized=None)]}


def demand(day, repaired):
    """Yearly sales and growth, as the shared rule computes them on this day."""
    if not repaired:
        return dhcr.compute_enterprise_demand(dhcr.load_dhcr_data()["rev"], day)
    with captive._only_yearly_sales():
        return dhcr.compute_enterprise_demand(dhcr.load_dhcr_data()["rev"], day)


@pytest.fixture
def sales(monkeypatch):
    monkeypatch.setattr(dhcr, "load_dhcr_data", lambda **_: {"rev": json.loads(json.dumps(HISTORY))})


def test_a_quarter_without_a_yearly_figure_does_not_push_out_the_last_one(sales):
    """The daily report counts nothing for such a company, so its sum falls although no sales fell."""
    spring, summer = D("2026-06-10"), D("2026-07-01")
    both = {"aggregate_run_rate_usd_b": 40.0, "weighted_yoy_growth_pct": 90.0}
    assert demand(spring, False).items() >= both.items()
    assert demand(summer, False)["aggregate_run_rate_usd_b"] == 30.0        # as in the daily report
    for day in (spring, summer, D("2026-12-31"), D("2027-03-31")):
        assert demand(day, True).items() >= both.items(), day


def test_the_shared_rule_is_left_as_it_was(sales):
    load = dhcr.load_dhcr_data
    with captive._only_yearly_sales() as quarters:
        assert dhcr.load_dhcr_data is not load and quarters == []
        dhcr.load_dhcr_data()
        assert sorted(quarters) == ["2025-Q4", "2026-Q1", "2026-Q1"]
    assert dhcr.load_dhcr_data is load
    with pytest.raises(ZeroDivisionError), captive._only_yearly_sales():
        1 / 0
    assert dhcr.load_dhcr_data is load


def test_the_real_figures_do_not_shrink_when_a_quarter_ends():
    """The daily report shows $97B since 30 June 2026 and falls to $49B on 31 December. Nothing was sold less."""
    with captive._only_yearly_sales() as quarters:
        sales = dhcr.load_dhcr_data()["rev"]
    assert set(captive.CLOUDS) <= set(sales) and quarters
    sums = [dhcr.compute_enterprise_demand(sales, D(day))["aggregate_run_rate_usd_b"]
            for day in ("2026-06-10", "2026-06-30", "2026-12-31", "2027-03-31")]
    assert sums == sorted(sums) and sums[0] > 100


@pytest.mark.parametrize("quarter, first", [("2026-Q1", "2026-03-31"), ("2026-Q2", "2026-06-30"), ("2026-Q4", "2026-12-31")])
def test_a_quarter_counts_from_its_last_day(quarter, first):
    day = D(first)
    assert captive._over(quarter, day) and not captive._over(quarter, date.fromordinal(day.toordinal() - 1))
    found = dhcr.compute_enterprise_demand({"aws_ai_services": [dict(quarter=quarter, revenue_usd_b_annualized=1.0)]}, day)
    assert found["aggregate_run_rate_usd_b"] == 1.0             # the shared rule reads it on the same day


# ----------------------------------------------------------- half-yearly research

@pytest.fixture
def week(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)


def test_the_last_research_is_shown_beside_the_one_before(week):
    r = captive.research(D("2027-01-08"), 2)
    assert (r.day, r.next) == (D("2026-10-01"), D("2027-04-01"))            # not the answers that were refused later
    assert r.uses == [Use("Consumer chat", 50, 60, 8000, 10000, 3000), Use("Coding agents", 50, 40, 96000, 90000, None)]
    assert (r.average, r.average_before) == (52000, 42000)
    assert (r.average_found, r.score_found) == (49500, 52)
    assert (r.memory, r.memory_before, r.model, r.model_before) == (4.6, 6.6, "Model B", "Model A")


def test_before_a_second_research_there_is_nothing_to_compare(week):
    r = captive.research(D("2026-07-31"), 2)
    assert (r.day, r.next) == (D("2026-05-25"), D("2026-10-01")) and r.average == r.average_before == 42000
    assert all(u.share == u.share_before and u.length == u.length_before and u.found is None for u in r.uses)
    assert r.memory == r.memory_before == 6.6


@pytest.mark.parametrize("content", [None, "{", "{}", '{"typical_context_tokens": {}, "volume_shares": {"history": []}}'])
def test_without_a_readable_file_the_page_goes_without_it(week, content, caplog):
    captive.LENGTHS.rename("state/elsewhere.json") if content is None else captive.LENGTHS.write_text(content)
    assert captive.research(D("2027-01-08"), 2) is None and "not readable" in caplog.text


def test_the_next_research_is_when_its_jobs_run():
    """Both jobs start twice a year. If their plan is changed, the page must not go on naming the old day."""
    for name in ("context_length_research", "inference_arch_research"):
        plan = (world.REPO / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
        day, months = re.search(r"cron: \"\d+ \d+ (\d+) ([\d,]+) \*\"", plan).groups()
        assert day == "1" and tuple(map(int, months.split(","))) == captive.MONTHS, name
    days = [captive.next_research(D(d)) for d in ("2026-03-31", "2026-04-01", "2026-12-25")]
    assert days == [D("2026-04-01"), D("2026-10-01"), D("2027-04-01")]


def test_what_would_move_the_score_follows_the_matrix():
    """The market buys one row above the need, so the score is that of the row above."""
    score = lambda row, column: dhcr.compute_position_score(*dhcr.compute_market_deployed_cell(row, column))
    assert captive.ahead(2, 1) == (f"Requests of 200K tokens on average would lift the score to {score(2, 2)}; "
                                   f"a model that needs less than 4 GB would take it to {score(1, 1)}")
    assert (score(2, 2), score(1, 1)) == (65, 40)
    assert captive.ahead(0, 1) == f"Requests of 200K tokens on average would lift the score to {score(0, 2)}"
    assert captive.ahead(4, 4) == f"A model that needs less than 32 GB would take it to {score(3, 4)}"


def test_the_facts_of_the_page_come_from_the_saved_state(week):
    ratio = captive.facts(world.RATIO, 48, D("2027-01-08"), "2026-Q1")
    assert (ratio.score, ratio.before, ratio.cell, ratio.needed) == (52, 48, (4, 2), (3, 2))
    assert (ratio.sales, ratio.growth, ratio.quarter, ratio.trend) == (121.0, 231.2, "2026-Q1", "falling")
    assert ratio.others == [("Cerebras WSE-3", "<1%")] and ratio.research.day == D("2026-10-01") and "200K tokens" in ratio.ahead
