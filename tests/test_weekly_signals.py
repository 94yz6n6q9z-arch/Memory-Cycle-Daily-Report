"""Every status is final before a sentence is written, and the store says what the report says."""
import json
from datetime import timedelta

import pytest

import weekly_world as world
from src.analysis import capex_ledger, dhcr
from src.state import (
    EvidenceEntry, IndicatorEvidence, load_indicator_evidence_store, save_indicator_evidence_store,
)
from src.weekly import analysts, cycle, history, signals, stories
from src.weekly.catalog import ESTIMATES, INSIDERS
from src.weekly.collect import Log, Sale
from src.weekly.cost import Meter
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import D, NEWS, WEEK, act, closes, path

REAL_RATIO = dhcr.compute_dhcr_snapshot         # before the invented week replaces it

@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    return tmp_path


def judge(ai=None, before=None, news=None, log=None, **changes):
    meter, harvest = Meter(ai or world.AI(), sleep=lambda s: None), world.harvest(**changes)
    analysts.add(harvest.acts, Log())
    found = stories.read_news(harvest, meter) if news is None else news
    return signals.judge(WEEK, before or world.before(), harvest, found, "flat", meter, log or Log())


def status(outcome, signal_id):
    return next(s for s in outcome.signals if s.id == signal_id)


def test_a_quiet_week_changes_nothing_and_asks_little():
    ai = world.AI(topics={"contract": ["t2_ltas_signed"]})
    out = judge(ai)
    assert out.moves == [] and len(out.signals) == 25
    assert {s.id: s.status for s in out.signals} == world.before().statuses
    assert all(s.since == D("2026-10-01") for s in out.signals)
    assert ai.kinds().count("signal") == 1                  # only the signal with new evidence
    assert out.notes["t2_ltas_signed"].stand.startswith("Assessment of t2_ltas_signed.")
    assert out.notes["t1_lead_times"].stand == "Lead times stay long."      # the last assessment stands
    assert out.phase_days[-1]["phase"] == 5 and out.alarm["level"] == 3


def test_nothing_is_asked_or_computed_about_the_us_listing(folder):
    """The shares trade in New York since July 2026. The entry of the daily report stays as it is."""
    store = load_indicator_evidence_store()
    store[world.LISTING] = IndicatorEvidence(world.LISTING, FIRED, "2026-07-10", "2026-12-31")
    save_indicator_evidence_store(store)
    ai = world.AI(events={"HBM output": {"adr_signals": {"insider_sale_event": {"insider": "A"}}}})
    out = judge(ai)
    assert world.LISTING not in {s.id for s in out.signals} and out.moves == []
    entry = load_indicator_evidence_store()[world.LISTING]
    assert (entry.current_status, entry.last_updated) == (FIRED, "2026-12-31")
    assert not any(world.LISTING in text for kind, text in ai.asked if kind == "signal")


def test_a_change_is_checked_and_dated_by_the_story_behind_it():
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    out = judge(ai)
    move, = out.moves
    assert (move.id, move.before, move.after, move.day) == ("t4_capex_slashed", PARTIAL, FIRED, D("2027-01-07"))
    assert move.reason == "Micron stops a second plant."
    assert out.decided["t4_capex_slashed"].title == NEWS[3].title
    assert status(out, "t4_capex_slashed").since == D("2027-01-07")
    assert ai.kinds()[-2:] == ["signal", "check"] and ai.kinds().count("signal") == 1


def test_a_new_assessment_comes_with_the_one_it_replaces():
    """What a status rests on is often older than the week, so the writer needs both."""
    out = judge(world.AI(topics={"contract": ["t1_lead_times"]}))
    note = out.notes["t1_lead_times"]
    assert note.stand.startswith("Assessment of t1_lead_times.") and note.file == "Lead times stay long."
    assert all(n.file == "" for i, n in out.notes.items() if i != "t1_lead_times")


def test_a_change_that_does_not_hold_leaves_the_assessment_and_says_what_is_missing():
    why = "Micron signed a contract. It cut no spending."
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, checks={"t4_capex_slashed": {
        "status": PARTIAL, "item": 0, "quote": "", "reason": why}}, opinions={"t4_capex_slashed": {
            "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    last = world.before()
    last.carry.notes["t4_capex_slashed"] = "Micron trimmed its plan by 4%."
    out = judge(ai, before=last)
    assert out.moves == [] and status(out, "t4_capex_slashed").status == PARTIAL
    note = out.notes["t4_capex_slashed"]
    assert (note.stand, note.latest) == ("Micron trimmed its plan by 4%.", why)


@pytest.mark.parametrize("source, holds", [("Reuters", True), ("BigGo Finance", False)])
def test_what_is_too_thin_for_a_status_is_too_thin_for_the_news(source, holds):
    """Preview of 29 December 2026: a forecast cut that never was fired a signal and became the headline of the page."""
    story = stories.Story("Micron stops a second plant", source, "https://a.example/1", D("2027-01-07"), signals=["t4_capex_slashed"])
    out = judge(world.AI(opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}}), news=[story])
    assert (len(out.moves), story.printable) == ((1, True) if holds else (0, False))


