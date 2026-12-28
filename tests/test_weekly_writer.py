"""The writer: gets finished facts, gives sentences, and cannot move a status, a date or a chance too far."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import check, store, writer
from src.weekly.model import FIRED, PARTIAL, Move, allowed_chances
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.fixture
def december():
    return store.load(SAMPLES / "2026-12-25.json")[0]


@pytest.fixture
def july():
    return store.load(SAMPLES / "2026-07-31.json")[0]


def test_the_material_holds_everything_that_is_settled(july):
    given = writer.material(july, {"t2_eps_revisions": writer.Note("Cuts pile up.", "Four brokers.")}, "Calm.")
    for line in ("PERIOD: Fri 24 Jul (last report) to Fri 31 Jul 2026.", "Tape alarm: 3 · SELL, last report 0 · Clear",
                 "Why the alarm changed: ", "- t2_eps_revisions | Profit estimates cut (EPS revisions) |", "Cuts pile up. | Four brokers.",
                 "RULES OF THE SIGNALS MARKED “card”", "Days of 4% or more:", "ANALYST MOVES", "Price targets changed: ",
                 "NEXT STEPS OF THE RULES", "THE LAST REPORT SAID (known to the reader, not news)\nCalm."):
        assert line in given, line
    assert given.count(" | card\n") == len(july.carded) and given.count(" | short\n") == 26 - len(july.carded) > 0
    assert "- HBM demand vs efficiency gains: Memory for 1M tokens (R1 to R5) against" in given
    assert "- Profit estimates cut (EPS revisions): Fires when: Analyst cuts of one stock add up to more than 15" in given
    limits = allowed_chances({s.case: s.chance_before for s in july.scenarios}, july.moves, 3)
    for case, (low, high) in limits.items():
        assert low < high and f"| {low}% to {high}% |" in given


def test_the_writer_knows_the_limits_of_the_check():
    assert f"one paragraph of 5 to {check.SUMMARY} sentences and at most {check.SUMMARY_WORDS} words" in writer.RULES


def test_the_writer_sees_which_changes_are_only_watched(december):
    move = lambda signal_id: Move(signal_id, FIRED, PARTIAL, december.period.end, "R", "E")
    given = writer.material(replace(december, moves=[move("t1_competitor_dynamics"), move("t2_ltas_signed")]), {})
    changed = given.split("SIGNALS THAT CHANGED\n")[1].split("\n\n")[0].splitlines()
    assert ["(watched, not counted) |" in line for line in changed] == [True, False]
    assert "Of a signal that is \"watched, not counted\" say that the indicator changed" in writer.RULES


def test_a_calm_week_leaves_the_chances_alone(december):
    given = writer.material(december, {})
    assert "SIGNALS THAT CHANGED\nNone." in given and "| 21% to 21% |" in given and "| 29% to 29% |" in given
    assert "already passed" in given            # the bull case is above the present price


def answer(**changes):
    raw = {"headline": "H.", "changed": [{"text": "A.", "news": [2, 2, 1]}], "matters": [], "same": [],
           "moves": [{"signal": "t1_spot_decline", "text": "M.", "news": []}],
           "cards": [{"signal": "t1_spot_decline", "stand": {"text": "S.", "news": []}, "week": {"text": "", "news": []}}],
           "chances": {"base": 50, "bull": 21, "bear": 29}, "chance_reason": "R.",
           "windows": {}, "themes": [{"title": "T", "items": [{"text": "I.", "news": [1]}]}], "analysts": "", "next": []}
    return json.dumps({**raw, **changes})


def test_the_answer_becomes_words():
    got = writer.read(answer())
    assert got.words.changed[0].news == [2, 1] and got.words.moves["t1_spot_decline"].text == "M."
    assert got.words.cards["t1_spot_decline"].week.text == "" and got.words.themes[0].items[0].text == "I."
    cut = writer.read(answer()[:-60])                    # cut off at the end: the rest is still used
    assert cut.words.headline == "H." and cut.words.changed
    for nonsense in ("Sorry, no.", "[]", '{"headline": ""}'):
        with pytest.raises(ValueError):
            writer.read(nonsense)


def test_chances_and_windows_stay_within_the_rules(december):
    old = {s.case: (s.chance, s.window) for s in december.scenarios}
    notes = writer.settle(december, writer.read(answer(
        chances={"base": 30, "bull": 10, "bear": 60}, windows={"base": {"first": "Q1 2028", "last": "Q2 2028"}})))
    assert {s.case: (s.chance, s.window) for s in december.scenarios} == old and len(notes) == 3


@pytest.mark.parametrize("new, changed, fine", [
    (("Q4 2027", "Q1 2028"), True, True), (("Q4 2027", "Q1 2028"), False, False),
    (("Q2 2028", "Q3 2028"), True, False), (("Q4 2027", "Q2 2027"), True, False), (("soon", "later"), True, False)])
def test_a_window_moves_at_most_two_quarters_and_only_with_a_signal(new, changed, fine):
    assert writer._window_allowed(("Q3 2027", "Q4 2027"), new, changed, D("2027-01-08")) is fine


def test_a_window_that_has_passed_may_always_move():
    assert writer._window_allowed(("Q1 2026", "Q2 2026"), ("Q3 2027", "Q4 2027"), False, D("2027-01-08"))


# ------------------------------------------------------------ the second try

def writing(monkeypatch, tmp_path, *answers):
    """Has the made-up week written; the writer gives these answers one after the other."""
    left = list(answers)

    def told(text):
        change = left.pop(0)
        return change if isinstance(change, str) else {**world.written(text), **change}
    ai = world.AI(report=told)
    page, words = world.finished(tmp_path, monkeypatch, ai)
    return page, words, [t for kind, t in ai.asked if kind == "report"]


def test_a_wrong_sentence_is_sent_back_once(monkeypatch, tmp_path):
    page, words, asked = writing(monkeypatch, tmp_path, {"headline": "SK Hynix fell 77% today."}, {})
    assert words.headline == "Memory prices fell a little further." and len(asked) == 2
    assert "A first version failed these checks" in asked[1] and "figure that was not in the material: 77" in asked[1]
    assert not any("Text check" in line for line in page.health)


def test_what_is_still_wrong_is_left_out_and_said(monkeypatch, tmp_path):
    bad = {"headline": "SK Hynix fell 77%.", "analysts": "Targets fell overnight."}
    page, words, asked = writing(monkeypatch, tmp_path, bad, bad)
    assert len(asked) == 2 and words.headline == "No signal changed this week." and words.analysts == ""
    assert "Text check: 2 sentences did not fit the figures and were left out." in page.health


def test_the_better_of_two_answers_is_used(monkeypatch, tmp_path):
    bad = {"headline": "SK Hynix fell 77%.", "analysts": "Targets fell overnight."}
    _, words, _ = writing(monkeypatch, tmp_path, {"analysts": "Targets fell overnight."}, bad)
    assert words.headline == "Memory prices fell a little further."


def test_an_answer_that_is_no_report_is_asked_again(monkeypatch, tmp_path):
    _, words, asked = writing(monkeypatch, tmp_path, "I cannot do that.", {})
    assert words.headline and "Answer with the complete JSON" in asked[1]
    with pytest.raises(RuntimeError, match="no usable text"):
        writing(monkeypatch, tmp_path / "again", "No.", "No.")


def test_without_a_summary_there_is_no_report(monkeypatch, tmp_path):
    bad = {k: [{"text": "Prices fell 77%.", "news": []}] for k in ("changed", "matters")}
    with pytest.raises(RuntimeError, match="nothing is left"):
        writing(monkeypatch, tmp_path, bad, bad)


def test_the_writer_cannot_change_a_status(monkeypatch, tmp_path):
    """It answers with a status of its own: neither the report nor the page takes it over."""
    def told(text):
        plain = world.written(text)
        plain["cards"][0]["stand"]["text"] = "It has fired."
        plain["moves"] = [{"signal": "t1_lead_times", "text": "It is fully fired.", "news": []}]
        return plain
    page, words = world.finished(tmp_path, monkeypatch, world.AI(report=told))
    assert page.signal("t1_lead_times").status == "Not fired" and not page.last_moves
    assert "t1_lead_times" not in words.moves


def test_a_change_is_told_with_its_reason(monkeypatch, tmp_path):
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    page, words = world.finished(tmp_path, monkeypatch, ai)
    move, = page.last_moves
    assert (move.id, move.before, move.after, move.day) == ("t4_capex_slashed", PARTIAL, FIRED, D("2027-01-07"))
    given = [t for kind, t in ai.asked if kind == "report"][0]
    assert f"Micron stops a second plant. | decided by news {move.news[0]}" in given
    assert words.moves["t4_capex_slashed"].text == "The news of the week decided this."
