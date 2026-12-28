"""Every status is final before a sentence is written, and the store says what the report says."""
import json
from datetime import timedelta

import pytest

import weekly_world as world
from src.analysis import capex_ledger
from src.state import load_indicator_evidence_store
from src.weekly import signals, stories
from src.weekly.collect import Log
from src.weekly.cost import Meter
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import D, NEWS, WEEK, action, closes, path


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    return tmp_path


def judge(ai=None, before=None, news=None, log=None, **changes):
    meter, harvest = Meter(ai or world.AI(), sleep=lambda s: None), world.harvest(**changes)
    found = stories.read_news(harvest, meter) if news is None else news
    return signals.judge(WEEK, before or world.before(), harvest, found, "flat", meter, log or Log())


def status(outcome, signal_id):
    return next(s for s in outcome.signals if s.id == signal_id)


def test_a_quiet_week_changes_nothing_and_asks_little():
    ai = world.AI(topics={"contract": ["t2_ltas_signed"]})
    out = judge(ai)
    assert out.moves == [] and len(out.signals) == 26
    assert {s.id: s.status for s in out.signals} == world.before().statuses
    assert all(s.since == D("2026-10-01") for s in out.signals)
    assert ai.kinds().count("signal") == 1                  # only the signal with new evidence
    assert out.notes["t2_ltas_signed"].stand.startswith("Assessment of t2_ltas_signed.")
    assert out.notes["t1_lead_times"].stand == "Lead times stay long."      # the last assessment stands
    assert out.phase_days[-1]["phase"] == 5 and out.alarm["level"] == 3


def test_a_change_needs_two_readings_and_is_dated_by_the_story_behind_it():
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    out = judge(ai)
    move, = out.moves
    assert (move.id, move.before, move.after, move.day) == ("t4_capex_slashed", PARTIAL, FIRED, D("2027-01-07"))
    assert move.reason == "Micron stops a second plant."
    assert out.decided["t4_capex_slashed"].title == NEWS[3].title
    assert status(out, "t4_capex_slashed").since == D("2027-01-07")
    assert ai.kinds().count("signal") == 2


def test_the_store_says_what_the_report_says(folder):
    """F6: the daily report saves it before the last rules have run."""
    ai = world.AI(topics={"spot": ["t1_oem_inventory"]}, opinions={"t1_oem_inventory": {
        "fired_status": PARTIAL, "deciding": 1,
        "evidence_for_change_vs_yesterday": "REVERSAL: Suppliers now hold six weeks of stock."}})
    out = judge(ai)
    store = load_indicator_evidence_store()
    assert {i: e.current_status for i, e in store.items()} == {s.id: s.status for s in out.signals}
    entry = store["t1_oem_inventory"].evidence_log[-1]
    assert entry.value == "Fired → Partially fired: Suppliers now hold six weeks of stock."
    assert entry.date == "2027-01-06" and entry.reversal_condition.startswith("Suppliers under 3 weeks")
    assert out.moves[0].reversal == "Suppliers now hold six weeks of stock."


def test_price_rules_move_on_their_own_day_and_reach_the_phase():
    crash = path(("2024-06-03", 125.0), ("2026-06-22", 1300.0), ("2027-01-04", 760.0), ("2027-01-06", 560.0), ("2027-01-12", 555.0))
    out = judge(closes=closes(Micron=crash))
    move, = [m for m in out.moves if m.id == "t3_relative_strength"]
    assert move.after == FIRED and move.day == D("2027-01-05") and "Micron" in move.reason
    assert out.notes["t3_relative_strength"].stand == "" and "Micron" in status(out, move.id).reading


def test_a_dram_day_that_came_and_went_is_kept_as_undone():
    days = world.workdays("2026-10-05", "2027-01-08")
    world.spot([(d, 60.0 if d < "2026-12-05" else 30.0 if d == "2027-01-05" else 50.0 if d < "2027-01-06" else 68.0
                 if d == "2027-01-08" else 60.0) for d in days])
    out = judge()
    dram = [m for m in out.moves if m.id == "t1_spot_decline"]
    assert dram and all(m.day > WEEK.after for m in dram)
    assert status(out, "t1_spot_decline").status == dram[-1].after


