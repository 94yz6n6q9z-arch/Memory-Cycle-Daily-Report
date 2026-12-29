"""The questions about single signals: a status moves only if a second, stricter check can prove it word for word."""
from types import SimpleNamespace as NS

import pytest

import weekly_world as world
from src.state import EvidenceEntry, IndicatorEvidence
from src.weekly import ask
from src.weekly.ask import ASKED, decide
from src.weekly.catalog import CATALOG
from src.weekly.cost import Meter
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from src.weekly.stories import Story
from weekly_world import D, WEEK

ITEMS = [Story("Samsung idles a DRAM line", "Reuters", "https://a.com/1", D("2027-01-05")),
         Story("Samsung phone unit cuts jobs", "Yonhap", "https://a.com/2", D("2027-01-06")),
         Story("Micron: earnings call", "Yahoo Finance", "https://a.com/3", D("2027-01-07"),
               facts='{"key_quotes": ["We cut spending\\nby 25 percent, starting now."]}')]


def reading(status, change="REVERSAL: Something ended."):
    return {"fired_status": status, "deciding": 1, "evidence_for_change_vs_yesterday": change,
            "fired_status_evidence": [], "consensus_direction": "", "evidence_sources": []}


def check(status, item=1, quote="idles a DRAM line", reason="Samsung stopped a line on 5 January.", second=0, other=""):
    return {"status": status, "item": item, "quote": quote, "reason": reason, "second": second, "second_quote": other}


@pytest.mark.parametrize("prior, proposed, checked, expected", [
    (NOT_FIRED, FIRED, check(FIRED), FIRED),
    (FIRED, NOT_FIRED, check(NOT_FIRED), NOT_FIRED),
    (NOT_FIRED, FIRED, check(PARTIAL), PARTIAL),                                    # the smaller step
    (FIRED, PARTIAL, check(NOT_FIRED), PARTIAL),
    (NOT_FIRED, FIRED, check(NOT_FIRED, 0, ""), NOT_FIRED),                         # the check sees no change
    (PARTIAL, NOT_FIRED, check(FIRED), PARTIAL),                                    # opposite ways
    (NOT_FIRED, FIRED, check(FIRED, 0), NOT_FIRED),                                 # no item proves it
    (NOT_FIRED, FIRED, check(FIRED, 9), NOT_FIRED),                                 # no such item
    (NOT_FIRED, FIRED, check(FIRED, 2), NOT_FIRED),                                 # another item says it
    (NOT_FIRED, FIRED, check(FIRED, 1, "idles two DRAM lines"), NOT_FIRED),         # nobody says it
    (NOT_FIRED, FIRED, check(FIRED, 1, "DRAM line"), NOT_FIRED),                    # too short to prove a thing
])
def test_a_status_moves_only_if_the_check_can_prove_it(prior, proposed, checked, expected):
    out = decide("t4_capex_slashed", prior, reading(proposed), checked, ITEMS)
    assert out.status == expected
    if expected != prior:
        assert out.decided_by is ITEMS[0] and out.change == checked["reason"] and not out.held
        assert out.reversal == (checked["reason"] if prior == FIRED else "")
    else:
        assert out.held and out.decided_by is None and not out.change


TOLD = [Story("Micron Cuts Its Outlook After a Record Quarter", "BigGo Finance", "https://a.com/1", D("2026-12-22")),
        Story("Micron forecast cut clouds record", "finance.biggo.com", "https://a.com/2", D("2026-12-22")),
        Story("Micron stock falls as it lowers its outlook", "Benzinga", "https://a.com/3", D("2026-12-22")),
        Story("Micron lowers its outlook for the second quarter", "Bloomberg.com", "https://a.com/4", D("2026-12-22")),
        Story("Micron: results, without the text of the call", "Yahoo Finance", "https://a.com/5", D("2026-12-22"),
              facts='{"key_metrics": {"outlook": "revenue of $50 billion, lowered from $61 billion"}}')]


