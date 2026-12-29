"""The short rules on the page say what the code does: every figure in them is tried out at its limit."""
from datetime import date

import pandas as pd
import pytest

from src.analysis import capex_ledger, competitor_aggregator, dhcr, tape_circuit_breaker
from src.analysis.competitor_scoring import compute_competitor_snapshot, load_competitor_state
from src.analysis.computed_verdicts import evaluate_capex_ocf, evaluate_pe
from src.config import INDICATORS
from src.data.cycle_matrix import MATRIX, classify_contract_row, classify_spot_column
from src.weekly import analysts, layout, readings, replay
from src.weekly.catalog import (BOOM, CAPTIVE, CATALOG, CUT, DEEP, DRAM, INSIDERS, LABEL, LEADERS, MANY, MOST, ORDER, PLATEAU,
                                RIVALS, TIER, WATCH_ONLY)
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import act, path

DAY = date(2027, 1, 8)


def says(signal_id, *parts):
    entry = CATALOG[signal_id]
    for part in parts:
        assert part in f"{entry.fires} | {entry.ends}", (signal_id, part)


def test_every_signal_has_an_entry_except_the_us_listing():
    """The shares trade in New York since July 2026, so that signal has nothing left to say."""
    assert {i.id for i in INDICATORS} - set(CATALOG) == {"t1_us_adr_event"}
    assert set(CATALOG) == set(ORDER) == set(TIER) == set(LABEL) and len(ORDER) == 25
    assert WATCH_ONLY == {CAPTIVE, RIVALS} and set(DEEP) | {BOOM, PLATEAU, INSIDERS, DRAM} <= set(CATALOG)
    assert [sum(TIER[i] == tier and i not in WATCH_ONLY for i in CATALOG) for tier in (1, 2, 3, 4)] == [6, 7, 6, 4]


def test_dram_matrix():
    says("t1_spot_decline", "spot 20% below its 12-week high", "up under 10% in 3 months", "rises 20% in 3 months")
    field = lambda growth, fall: MATRIX[(classify_contract_row(growth)[0], classify_spot_column(fall)[0])].value
    assert field(57, -20.1) == FIRED and field(57, -19.9) == PARTIAL
    assert field(9.9, 0) == FIRED and field(10, 0) == PARTIAL and field(20, 0) == NOT_FIRED
    for step, limit in readings.SPOT_STEPS.items():
        assert classify_spot_column(limit - 0.01)[0] == step and classify_spot_column(limit)[0] == step - 1