def test_analyst_cuts_count_from_the_day_they_come_in():
    cuts = [action("2027-01-05", -33.0, -9.0), action("2027-01-06", -20.0, -8.0, broker="KB Securities", new=1_800_000)]
    out = judge(actions=cuts)
    move, = out.moves
    assert (move.id, move.after, move.day) == ("t2_eps_revisions", FIRED, D("2027-01-06"))
    assert move.reason == "SK Hynix has 17.0 points of analyst cuts in 30 days, the limit is 15"


def test_missing_values_never_switch_a_signal(folder):
    log, before = Log(), world.before()
    before.carry.pe, before.carry.pe_day = {"SK Hynix": 2.2, "Micron": 3.7, "Samsung": 2.4}, WEEK.after
    out = judge(before=before, log=log, pe={"Micron": 9.5}, cash={"Microsoft": 10.0}, actions=[])
    assert out.moves == []
    assert "SK Hynix 2.2, Micron 9.5" in status(out, "t2_pe_compressed").reading
    assert "figures of 1 Jan" in status(out, "t2_pe_compressed").reading
    assert status(out, "t2_hyperscaler_capex_revenue").reading == ""
    assert log.down == ["cash flow of the cloud companies"]
    assert judge(before=before, pe={}).moves == []


# ------------------------------------------------ cloud spending levelling off

LINES = {"Amazon": "LEDGER_UPDATE: Amazon | CY2026 | 220 | 2027-01-06 | prior=220 | verb=reiterated | the call",
         "Meta": "LEDGER_UPDATE: Meta | CY2027 | 150-160 | 2027-01-06 | prior=155 | verb=held | the call"}


def transcript(folder, company, day):
    target = folder / "state" / "digests" / day
    target.mkdir(parents=True, exist_ok=True)
    (target / f"transcript_{company}_{day}.json").write_text(json.dumps({
        "source_id": f"Motley Fool / {company} / {day}", "source_type": "earnings_transcript",
        "published_date_iso": day, "title": f"{company} results", "raw_url": f"https://fool.example/{company}",
        "key_metrics": {"capex_usd_b": 220}, "key_quotes": ["We keep our plan."], "signal_relevance": []}))


def plateau(folder, *readings, log=None):
    transcript(folder, "Amazon", "2027-01-06")
    transcript(folder, "Meta", "2027-01-06")
    say = lambda text: {"fired_status": NOT_FIRED, "fired_status_evidence": [text]}
    ai = world.AI(opinions={"t3_capex_plateau": [say(r) for r in readings]})
    return judge(ai, log=log), ai


def test_three_held_plans_turn_the_signal_on_whatever_the_model_thinks(folder):
    both = f"First. {LINES['Amazon']} And {LINES['Meta']}"
    out, ai = plateau(folder, both, both)
    move, = out.moves
    assert (move.id, move.before, move.after, move.day) == ("t3_capex_plateau", PARTIAL, FIRED, D("2027-01-06"))
    assert move.reason == ("Amazon held its plan: $220B for CY2026 after $220B (call of 6 Jan). "
                           "Meta held its plan: $150–160B for CY2027 after $155B (call of 6 Jan).")
    assert "Microsoft, Amazon, Meta" in status(out, "t3_capex_plateau").reading
    assert out.decided["t3_capex_plateau"].url == "https://fool.example/Amazon"
    assert capex_ledger.load_ledger()["Amazon"]["event_date"] == "2027-01-06"


def test_figures_of_only_one_reading_stay_out_of_the_ledger(folder):
    log = Log()
    out, _ = plateau(folder, LINES["Amazon"], LINES["Amazon"].replace("220 |", "240 |", 1), log=log)
    assert out.moves == [] and capex_ledger.load_ledger()["Amazon"]["event_date"] < "2026-09"
    assert "Spending plans of Amazon: two readings gave different figures" in log.health[0]


def test_a_call_that_is_in_the_ledger_does_not_count_again(folder):
    raised = {"Amazon": {"period": "CY2026", "low": 220.0, "high": 220.0, "event_date": "2027-01-05"}}
    assert signals.agreed([LINES["Amazon"]] * 2, raised) == ([], [])
    old = {"Amazon": {**raised["Amazon"], "event_date": "2026-10-29"}}
    assert signals.agreed([LINES["Amazon"]] * 2, old) == ([LINES["Amazon"]], [])
    assert signals.agreed([LINES["Amazon"].replace("2027-01-06", "2027-13-41")] * 2, raised) == ([], [])