def test_the_store_says_what_the_report_says(folder):
    """F6: the daily report saves it before the last rules have run."""
    ai = world.AI(topics={"spot": ["t1_oem_inventory"]}, opinions={"t1_oem_inventory": {
        "fired_status": PARTIAL, "deciding": 1,
        "evidence_for_change_vs_yesterday": "REVERSAL: Suppliers now hold six weeks of stock."}})
    out = judge(ai)
    store = load_indicator_evidence_store()
    assert {i: e.current_status for i, e in store.items()} == {s.id: s.status for s in out.signals}
    entry = store["t1_oem_inventory"].evidence_log[-1]
    assert entry.value == "Fired → Partially fired: REVERSAL: Suppliers now hold six weeks of stock."     # can be searched for
    assert entry.date == "2027-01-06" and entry.reversal_condition.startswith("Hidden stock at device makers")
    assert out.moves[0].reversal == "Suppliers now hold six weeks of stock."


def test_price_rules_move_on_their_own_day_and_reach_the_phase():
    crash = path(("2024-06-03", 125.0), ("2026-06-22", 1300.0), ("2027-01-04", 760.0), ("2027-01-06", 560.0), ("2027-01-12", 555.0))
    out = judge(closes=closes(Micron=crash))
    move, = [m for m in out.moves if m.id == "t3_relative_strength"]
    assert move.after == FIRED and move.day == D("2027-01-05") and "Micron" in move.reason
    assert "Micron" in status(out, move.id).reading


def test_the_first_report_does_not_sell_its_own_price_rule_as_news():
    """The daily report goes by a forecast, so it may have had both signals elsewhere on the same day."""
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH})
    log, now = Log(), {s.id: s.status for s in judge().signals}
    daily = {signals.DRAM: FIRED, signals.SPREAD: NOT_FIRED}
    assert all(now[i] != told for i, told in daily.items())
    out = judge(before=world.before(statuses=daily, daily=True), log=log)
    assert not [m for m in out.moves if m.id in daily]
    assert {i: (status(out, i).status, status(out, i).before) for i in daily} == {i: (now[i], now[i]) for i in daily}
    assert sum("in the daily report, which goes by a forecast" in line for line in log.health) == 2
    later = judge(before=world.before(statuses=daily))      # after a weekly report every difference is a change
    assert {m.id for m in later.moves} >= set(daily)


def test_the_first_report_puts_a_wrong_step_back_right_without_calling_it_news():
    """F21: on 12 August the daily report took “PC/smartphone cuts” back although nothing had reversed."""
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH})
    cuts, back = "t1_demand_destruction", "Layer 2 transition Fired -> Partially fired. Reasoning: strong demand for AI."

    def first(*steps, **more):
        entries = [EvidenceEntry(day, "data_point", value, "Layer 2 reasoner", "live", "") for day, value in steps]
        save_indicator_evidence_store({cuts: IndicatorEvidence(cuts, PARTIAL, "2026-04-15", "2026-12-31", entries)})
        log = Log()
        out = judge(before=world.before(statuses={cuts: PARTIAL}, **more), log=log)
        assert not [m for m in out.moves if m.id == cuts]
        return status(out, cuts), [line for line in log.health if "nothing had reversed" in line]
    now, lines = first(("2026-04-15", "IDC lowers its forecast."), ("2026-08-12", back), daily=True)
    assert (now.status, now.before, now.since) == (FIRED, FIRED, D("2026-04-15"))
    assert lines == ["PC/smartphone cuts on Fri 1 Jan: Fired, Partially fired in the daily report, which stepped back on "
                     "12 Aug although nothing had reversed."]

    for steps, more in (
            ([("2026-08-12", f"{back} REVERSAL: IDC raised its forecast.")], {"daily": True}),      # that was right
            ([("2026-08-12", back), ("2026-10-01", "Not fired -> Partially fired. New.")], {"daily": True}),    # old
            ([("2026-08-12", back)], {})):                          # a weekly report has its own last status
        now, lines = first(*steps, **more)
        assert now.status == PARTIAL and lines == []


