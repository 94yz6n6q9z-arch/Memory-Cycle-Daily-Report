"""The short rules on the page say what the code does: every figure in them is tried out at its limit."""
from datetime import date

import pandas as pd
import pytest

from src.analysis import adr_aggregator, capex_ledger, competitor_aggregator, tape_circuit_breaker
from src.analysis.competitor_scoring import compute_competitor_snapshot, load_competitor_state
from src.analysis.computed_verdicts import evaluate_capex_ocf, evaluate_pe
from src.config import INDICATORS, PHASE5_TROUGH_ANCHORS_FROM_PEAK
from src.data.cycle_matrix import MATRIX, classify_contract_row, classify_spot_column
from src.weekly import analysts, layout, readings, replay
from src.weekly.catalog import CATALOG, ORDER
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import action, path

DAY = date(2027, 1, 8)


def says(signal_id, *parts):
    entry = CATALOG[signal_id]
    for part in parts:
        assert part in f"{entry.fires} | {entry.ends} | {entry.more}", (signal_id, part)


def test_every_signal_has_an_entry():
    assert set(CATALOG) == {i.id for i in INDICATORS} == set(ORDER) and len(ORDER) == 26


def test_dram_matrix():
    says("t1_spot_decline", "spot 20% below its 12-week high", "growth under 10%", "growth stays above 20%")
    field = lambda growth, fall: MATRIX[(classify_contract_row(growth)[0], classify_spot_column(fall)[0])].value
    assert field(57, -20.1) == FIRED and field(57, -19.9) == PARTIAL
    assert field(9.9, 0) == FIRED and field(10, 0) == PARTIAL and field(20, 0) == NOT_FIRED
    for step, limit in readings.SPOT_STEPS.items():
        assert classify_spot_column(limit - 0.01)[0] == step and classify_spot_column(limit)[0] == step - 1


def test_analyst_points():
    says("t2_eps_revisions", "more than 15 points in 30 days", "Cuts under 15 points", "more than 10%")
    assert (analysts.ON, analysts.EARLY, analysts.ONE_CUT, readings.EPS_LIMIT) == (15, 10, 10, 15)


def test_price_earnings():
    says("t2_pe_compressed", "under 5 (SK Hynix), 6 (Samsung) or 8 (Micron)")
    tickers = {name: ticker for ticker, name in analysts.STOCKS.items()}
    assert set(readings.PE_LIMIT) == set(tickers)
    for name, limit in readings.PE_LIMIT.items():
        status = lambda value: evaluate_pe({"forward_pe": {tickers[name]: value}})["status"]
        assert status(limit - 0.01) == FIRED and status(limit) == NOT_FIRED


def test_cash_flow():
    says("t2_hyperscaler_capex_revenue", "more than 50%", "under 40%")
    status = lambda mean: evaluate_capex_ocf({"mean_capex_ocf_ratio_2q": mean / 100})["status"]
    assert [status(v) for v in (readings.CASH_ON + 0.1, readings.CASH_ON, readings.CASH_OFF)] == [FIRED, PARTIAL, NOT_FIRED]


def test_spending_plans():
    says("t3_capex_plateau", "Three of the four", "None of the four")
    held = {"mid": 100, "prior_mid": 100, "low": 100, "high": 100, "period": "CY2026", "event_date": "2026-10-28"}
    raised = {**held, "mid": 120}
    for n, status in enumerate((NOT_FIRED, PARTIAL, PARTIAL, FIRED, FIRED)):
        ledger = {c: held if i < n else raised for i, c in enumerate(capex_ledger.COMPANIES)}
        assert capex_ledger.evaluate_plateau(ledger)["status"] == status, n