# ------------------------------------------------------------------ composites

def test_a_rival_event_of_the_week_counts_in_the_same_report():
    ai = world.AI(events={"HBM output": {"competitor_signals": {"cxmt_oem_mainstream_win": "Dell"}}})
    move, = judge(ai).moves
    assert (move.id, move.before, move.after) == ("t1_competitor_dynamics", NOT_FIRED, FIRED)
    assert move.reason.startswith("Rivals would cost SK Hynix about") and "CXMT" in move.reason


def test_the_listing_is_judged_after_all_others(monkeypatch):
    seen = {}

    def late(tier_assessments, dhcr_snapshot):
        seen.update({a.id: a.current_status for a in tier_assessments}, score=dhcr_snapshot["position_score"])
        return True
    monkeypatch.setattr(signals, "cycle_phase_4_late_from_indicators", late)
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "New."}})
    judge(ai)
    assert seen["t4_capex_slashed"] == FIRED and seen["t1_competitor_dynamics"] == NOT_FIRED and seen["score"] == 52


def test_the_rival_parts_say_what_they_rest_on_and_how_old_it_is():
    def part(summary, **state):
        return {"current_state": state, "evidence_log": [{"date": "2026-05-22", "summary": summary}]}
    state = {
        "sub_7a_cxmt": part("DRAM share ~5%, DDR5 share ~2%.", cxmt_ddr5_share_pct=2.0, cxmt_oem_mainstream_wins=["HP"]),
        "sub_7b_samsung_hbm4": part("SK Hynix 70%, Samsung ~28-30%, margin 34%.", sk_hynix_hbm4_nvidia_share_pct=70,
                                    samsung_hbm4_nvidia_share_pct=28),
        "sub_7c_micron": part("18% of HBM.", micron_total_hbm_share_pct=18, micron_hbm_share_growth_source="samsung"),
        "sub_7d_hbf": {"current_state": {"hbf_hot_tier_substitution_events": []}}}
    assert signals.rival_facts(state) == {
        "7A": "about 2% of all DDR5 (May 2026); large device makers have begun to use its DRAM",
        "7B": "NVIDIA's HBM4: SK Hynix 70%, Samsung 28% (May 2026)",
        "7C": "about 18% of all HBM (May 2026), won from Samsung", "7D": "has not replaced HBM anywhere so far"}
    state["sub_7b_samsung_hbm4"]["current_state"]["samsung_hbm4_nvidia_share_pct"] = 34.5
    assert signals.rival_facts(state)["7B"] == "NVIDIA's HBM4: SK Hynix 70%, Samsung 34.5%"      # came with the news
    assert signals.rival_facts({}) == {"7D": "has not replaced HBM anywhere so far"}


def test_the_listing_parts_have_no_event_ahead_once_the_shares_trade():
    statuses = {"8A": PARTIAL, "8B": NOT_FIRED, "8C": "Pre-event", "8D": "Pre-event"}
    state = {"sub_8a_f1_filing": {"current_state": {"f1_filed": True, "f1_filing_date": "2026-06-24 10:04:51+00:00"}},
             "sub_8b_roadshow_demand": {"current_state": {"demand_classification": "strong"}}}
    ahead, done = (signals.listing_parts(statuses, state, trades) for trades in (False, True))
    assert [p.status for p in ahead] == [PARTIAL, NOT_FIRED, "Pre-event", "Pre-event"]
    assert [p.status for p in done] == [PARTIAL, NOT_FIRED, "No figure", NOT_FIRED]
    assert [p.fact for p in done] == ["filed on 24 Jun 2026", "demand was strong", "discount to the Korean price not known", ""]
    state["sub_8c_pricing_day"] = {"current_state": {"pricing_discount_pct": 4.5}}
    assert signals.listing_parts(statuses, state, True)[2].fact == "sold 4.5% below the Korean price"