def test_analyst_houses():
    says("t2_eps_revisions", "Morgan Stanley and Goldman Sachs turn", "downgrade", "10% cut", "sell call",
         "one of them and 10% of the rest", "a third of all")
    assert (LEADERS, CUT, MANY, MOST) == (("Morgan Stanley", "Goldman Sachs"), 10, 0.10, 1 / 3)
    cut = lambda after: analysts.turned([act("2026-12-01", "UBS", "$1,000"), act("2027-01-05", "UBS", after, "$1,000")],
                                        "SK Hynix", DAY)
    assert cut("$900") and not cut("$901")

    def status(others, *leaders):
        """`others`: so many of 30 houses have turned."""
        why = lambda turned: {"SK Hynix": {"rating": "Hold"} if turned else {}}
        return analysts.judge({**{house: why(house in leaders) for house in LEADERS},
                               **{f"House {n}": why(n < others) for n in range(30)}}).status
    morgan, goldman = LEADERS
    assert [status(0), status(3), status(4), status(10), status(11)] == [NOT_FIRED, NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert [status(0, morgan), status(2, goldman), status(3, goldman)] == [PARTIAL, PARTIAL, FIRED]
    assert status(0, morgan, goldman) == FIRED


def test_price_earnings():
    says("t2_pe_compressed", "under 5 (SK Hynix), 6 (Samsung) or 8 (Micron)")
    tickers = {name: ticker for ticker, name in analysts.STOCKS.items()}
    limits = {"SK Hynix": 5, "Samsung": 6, "Micron": 8}
    assert set(limits) == set(tickers)
    for name, limit in limits.items():
        status = lambda value: evaluate_pe({"forward_pe": {tickers[name]: value}})["status"]
        assert status(limit - 0.01) == FIRED and status(limit) == NOT_FIRED


def test_cash_flow():
    says("t2_hyperscaler_capex_revenue", "more than 50%", "under 40%")
    status = lambda mean: evaluate_capex_ocf({"mean_capex_ocf_ratio_2q": mean / 100})["status"]
    assert [status(v) for v in (50.1, 50, 40.1, 40)] == [FIRED, PARTIAL, PARTIAL, NOT_FIRED]


def test_spending_plans():
    says("t3_capex_plateau", "three of the four", "None of the four")
    held = {"mid": 100, "prior_mid": 100, "low": 100, "high": 100, "period": "CY2026", "event_date": "2026-10-28"}
    raised = {**held, "mid": 120}
    for n, status in enumerate((NOT_FIRED, PARTIAL, PARTIAL, FIRED, FIRED)):
        ledger = {c: held if i < n else raised for i, c in enumerate(capex_ledger.COMPANIES)}
        assert capex_ledger.evaluate_plateau(ledger)["status"] == status, n


def test_competitors():
    says("t1_competitor_dynamics", "20% of its profit", "one of the four fires", "less than 10%")
    state = load_competitor_state()

    def status(share, part=NOT_FIRED):
        subs = {k: {**v, "current_status": NOT_FIRED, "estimated_eps_impact_pct": 0}
                for k, v in state.items() if k.startswith("sub_")}
        subs["sub_7a_cxmt"] |= {"current_status": part, "estimated_eps_impact_pct": share}
        return compute_competitor_snapshot(state=subs).composite_status
    assert [status(v) for v in (9.9, 10, 19.9, 20)] == [NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert status(0, FIRED) == FIRED and status(0, PARTIAL) == PARTIAL


def test_captive_ratio():
    says(CAPTIVE, "a score under 30, or under 65 while AI sales of the cloud companies grow less than 10%",
         "A score of 65 or more, or AI sales that grow more than 50% a year")
    status = lambda score, growth: dhcr.map_status(score, dhcr.classify_volume_trajectory(growth))["status"]
    assert [status(s, 0) for s in (29, 30, 64, 65)] == [FIRED, FIRED, FIRED, NOT_FIRED]
    assert [status(s, 100) for s in (29, 30, 65)] == [FIRED, NOT_FIRED, NOT_FIRED]
    assert [status(52, growth) for growth in (9.9, 10, 50, 50.1)] == [FIRED, PARTIAL, PARTIAL, NOT_FIRED]


def test_the_parts_of_the_competitors():
    """What each of the four parts waits for. The page only says that one of them fires the signal."""
    part = lambda key, **facts: competitor_aggregator._evaluate_sub_status(key, {"current_state": facts}, {})[0]
    china, flash = "sub_7a_cxmt", dict(sandisk_kioxia_hbf_lead="ahead", hbf_share_of_accelerator_memory_pct=10)
    assert part(china, cxmt_oem_mainstream_wins=["HP"]) == FIRED and part(china, cxmt_oem_lowend_wins=["HP"]) == PARTIAL
    assert [part("sub_7b_samsung_hbm4", samsung_hbm4_nvidia_share_pct=n) for n in (24, 25, 50, 51)] == [
        NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert [part("sub_7c_micron", micron_total_hbm_share_pct=n) for n in (21, 22, 29, 30)] == [
        NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert [part("sub_7d_hbf", hbf_hot_tier_substitution_events=["x"] * n, **flash) for n in (0, 1, 2)] == [
        NOT_FIRED, PARTIAL, FIRED]


def test_weaker_than_the_market():
    says("t3_relative_strength", "more than 10 points behind over both 5 and 20 days", "smaller than 5 points for five sessions")
    flat = path(("2024-06-03", 100.0), ("2027-01-12", 100.0))

    def days(*steps):
        """Micron moves by these percentages, one per session, up to 8 January."""
        stock = flat.copy()
        level, last = 100.0, stock.index.get_loc(pd.Timestamp(DAY))
        for n, step in enumerate(steps):
            level *= 1 + step / 100
            stock.iloc[last - len(steps) + 1 + n:] = level
        history = pd.DataFrame({"SK Hynix": flat, "Micron": stock, "S&P 500": flat})
        first = history.index[last - len(steps)].date()
        return [d["status"] for d in replay.relative_strength(history, first, DAY)]
    assert days(-10.5) == [FIRED] and days(-9.5) == [PARTIAL] and days(-4.5) == [NOT_FIRED]
    # Six quiet sessions: the fall leaves the 5-day window after five of them, then five calm ones are needed.
    after = days(-12, *[0] * 10)
    assert after[:9] == [FIRED] * 9 and after[-1] != FIRED and after.count(FIRED) == 9


def test_the_way_down_for_the_alarm():
    text = readings.alarm_release(3, 120_000.0, 200_000.0)
    assert f"{tape_circuit_breaker.DEESC_SESSIONS_ABOVE_MA50} closes in a row" in text
    assert "above ₩170,000." in text and tape_circuit_breaker.DEESC_DD_RECOVERY == -0.15 and not readings.alarm_release(0, 1.0, 1.0)


@pytest.mark.parametrize("signal_id", CATALOG)
def test_entries_are_short_and_plain(signal_id):
    for text in (LABEL[signal_id], *CATALOG[signal_id]):
        assert text and len(text) <= 125 and not text.endswith(".") and "t1_" not in text
    assert layout.escape(LABEL[signal_id])