def test_a_dram_day_that_came_and_went_is_kept_as_undone():
    days = world.workdays("2026-10-05", "2027-01-08")
    world.spot([(d, 60.0 if d < "2026-12-05" else 30.0 if d == "2027-01-05" else 50.0 if d < "2027-01-06" else 68.0
                 if d == "2027-01-08" else 60.0) for d in days])
    out = judge()
    dram = [m for m in out.moves if m.id == "t1_spot_decline"]
    assert dram and all(m.day > WEEK.after for m in dram)
    assert status(out, "t1_spot_decline").status == dram[-1].after


def test_the_contract_price_stands_in_two_more_signals():
    out = judge()
    assert status(out, "t3_contract_decline").reading == (
        "DDR5 contract price of December: $52.00, +4.0% in a month, +30.0% in three")
    assert status(out, "t4_yoy_asp_negative").reading == "DDR5 contract price of December: +160% against a year ago"


def test_a_lower_contract_price_fires_whatever_the_reading_says():
    """The clearest sign of the turn must not hang on how a headline is read."""
    world.contract_prices({**world.PRICES_BY_MONTH, "2025-12": 60.0, "2026-12": 48.0})
    calm = {"fired_status": NOT_FIRED, "deciding": 0}
    ai = world.AI(topics={"spot": ["t3_contract_decline"]}, opinions={"t3_contract_decline": calm})
    out = judge(ai)
    moves = {m.id: m for m in out.moves}
    for signal_id, line in (("t3_contract_decline", "DDR5 contract price of December: $48.00, −4.0% in a month, +20.0% in three"),
                            ("t4_yoy_asp_negative", "DDR5 contract price of December: −20% against a year ago")):
        assert (status(out, signal_id).status, status(out, signal_id).reading) == (FIRED, line)
        assert (moves[signal_id].after, moves[signal_id].reason) == (FIRED, line)
    assert status(out, "t2_spot_contract_spread").status == NOT_FIRED           # spot costs $50, more than $48


def test_a_fall_that_is_on_file_cannot_be_read_away():
    world.contract_prices({**world.PRICES_BY_MONTH, "2026-12": 48.0})
    better = {"fired_status": NOT_FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "REVERSAL: Prices rise again."}
    ai = world.AI(topics={"spot": ["t3_contract_decline"]}, opinions={"t3_contract_decline": better})
    out = judge(ai, before=world.before(statuses={"t3_contract_decline": FIRED}))
    assert status(out, "t3_contract_decline").status == FIRED and "t3_contract_decline" not in {m.id for m in out.moves}


def test_a_contract_price_that_was_not_found_is_named_in_the_report():
    world.contract_prices({m: usd for m, usd in world.PRICES_BY_MONTH.items() if m != "2026-12"})
    log = Log()
    out = judge(log=log)
    assert "The DDR5 contract price of December was not found. The signals about prices rest on November." in log.health
    assert "of November: $50.00" in status(out, "t3_contract_decline").reading


def test_a_turn_of_an_analyst_house_counts_from_its_own_day():
    """Morgan Stanley has warned already. When Goldman Sachs follows, the signal is fully on."""
    out = judge(acts=[act("2027-01-05", "Daol", "₩1,000,000"), act("2027-01-06", "Goldman Sachs", "₩1,700,000")])
    move, = out.moves
    assert (move.id, move.before, move.after, move.day) == (ESTIMATES, PARTIAL, FIRED, D("2027-01-05"))
    assert move.reason == "2 of 12 analyst houses have turned, among them Morgan Stanley (warned investors)"
    assert status(out, ESTIMATES).reading == (
        "3 of 12 analyst houses have turned, among them Morgan Stanley (warned investors) and Goldman Sachs (target −15%)")
    assert out.crowds[0].status == FIRED and [c.stock for c in out.crowds] == ["", "SK Hynix", "Micron", "Samsung"]


def test_without_the_memory_the_last_status_stays(folder):
    (folder / analysts.FILE).write_text("\t".join(analysts.HEAD) + "\n")
    log = Log()
    out = judge(log=log, before=world.before(statuses={ESTIMATES: FIRED}))
    assert status(out, ESTIMATES).status == FIRED and out.crowds == [] and out.moves == []
    assert "the memory of the analyst houses" in log.down


# ------------------------------------------------- the first report with new rules

RECORD = [("2026-05-17", i, FIRED if i in world.ON else NOT_FIRED) for i in world.before().statuses]