def test_insider_sales_are_those_of_sk_hynix_in_the_last_90_days(folder):
    """The saved list of 26 December: a purchase in July and two sales at Micron made the part partially fired."""
    old = [{"insider": "Chairman", "role": "SK Group Chairman", "usd_m": 3.41, "date": "2026-07-31"},
           {"insider": "Micron EVP", "role": "Executive Vice President", "usd_m": 14.01, "date": "2026-12-21"}]
    state = lambda *sales: {signals.SALES: {"current_status": PARTIAL, "current_state": {
        "insider_sales_in_window": [*old, *sales], "insider_sales_total_usd_m_in_window": 17.42}}}
    show = lambda state: signals.listing_parts({"8D": state[signals.SALES]["current_status"]}, state, True)
    before = state()
    part, = show(signals.recent_sales(before, D("2027-01-08")))
    assert (part.status, part.fact) == (NOT_FIRED, "") and before == state()
    sale = {"insider": "Kim", "role": "CFO of SK hynix", "usd_m": 12, "date": "2026-10-10T00:00:00Z"}
    part, = show(signals.recent_sales(state(sale), D("2027-01-08")))
    assert (part.status, part.fact) == (PARTIAL, "$12.0M in 90 days")
    assert show(signals.recent_sales(state(sale), D("2027-01-09")))[0].status == NOT_FIRED       # 91 days
    assert signals.recent_sales({}, D("2027-01-08"))[signals.SALES]["current_status"] == "Pre-event"


def test_the_length_of_context_is_kept_by_the_week_and_compared_with_a_quarter_ago(folder):
    file = folder / signals.CONTEXT
    entry = lambda day, tokens: {"date": day, "operative_context_tokens": tokens, "band": "C2"}
    first = [entry("2025-06-01", 9), entry("2026-10-01", 44_000), entry("2026-10-12", 45_000), entry("2026-12-30", 48_000)]
    file.write_text(json.dumps({"typical_context_tokens": {"x": 1}, "operative_context_history": first}), encoding="utf-8")
    captive = status(judge(), "t1_decode_hbm_captive_ratio") and judge().captive
    assert (captive.context_before, captive.context_since) == (45_000, D("2026-10-12"))         # 88 days, not 99
    saved = json.loads(file.read_text(encoding="utf-8"))
    assert saved["typical_context_tokens"] == {"x": 1}
    assert [h["date"] for h in saved["operative_context_history"]] == [        # one entry a week, 18 months are kept
        "2026-10-01", "2026-10-12", "2026-12-30", "2027-01-08"]
    file.write_text("no json", encoding="utf-8")
    assert judge().captive.context_before == 0
    assert signals.quarter_ago([entry("2027-01-01", 1), entry("2027-01-08", 2)]) is None


def test_the_real_captive_ratio_takes_these_arguments(monkeypatch):
    from src.analysis.dhcr import compute_dhcr_snapshot
    monkeypatch.setattr(signals, "compute_dhcr_snapshot", compute_dhcr_snapshot)
    found = signals._captive_ratio("falling", 50, WEEK)
    captive = found.details
    assert 0 <= captive.score <= 100 and found.steps[0].status in (FIRED, PARTIAL, NOT_FIRED)
    assert found.line[0].startswith(f"{captive.score} of 100") and captive.before == 50
    assert all(1 <= n <= 5 for n in captive.cell) and captive.context > 1000 and captive.memory > 0 and captive.model
    notes = compute_dhcr_snapshot(extraction_log_signals=[]).substitution_risk_notes
    assert captive.trend in ("rising", "flat", "falling") and len(captive.others) == len(notes) > 0     # each one is understood
    assert all(note.startswith(f"{name}: estimated {share} AI") for (name, share), note in zip(captive.others, notes))


def test_the_alarm_and_the_phase_are_replayed_from_the_last_session():
    before = world.before()
    before.carry.alarm["through"] = before.carry.phase["through"] = (WEEK.after - timedelta(days=2)).isoformat()
    out = judge(before=before)
    assert [d["day"] for d in out.alarm_days] == [D(f"2027-01-0{n}") for n in (4, 5, 6, 7, 8)]
    assert out.alarm["through"] == out.phase["through"] == "2027-01-08"