@pytest.mark.parametrize("item, quote, second, other, expected", [
    (1, "Micron cuts its outlook", 0, "", NOT_FIRED),                                       # one website says so
    (1, "Micron cuts its outlook", 2, "Micron forecast cut", NOT_FIRED),                    # the same one under another name
    (1, "Micron cuts its outlook", 1, "Micron cuts its outlook", NOT_FIRED),
    (1, "Micron cuts its outlook", 3, "Micron cuts its outlook", NOT_FIRED),                # the second does not say it so
    (1, "Micron cuts its outlook", 9, "lowers its outlook", NOT_FIRED),
    (1, "Micron cuts its outlook", 3, "it lowers its outlook", FIRED),                      # two of them do
    (4, "Micron lowers its outlook", 0, "", FIRED),                                         # a news agency
    (5, "lowered from $61 billion", 0, "", FIRED),                                          # the document itself
])
def test_what_one_website_says_changes_no_status(item, quote, second, other, expected):
    """29 December 2026: JournalArta alone had a forecast cut by Micron, and there was none. The page opened with it."""
    out = decide("t4_guidance_cuts", NOT_FIRED, reading(FIRED), check(FIRED, item, quote, second=second, other=other), TOLD)
    assert out.status == expected and out.doubt is (TOLD[0] if expected == NOT_FIRED else None)
    assert expected == FIRED or "only one website reports" in out.held and "outlook" not in out.held     # not even as a rumour


def test_a_step_back_needs_a_cited_reversal():
    back = check(PARTIAL)
    assert decide("t4_capex_slashed", FIRED, reading(PARTIAL, "Buyers are calmer."), back, ITEMS).status == FIRED
    assert decide("t4_capex_slashed", FIRED, reading(PARTIAL), back, ITEMS).status == PARTIAL


def test_a_signal_that_stays_on_cannot_step_back():
    assert decide("t2_capex_parabolic", FIRED, reading(PARTIAL), check(PARTIAL), ITEMS).status == FIRED


def test_a_quote_may_differ_in_punctuation_only():
    call = ITEMS[2]
    assert ask.stated(call, "“We cut spending by 25 percent” … starting now")
    assert not ask.stated(call, "We cut spending by 20 percent")
    assert not ask.stated(call, "starting now … We raise spending")
    assert not ask.stated(call, "") and not ask.stated(call, "…")
    assert not ask.stated(ITEMS[0], "am idles a DRAM line")                         # whole words only


def test_layoffs_count_only_in_memory_operations():
    """F24: the daily's gate searches a text that always contains its own search words."""
    out = decide("t4_layoffs", NOT_FIRED, reading(FIRED, "Samsung cuts 2,000 jobs in its phone unit."),
                 check(FIRED, 2, "phone unit cuts jobs", "Samsung cuts jobs in phones."), ITEMS)
    assert out.status == NOT_FIRED and out.held == "The reported cuts are not in memory operations."
    line = reading(FIRED, "Samsung stops a line in Pyeongtaek.")
    assert decide("t4_layoffs", NOT_FIRED, line, check(FIRED), ITEMS).status == FIRED


# -------------------------------------------------------------- the questions

def test_the_question_shows_numbered_dated_evidence_and_the_last_status():
    indicator = next(i for i in ASKED if i.id == "t2_ltas_signed")
    text = ask.question(indicator, FIRED, None, ITEMS)
    assert "[1] 2027-01-05 | Reuters | Samsung idles a DRAM line" in text
    assert "PRIOR STATUS (last report): Fired" in text
    rules = ask._request("x", text, WEEK)["params"]["system"]
    assert "Fri 1 Jan 2027" in rules and "Fri 8 Jan 2027" in rules
    late = ask._request("x", text, WEEK, D("2027-01-11"))["params"]["system"]       # collected on the Monday after
    assert "Fri 1 Jan 2027 TO Mon 11 Jan 2027" in late


def test_the_check_sees_the_rule_the_file_and_the_reasons():
    indicator = next(i for i in ASKED if i.id == "t4_capex_slashed")
    text = ask.proposal(indicator, FIRED, None, ITEMS, reading(NOT_FIRED, "REVERSAL: The line runs again."))
    part = lambda name: text.split(f"<{name}>\n")[1].split(f"\n</{name}>")[0]
    assert part("signal").startswith("CapEx slashed (id t4_capex_slashed): ")
    assert part("signal").endswith("Off when: " + CATALOG["t4_capex_slashed"].ends)
    assert part("on_file") == "Last status: Fired\n(nothing on file)"
    # What a source says must not look like a claim of the first reader: the check once refused a Reuters report as one.
    assert "[1] 2027-01-05 | Reuters | Samsung idles a DRAM line" in part("evidence") and "runs again" not in part("evidence")
    assert part("first_reader") == ('Proposes "Not fired" instead of "Fired", resting on item 1:\n'
                                    "REVERSAL: The line runs again.")
    assert not ask.ASIDE.search(text)