@pytest.fixture
def record(folder):
    """What the daily reports said, and a prices table in which the shares fall from 22 June on."""
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH})
    history.FILE.write_text("".join(f"{day}\t{i}\t{s}\n" for day, i, s in RECORD))
    return lambda **changes: world.before(**{**dict(rules=1, turned=set(), statuses={ESTIMATES: NOT_FIRED}), **changes})


def test_new_rules_are_played_back_and_are_no_news(record):
    """28 December 2026: what only the new rules change must not stand in the report as an event of the week."""
    log, before = Log(), record(stands={ESTIMATES: "Analyst cuts in 30 days: SK Hynix 4.0 points."})
    out = judge(before=before, log=log)
    assert status(out, ESTIMATES).stand == ""
    assert out.moves == [] and status(out, ESTIMATES).status == PARTIAL and status(out, ESTIMATES).before == PARTIAL
    assert status(out, ESTIMATES).since == D("2026-06-29")
    assert before.turned == {"Morgan Stanley"} and before.phase == 5 and out.phase["current_phase"] == 5
    assert D("2026-06-29") <= before.phase_since < D("2026-08-08") and out.phase["warned_iso"] == "2026-06-29"
    line, = [text for text in log.health if text.startswith("New rules since this report")]
    assert "Analyst sentiment: Partially fired since 29 Jun (Not fired by the old points)." in line
    assert f"Phase 5: called on {before.phase_since.day} Jul, by the old rule on 8 Aug." in line
    assert out.phase["through"] == WEEK.kr_day.isoformat() and len(out.phase_days) == 5         # the week itself follows


def test_the_same_rules_are_not_played_back_again(record):
    log = Log()
    before = record(rules=signals.RULES, statuses={ESTIMATES: PARTIAL}, turned={"Morgan Stanley"})
    out = judge(before=before, log=log)
    assert before.phase_since == D("2026-08-08") and not any("New rules" in text for text in log.health)
    assert out.phase["phase_5_detected_date_iso"] == "2026-08-08"


def test_the_corrected_price_rule_puts_the_last_report_right_once(folder):
    """Second trial: “Spot/contract inverted” went off when the contract price came down to the spot price."""
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH, "2026-11": 56.0, "2026-12": 51.0})
    wrong = {signals.SPREAD: NOT_FIRED}
    log = Log()
    out = judge(before=world.before(rules=2, statuses=wrong), log=log)
    now = status(out, signals.SPREAD)
    assert (now.status, now.before) == (FIRED, FIRED) and not [m for m in out.moves if m.id == signals.SPREAD]
    assert "Spot/contract inverted on Fri 1 Jan: Fired by the corrected rule, Not fired in the last report." in log.health
    later = judge(before=world.before(statuses=wrong))          # the next time a difference is a change again
    assert [m.after for m in later.moves if m.id == signals.SPREAD] == [FIRED]


