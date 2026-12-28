"""The questions about single signals: a status moves only on evidence that two readings agree on."""
from types import SimpleNamespace as NS

import pytest

import weekly_world as world
from src.weekly import ask
from src.weekly.ask import ASKED, decide
from src.weekly.cost import Meter
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from src.weekly.stories import Story
from weekly_world import D, WEEK

ITEMS = [Story("Samsung idles a DRAM line", "Reuters", "https://a.com/1", D("2027-01-05")),
         Story("Samsung phone unit cuts jobs", "Yonhap", "https://a.com/2", D("2027-01-06"))]


def reading(status, deciding=1, change="Something ended.", why=()):
    return {"fired_status": status, "deciding": deciding, "evidence_for_change_vs_yesterday": change,
            "fired_status_evidence": list(why), "consensus_direction": "", "evidence_sources": []}


@pytest.mark.parametrize("prior, readings, expected", [
    (NOT_FIRED, [reading(NOT_FIRED)], NOT_FIRED),
    (NOT_FIRED, [reading(FIRED)], NOT_FIRED),                                               # one reading
    (NOT_FIRED, [reading(FIRED), reading(NOT_FIRED)], NOT_FIRED),                           # the second disagrees
    (NOT_FIRED, [reading(FIRED), reading(FIRED)], FIRED),
    (NOT_FIRED, [reading(FIRED), reading(PARTIAL)], PARTIAL),                               # the smaller step
    (NOT_FIRED, [reading(FIRED, 0), reading(FIRED, 0)], NOT_FIRED),                         # nothing decided it
    (NOT_FIRED, [reading(FIRED, 9), reading(FIRED, 9)], NOT_FIRED),                         # no such item
    (PARTIAL, [reading(NOT_FIRED), reading(FIRED)], PARTIAL),                               # opposite ways
    (FIRED, [reading(PARTIAL), reading(PARTIAL)], FIRED),                                   # no reversal named
    (FIRED, [reading(PARTIAL, 1, "REVERSAL: Buyers are back."), reading(PARTIAL)], PARTIAL),
])
def test_when_a_status_moves(prior, readings, expected):
    out = decide("t4_capex_slashed", prior, readings, ITEMS)
    assert out.status == expected
    if expected != prior:
        assert out.decided_by is ITEMS[0]
        assert out.reversal == ("Buyers are back." if prior == FIRED else "")
        assert "REVERSAL" not in out.change


def test_a_signal_that_stays_on_cannot_step_back():
    back = reading(PARTIAL, 1, "REVERSAL: Spending slows.")
    assert decide("t2_capex_parabolic", FIRED, [back, back], ITEMS).status == FIRED


def test_layoffs_count_only_in_memory_operations():
    """F24: the daily's gate searches a text that always contains its own search words."""
    phones = reading(FIRED, 2, "Samsung cuts 2,000 jobs in its phone unit.")
    out = decide("t4_layoffs", NOT_FIRED, [phones, phones], ITEMS)
    assert out.status == NOT_FIRED and out.reasons == ["The reported cuts are not in memory operations"]
    line = reading(FIRED, 1, "Samsung stops a line in Pyeongtaek.")
    assert decide("t4_layoffs", NOT_FIRED, [line, line], ITEMS).status == FIRED


# -------------------------------------------------------------- the questions

def test_the_question_shows_numbered_dated_evidence_and_the_last_status():
    indicator = next(i for i in ASKED if i.id == "t2_ltas_signed")
    text = ask.question(indicator, FIRED, None, ITEMS)
    assert "[1] 2027-01-05 | Reuters | Samsung idles a DRAM line" in text
    assert "PRIOR STATUS (last report): Fired" in text
    rules = ask._request("x", text, WEEK)["params"]["system"]
    assert "Fri 1 Jan 2027" in rules and "Fri 8 Jan 2027" in rules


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


def test_only_new_evidence_is_asked_about_and_only_changes_twice():
    ai = world.AI(opinions={"t4_guidance_cuts": {"fired_status": PARTIAL, "deciding": 1}})
    stories = [Story("Micron warns", "Reuters", "u", D("2027-01-05"), signals=["t4_guidance_cuts", "t2_ltas_signed"])]
    meter = Meter(ai, sleep=lambda s: None)
    out = ask.ask(stories, world.before().statuses, {}, WEEK, meter)
    assert sorted(ai.kinds()) == ["signal"] * 3             # two signals, one of them read twice
    assert out["t4_guidance_cuts"].status == PARTIAL and out["t2_ltas_signed"].asked
    assert len(out) == len(ASKED) == 18 and not out["t4_layoffs"].asked
    assert 0 < meter.total < 0.01


def test_an_answer_that_was_cut_off_is_repaired_and_nonsense_stops_the_run():
    said = lambda text: NS(content=[NS(type="text", text=text)])
    assert ask._read(said('{"fired_status": "Fired", "deciding": 1, "fired_status_evidence": ["a'))["fired_status"] == FIRED
    with pytest.raises(ValueError):
        ask._read(said("I cannot answer."))