def test_a_revised_forecast_does_not_read_like_a_range():
    indicator = next(i for i in ASKED if i.id == "t1_demand_destruction")
    on_file = IndicatorEvidence(indicator.id, FIRED, "2026-04-15", "2026-04-15", [EvidenceEntry(
        "2026-04-15", "forecast", "IDC PC shipments revised -2.4% to -11.3% for 2026; phones revised down", "IDC", "live", "")])
    text = ask.question(indicator, FIRED, on_file, [])
    assert "IDC PC shipments revised from -2.4% to -11.3% for 2026; phones revised down" in text


def test_both_questions_know_what_the_last_report_said():
    """In the tenth preview the check called IDC's forecast of April “unrevised”, four weeks after IDC had lowered it."""
    indicator = next(i for i in ASKED if i.id == "t1_demand_destruction")
    on_file = IndicatorEvidence(indicator.id, FIRED, "2026-04-15", "2026-04-15", [EvidenceEntry(
        "2026-04-15", "forecast", "IDC PC shipments revised -2.4% to -11.3% for 2026", "IDC", "live", "")])
    last = "IDC forecasts PC shipments −13.9% in 2026."
    first = ask.question(indicator, FIRED, on_file, ITEMS, last)
    check = ask.proposal(indicator, FIRED, on_file, ITEMS, reading(PARTIAL, "x"), last)
    for text in (first, check):
        assert text.index("-11.3%") < text.index(f"Newest, from the last report: {last}")
    assert "from the last report:" not in ask.question(indicator, FIRED, on_file, ITEMS)
    assert "may have been revised since" in ask.WEEKLY and "may have been revised since" in ask.CHECK


def test_only_the_document_a_change_rests_on_is_shown_at_length():
    calls = [Story(f"Call {n}", "S", "u", D("2027-01-05"), facts=str(n) * 9000) for n in (1, 2)]
    long, short = ask._listed(calls, [1]).split("\n")
    assert long.count("1") > ask.FACTS > ask.BRIEFLY == short.count("2" * ask.BRIEFLY) * ask.BRIEFLY
    assert all(len(line) > ask.FACTS for line in ask._listed(calls).split("\n"))
    assert all(len(line) < 2 * ask.BRIEFLY for line in ask._listed(calls, [0]).split("\n"))


def test_no_question_names_who_decided_a_rule():
    note = "Counts first prints only (v3.44.0, Someone Jul-31: 'no echoes'). Fired (per Someone 2026-05-22) at the peak."
    assert ask.ASIDE.sub("", note) == "Counts first prints only. Fired at the peak."
    for indicator in ASKED:
        text = ask.question(indicator, FIRED, None, [])
        assert not ask.ASIDE.search(text)


def test_evidence_is_what_was_linked_or_uses_the_signals_own_words():
    indicator = next(i for i in ASKED if i.id == "t4_layoffs")
    phrase = indicator.trigger_patterns[0]
    linked = Story("One", "S", "u", D("2027-01-05"), signals=["t4_layoffs"], score=3)
    worded = Story(f"Two: {phrase}", "S", "u", D("2027-01-04"))
    other = Story("Three", "S", "u", D("2027-01-04"))
    call = Story("Call", "S", "u", D("2027-01-03"), facts="{}", signals=["t4_layoffs"])
    assert ask.evidence(indicator, [linked, other, worded, call]) == [call, worded, linked]
    many = [Story(f"n{n}", "S", "u", D("2027-01-05"), signals=["t4_layoffs"], score=n % 11) for n in range(60)]
    kept = ask.evidence(indicator, many)
    assert len(kept) == ask.ARTICLES and min(s.score for s in kept) >= 3


WARNING = [Story("Micron warns on profit", "Reuters", "u", D("2027-01-05"),
                 signals=["t4_guidance_cuts", "t2_ltas_signed"])]
WARNS = {"t4_guidance_cuts": {"fired_status": PARTIAL, "deciding": 1,
                              "evidence_for_change_vs_yesterday": "Micron lowers its outlook."}}