def test_competitors():
    says("t1_competitor_dynamics", "20% of its profit", "one of the four parts fires", "less than 10%")
    assert (readings.RIVALS_PARTLY, readings.RIVALS_ON) == (10, 20)
    state = load_competitor_state()

    def status(share, part=NOT_FIRED):
        subs = {k: {**v, "current_status": NOT_FIRED, "estimated_eps_impact_pct": 0}
                for k, v in state.items() if k.startswith("sub_")}
        subs["sub_7a_cxmt"] |= {"current_status": part, "estimated_eps_impact_pct": share}
        return compute_competitor_snapshot(state=subs).composite_status
    assert [status(v) for v in (9.9, 10, 19.9, 20)] == [NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert status(0, FIRED) == FIRED and status(0, PARTIAL) == PARTIAL


def test_the_parts_of_the_competitors():
    """The daily email names 50% and 70% for Samsung, the code uses 25% and 50%. The page says what the code does."""
    says("t1_competitor_dynamics", "7A fires when a large PC maker puts CXMT's DDR5 into mainstream models",
         "7B when Samsung gets more than half of NVIDIA's HBM4", "7C when Micron reaches 30% of all HBM",
         "7D when HBF replaces HBM in two products")
    part = lambda key, **facts: competitor_aggregator._evaluate_sub_status(key, {"current_state": facts}, {})[0]
    china, flash = "sub_7a_cxmt", dict(sandisk_kioxia_hbf_lead="ahead", hbf_share_of_accelerator_memory_pct=10)
    assert part(china, cxmt_oem_mainstream_wins=["HP"]) == FIRED and part(china, cxmt_oem_lowend_wins=["HP"]) == PARTIAL
    assert [part("sub_7b_samsung_hbm4", samsung_hbm4_nvidia_share_pct=n) for n in (24, 25, 50, 51)] == [
        NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert [part("sub_7c_micron", micron_total_hbm_share_pct=n) for n in (21, 22, 29, 30)] == [
        NOT_FIRED, PARTIAL, PARTIAL, FIRED]
    assert [part("sub_7d_hbf", hbf_hot_tier_substitution_events=["x"] * n, **flash) for n in (0, 1, 2)] == [
        NOT_FIRED, PARTIAL, FIRED]


def test_the_parts_of_the_us_listing():
    says("t1_us_adr_event", "8A is partially fired once the filing is in and fires if it is called off",
         "8B fires when demand is weak", "8C at a discount above 5%", "8D at $25M of insider sales")
    part = lambda key, **facts: adr_aggregator._evaluate_sub_status(key, {"current_state": facts}, "")[0]
    assert part("sub_8a_f1_filing", f1_filed=True) == PARTIAL and part("sub_8a_f1_filing", f1_canceled=True) == FIRED
    assert [part("sub_8b_roadshow_demand", demand_classification=d) for d in ("strong", "weak")] == [NOT_FIRED, FIRED]
    assert [part("sub_8c_pricing_day", pricing_discount_pct=n) for n in (2.9, 5, 5.1)] == [NOT_FIRED, PARTIAL, FIRED]
    assert [part("sub_8d_insider_sales_in_window", insider_sales_total_usd_m_in_window=n) for n in (10, 24.9, 25)] == [
        PARTIAL, PARTIAL, FIRED]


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


def test_scenario_lows_and_alarm():
    assert PHASE5_TROUGH_ANCHORS_FROM_PEAK == {"bear": -65.0, "base": -57.5, "bull": -50.0}    # printed under the table
    text = readings.alarm_release(3, 100_000.0, 120_000.0, 200_000.0)
    assert f"{tape_circuit_breaker.DEESC_SESSIONS_ABOVE_MA50} sessions in a row" in text
    assert "above ₩170,000, 15% below its high" in text


def test_points_of_one_action_decide_at_the_limit():
    assert analysts.judge([action("2027-01-05", -9.0, -15.0)], DAY).status == PARTIAL
    assert analysts.judge([action("2027-01-05", -9.0, -15.1)], DAY).status == FIRED


@pytest.mark.parametrize("entry", CATALOG.values(), ids=CATALOG)
def test_entries_are_short_and_plain(entry):
    for text in (entry.name, entry.fires, entry.ends):
        assert text and len(text) <= 125 and not text.endswith(".") and "t1_" not in text
    assert layout.escape(entry.short)