def test_the_first_fall_of_the_contract_price_is_told_by_its_figures(folder):
    """The reading had made “the first-ever decline” of a headline."""
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH, "2026-12": 48.0})
    story = stories.Story("DDR5 contract price drops by 4%, the first-ever drop", "Reuters", "https://a.example/1", D("2027-01-05"),
                          signals=["t3_contract_decline"])
    for ai in (world.AI(), world.AI(opinions={"t3_contract_decline": {
            "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "The first-ever decline."}})):
        out = judge(ai, news=[story])
        move, = [m for m in out.moves if m.id == "t3_contract_decline"]
        assert move.after == FIRED and move.reason.startswith("DDR5 contract price of December: $48.00, −4.0% in a month")
    assert move.day == D("2027-01-05") and out.decided[move.id] is story        # the story that reported it stays the source


def test_without_a_record_the_old_state_goes_on(folder):
    world.contract_prices({"2026-06": 39.0, "2026-07": 39.0, **world.PRICES_BY_MONTH})
    before = world.before(rules=1)
    out = judge(before=before)
    assert before.phase_since == D("2026-08-08") and out.phase["current_phase"] == 5


def test_missing_values_never_switch_a_signal(folder):
    log, before = Log(), world.before()
    before.carry.pe, before.carry.pe_day = {"SK Hynix": 2.2, "Micron": 3.7, "Samsung": 2.4}, WEEK.after
    out = judge(before=before, log=log, pe={"Micron": 9.5}, cash={"Microsoft": 10.0}, acts=[])
    assert out.moves == []
    assert status(out, "t2_pe_compressed").reading == (
        "P/E on next year's profit: SK Hynix 2.2, Micron 9.5, Samsung 2.4 (figures of 1 Jan)")
    assert status(out, "t2_pe_compressed").fresh == "Last report: SK Hynix 2.2, Micron 3.7, Samsung 2.4"
    assert status(out, "t2_hyperscaler_capex_revenue").reading == ""
    assert log.down == ["cash flow of the cloud companies"]
    assert judge(before=before, pe={}).moves == []


def test_each_figure_comes_with_that_of_the_last_report():
    before = world.before()
    before.carry.pe, before.carry.cash, before.carry.captive = {"SK Hynix": 2.5, "Micron": 4.1, "Samsung": 2.4}, 102.2, 48
    out = judge(before=before)
    fresh = lambda signal_id, last=out: status(last, signal_id).fresh
    assert fresh("t2_pe_compressed") == "Last report: SK Hynix 2.5, Micron 4.1, Samsung 2.4"
    assert fresh("t2_hyperscaler_capex_revenue") == "Last report: 102%" and "115%" in status(out, "t2_hyperscaler_capex_revenue").reading
    assert fresh("t1_decode_hbm_captive_ratio") == "Last report: 48 of 100"
    assert fresh("t1_spot_decline").startswith("Spot unchanged at $50.00. Last report: ")
    assert fresh("t3_relative_strength").startswith("Last report: SK Hynix ")
    before.carry.pe, before.carry.cash = {"SK Hynix": 2.3, "Micron": 3.8, "Samsung": 2.4}, 114.75      # the same as now
    again = judge(before=before)
    assert fresh("t2_pe_compressed", again) == "" == fresh("t2_hyperscaler_capex_revenue", again)


def test_the_sentence_of_the_last_report_stays_until_the_status_changes():
    stands = {"t4_layoffs": "No job cuts.", "t4_capex_slashed": "Micron paused one plant."}
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    out = judge(ai, before=world.before(stands=stands))
    assert status(out, "t4_layoffs").stand == "No job cuts." and status(out, "t4_capex_slashed").stand == ""
    asked = [text for kind, text in ai.asked if "from the last report: Micron paused one plant." in text]
    assert len(asked) == 2                                      # the first reading and the check


def test_the_newest_share_sale_says_where_that_signal_stands():
    sales = [Sale("Scott Deboer", D("2026-10-16"), D("2026-10-20"), 28_545, 25_690_500.0),
             Sale("Ann Older", D("2026-08-18"), D("2026-08-20"), 15_000, 14e6)]
    assert status(judge(sales=sales), INSIDERS).reading == "Last sale above $1M at Micron: Scott Deboer, $25.7M on 16 Oct"
    last = world.before(stands={INSIDERS: "Last sale above $1M at Micron: Ann Older, $14.0M on 18 Aug"})
    unknown = status(judge(before=last), INSIDERS)              # nothing read this week: the last known one stands
    assert unknown.reading == "" and unknown.stand.endswith("on 18 Aug")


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


def test_the_writer_learns_what_each_rival_does():
    note = judge().notes["t1_competitor_dynamics"].stand
    assert [part.split(":")[0] for part in note.split("; ")][:2] == ["CXMT", "Samsung"]
    assert all(f"{name}: " in note for name in signals.MAKERS.values())


def test_the_real_captive_ratio_takes_these_arguments(monkeypatch):
    monkeypatch.setattr(dhcr, "compute_dhcr_snapshot", REAL_RATIO)
    found, ratio = signals._captive_ratio("falling", 50, WEEK)
    assert 0 <= ratio.score <= 100 and found.steps[0].status in (FIRED, PARTIAL, NOT_FIRED) and found.note.stand
    assert found.line == f"{ratio.score} of 100" and ratio.before == 50 and found.fresh == "Last report: 50 of 100"
    assert all(1 <= n <= 5 for n in (*ratio.cell, *ratio.needed)) and ratio.cell[0] >= ratio.needed[0]
    assert ratio.memory > 0 and ratio.model and ratio.context > 0 and ratio.sales > 0 and ratio.quarter and ratio.ahead


def test_the_alarm_and_the_phase_are_replayed_from_the_last_session():
    before = world.before()
    before.carry.alarm["through"] = before.carry.phase["through"] = (WEEK.after - timedelta(days=2)).isoformat()
    out = judge(before=before)
    assert [d["day"] for d in out.alarm_days] == [D(f"2027-01-0{n}") for n in (4, 5, 6, 7, 8)]
    assert out.alarm["through"] == out.phase["through"] == "2027-01-08"