def test_only_new_evidence_is_asked_about_and_only_changes_are_checked():
    ai = world.AI(opinions=WARNS)
    meter = Meter(ai, sleep=lambda s: None)
    out = ask.ask(WARNING, world.before().statuses, {}, WEEK, meter)
    assert ai.kinds() == ["signal", "signal", "check"]
    assert out["t4_guidance_cuts"].status == PARTIAL and out["t2_ltas_signed"].asked
    assert out["t4_guidance_cuts"].change == "Micron lowers its outlook."
    assert len(out) == len(ASKED) == 17 and not out["t4_layoffs"].asked
    assert 0 < meter.total < 0.02


@pytest.mark.parametrize("answer", [{"status": NOT_FIRED, "item": 0, "quote": ""}, {"status": "Maybe"}])
def test_a_check_that_disagrees_or_says_nothing_leaves_the_status(answer):
    ai = world.AI(opinions=WARNS, checks={"t4_guidance_cuts": answer})
    out = ask.ask(WARNING, world.before().statuses, {}, WEEK, Meter(ai, sleep=lambda s: None))["t4_guidance_cuts"]
    assert out.status == NOT_FIRED and out.held


def test_a_reason_with_a_figure_from_nowhere_is_left_out():
    """The next reports repeat an assessment until there is news on the signal."""
    said = {"consensus_direction": "Micron warns.", "fired_status_evidence": [
        "Profit falls 31.5%.", "Evidence [1] (01-05): Micron warns on profit"]}
    out = ask.ask(WARNING, world.before().statuses, {}, WEEK,
                  Meter(world.AI(opinions={"t4_guidance_cuts": said}), sleep=lambda s: None))["t4_guidance_cuts"]
    assert out.summary == "Micron warns." and out.reasons == ["Micron warns on profit"] and out.rests == WARNING


SOURCES = [Story("Plans for 2027 rise to $1.7 trillion", "Reuters", "u1", D("2027-01-05")),
           Story("Samsung and SK Hynix extend supply contracts to seven years", "BigGo", "u2", D("2027-01-06")),
           Story("Micron: earnings call", "Yahoo", "u3", D("2027-01-07"), facts='{"beat": "3.7%"}')]


@pytest.mark.parametrize("text, found", [
    ("Evidence [1] (01-05): plans rise.", [0]), ("Plans rise (items 1, 3).", [0, 2]), ("Plans rise [2, 9].", [1]),
    ("Banks see plans of $1.7 trillion.", [0]), ("Plans of $1.7 trillion [2].", [0]),        # the figure says more than the number
    ("Micron beat by 3.7%.", [2]), ("SK Hynix and Samsung extend their supply contracts.", [1]),
    ("No inventory data.", []), ("Samsung extends its line.", []), ("Banks see 9.9%.", []), ("", [])])
def test_a_sentence_is_traced_back_to_its_article(text, found):
    assert ask.sources_of(text, SOURCES) == [SOURCES[n] for n in found]


def test_the_numbers_of_the_items_do_not_reach_the_page():
    plain = lambda text: ask.NUMBERED.sub("", text).strip(" :")
    assert plain("Evidence [14] (12-22): Three makers build.") == "Three makers build."
    assert plain("Micron is sold out (items 1, 2, 5), SK Hynix as well [7, 8].") == "Micron is sold out, SK Hynix as well."
    assert plain("Spot fell (3 weeks in a row).") == "Spot fell (3 weeks in a row)."


def test_what_is_known_already_goes_with_new_evidence_but_is_none():
    known = Story("Micron earned 3.7% more than expected", "Finnhub", "", D("2026-12-17"), standing=True,
                  signals=["t4_guidance_cuts", "t3_eps_miss_guidance"])
    ai = world.AI()
    out = ask.ask([*WARNING, known], world.before().statuses, {}, WEEK, Meter(ai, sleep=lambda s: None))
    asked = {text.split("\n")[0]: text for _, text in ai.asked}
    assert len(asked) == 2 and not out["t3_eps_miss_guidance"].asked
    assert any("t4_guidance_cuts" in name and "Micron earned 3.7%" in text for name, text in asked.items())


def test_an_answer_that_was_cut_off_is_repaired_and_nonsense_stops_the_run():
    said = lambda text: NS(content=[NS(type="text", text=text)])
    assert ask._read(said('{"fired_status": "Fired", "deciding": 1, "fired_status_evidence": ["a'))["fired_status"] == FIRED
    with pytest.raises(ValueError):
        ask._read(said("I cannot answer."))
