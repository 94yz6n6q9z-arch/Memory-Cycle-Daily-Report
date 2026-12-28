"""The writer: gets finished facts, gives short sentences, and cannot move a status or a date."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import check, store, writer
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, RIVALS
from src.weekly.model import FIRED, PARTIAL, Move
from src.weekly.words import Said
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
                 "Why the alarm changed: ", "Phase 5 begins when 2 Tier 3 signals", "- t2_eps_revisions | EPS revision flip |",
                 "Cuts pile up. | Four brokers. | Analysts turn: their cuts of one stock add up to more than 15 points in 30 days |",
                 "Days of 4% or more:", "ANALYST MOVES", "Price targets changed: SK Hynix 8 cut, 2 raised", "COMING EVENTS",
                 "THE LAST REPORT SAID (known to the reader, not news)\nCalm."):
        assert line in given, line
    rows = given.split("ALL SIGNALS (")[1].split("\n\n")[0].splitlines()[1:]
    assert [row.split(" | ")[0] for row in rows] == [f"- {s.id}" for s in july.signals] and len(rows) == 25
    assert all(CATALOG[s.id].fires in row and CATALOG[s.id].ends in row for s, row in zip(july.signals, rows))
    assert [row.rpartition(" | ")[2] for row in rows] == [
        " + ".join(writer.wanted(july, s)) or "nothing" for s in july.signals]
    pe = next(s for s in july.signals if s.id == "t2_pe_compressed")
    assert f"| {pe.reading}. {pe.fresh} |" in next(row for row in rows if pe.id in row)     # what the reader sees beside it


def test_the_cases_and_the_listing_are_not_mentioned(december):
    given = writer.material(december, {}) + writer.RULES
    for word in ("SCENARIO", "scenario", "bear case", "bull case", "base case", "chance", "US listing", "ADR"):
        assert word not in given, word


def test_the_writer_is_asked_only_for_what_no_figure_says(december):
    """Where a signal stands: its figure, else the last sentence as long as nothing is new, else a new one."""
    calm = replace(december, signals=[replace(s, stand="" if s.reading else "So it was.") for s in december.signals])
    for s in calm.signals:
        wanted, news = writer.wanted(calm, s), calm.news_on(s)
        if s.id in DEEP:
            assert wanted == ["card"]
        else:
            assert wanted == ["stand"] * (news and not s.reading and s.id not in BY_CODE) + ["line"] * news, s.id
    kinds = {tuple(writer.wanted(calm, s)) for s in calm.signals}
    assert kinds == {(), ("card",), ("line",), ("stand", "line")}
    first = [s for s in december.signals if not s.reading and not s.stand and s.id not in {*BY_CODE, *DEEP}]
    assert first and all("stand" in writer.wanted(december, s) for s in first)        # nothing known yet: always asked


def test_the_writer_is_told_less_than_the_check_allows():
    """A few words too many are not worth a second question."""
    told = {"headline": 20, "points": 28, "next": 30, "moves": 35, "stands": 20, "lines": 16, "cards": 30, "news": 20}
    parts = writer.RULES.split("The parts\n")[1]
    assert set(told) == set(check.LIMITS)
    for place, most in told.items():
        assert f"at most {most} words" in parts and most < check.LIMITS[place] <= most * 1.35, place
    assert f"points: 2 to {check.POINTS} entries" in parts and f"news: at most {check.NEWS} entries" in parts


def test_the_writer_sees_which_changes_are_only_watched(december):
    move = lambda signal_id: Move(signal_id, FIRED, PARTIAL, december.period.end, "R", "E")
    given = writer.material(replace(december, moves=[move(RIVALS), move("t2_ltas_signed")]), {})
    changed = given.split("SIGNALS THAT CHANGED\n")[1].split("\n\n")[0].splitlines()
    assert ["(watched, not counted) |" in line for line in changed] == [True, False]
    assert "Of a signal that is \"watched, not counted\" say that the indicator changed" in writer.RULES


def test_a_calm_week_has_no_changes(december):
    assert "SIGNALS THAT CHANGED\nNone.\n\n" in writer.material(replace(december, moves=[]), {})


def answer(**changes):
    raw = {"headline": "H.", "points": [{"text": "Spot: A.", "news": [2, 2, 1]}], "next": {"text": "N.", "news": []},
           "moves": [{"signal": "t1_spot_decline", "text": "M.", "news": []}],
           "stands": [{"signal": "t4_layoffs", "text": "No job cuts."}],
           "lines": [{"signal": "t1_spot_decline", "text": "S.", "news": [3]}, {"signal": "t4_layoffs", "text": "", "news": []}],
           "news": [{"text": "I.", "news": [1]}, {"text": " ", "news": []}]}
    return json.dumps({**raw, **changes})


def test_the_answer_becomes_words():
    got = writer.read(answer())
    assert got.points[0].news == [2, 1] and got.moves["t1_spot_decline"].text == "M." and got.next.text == "N."
    assert got.lines["t1_spot_decline"].news == [3] and got.lines["t4_layoffs"].text == "" and [s.text for s in got.news] == ["I."]
    assert got.stands["t4_layoffs"] == Said("No job cuts.")
    cut = writer.read(answer()[:-60])                    # cut off at the end: the rest is still used
    assert cut.headline == "H." and cut.points
    for nonsense in ("Sorry, no.", "[]", '{"headline": ""}'):
        with pytest.raises(ValueError):
            writer.read(nonsense)


def test_the_question_names_every_text_the_page_needs(december, july):
    """The form lets only these signals through. The check finds one that was forgotten."""
    for report in (december, july):
        question = writer.request(report, "x")
        form, asked = question["output_config"]["format"]["schema"], question["messages"][0]["content"]
        assert form == writer.schema(report) and form["required"] == list(json.loads(answer()))
        for part, ids in (("moves", [m.id for m in report.last_moves]),
                          ("stands", [s.id for s in report.signals if "stand" in writer.wanted(report, s)]),
                          ("lines", [s.id for s in report.signals if {"line", "card"} & set(writer.wanted(report, s))])):
            assert ids and form["properties"][part]["items"]["properties"]["signal"]["enum"] == ids
            assert f"\n- {part}: {', '.join(ids)}" in asked
    calm = replace(december, moves=[])
    assert "moves" not in writer.schema(calm)["properties"] and writer.read('{"headline": "H."}').moves == {}
    assert "\n- moves: none\n" in writer.request(calm, "x")["messages"][0]["content"]


def test_the_form_of_the_answer_does_not_grow_with_the_news(december):
    """The third preview failed on this: the service refuses a form it finds too large."""
    parts = lambda form: json.dumps(form).count('"type"')
    news = [replace(december.news[0], number=n, signals=[s.id]) for n, s in enumerate(december.signals, 1)]
    busy = replace(december, news=news, moves=[Move(s.id, FIRED, PARTIAL, december.period.end, "R", "E")
                                               for s in december.signals])
    assert len(writer.per_signal(busy)["lines"]) == len(december.signals) > len(writer.per_signal(december)["lines"])
    assert parts(writer.schema(busy)) == parts(writer.schema(december)) == 32


def test_a_late_report_says_until_when_its_news_go(december):
    news = [replace(december.news[0], day=D("2026-12-28"))]
    assert "The news go on until Mon 28 Dec. All of them belong" in writer.material(replace(december, news=news), {})
    news = [replace(december.news[0], day=D("2026-12-24"))]
    assert "The news go on" not in writer.material(replace(december, news=news), {})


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


BAD_NEXT = {"next": {"text": "Targets fell overnight.", "news": []}}


def test_a_wrong_sentence_is_sent_back_once(monkeypatch, tmp_path):
    page, words, asked = writing(monkeypatch, tmp_path, {"headline": "SK Hynix fell 77% today."}, {})
    assert words.headline == "Memory prices fell a little further." and len(asked) == 2
    assert "A first version failed these checks" in asked[1] and "figure that was not in the material: 77" in asked[1]
    assert not any("Text check" in line for line in page.health)


def test_what_is_still_wrong_is_left_out_and_said(monkeypatch, tmp_path):
    bad = {"headline": "SK Hynix fell 77%.", **BAD_NEXT}
    page, words, asked = writing(monkeypatch, tmp_path, bad, bad)
    assert len(asked) == 2 and words.headline == "No signal changed this week." and words.next.text == ""
    assert "Text check: 2 sentences did not fit the figures and were left out." in page.health


def test_the_better_of_two_answers_is_used(monkeypatch, tmp_path):
    bad = {"headline": "SK Hynix fell 77%."}
    _, words, asked = writing(monkeypatch, tmp_path, bad, {**bad, **BAD_NEXT})
    assert len(asked) == 2 and words.headline == "No signal changed this week." and words.next.text


def test_a_fault_further_down_is_not_worth_a_second_answer(monkeypatch, tmp_path):
    page, words, asked = writing(monkeypatch, tmp_path, BAD_NEXT)
    assert len(asked) == 1 and words.headline and not words.next.text
    assert "Text check: 1 sentence did not fit the figures and was left out." in page.health


def test_a_sentence_lost_in_one_answer_comes_from_the_other(monkeypatch, tmp_path):
    def told(wrong_stand, **more):
        def answer(text):
            plain = {**world.written(text), **more}
            first, *others = plain["stands"]
            return plain | {"stands": [first | {"text": wrong_stand}, *others]}
        return answer
    answers = [told("Stocks cover 77 weeks.", **BAD_NEXT), told("Stocks are low.", headline="Down 77%.", **BAD_NEXT)]
    answers[0] = told("Stocks cover 77 weeks.", headline="Down 78%.")
    ai = world.AI(report=lambda text: answers.pop(0)(text))
    page, words = world.finished(tmp_path, monkeypatch, ai)
    assert not answers and "Stocks are low." in [s.text for s in words.stands.values()]
    assert "Text check: 1 sentence did not fit the figures and was left out." in page.health       # only the headline


def test_a_forgotten_text_is_asked_for_again(monkeypatch, tmp_path):
    """The form no longer has a place for each of them."""
    left_out = []

    def told(text):
        plain = world.written(text)
        if not left_out:
            left_out.append(plain["stands"].pop(0)["signal"])
        return plain
    ai = world.AI(report=told)
    _, words = world.finished(tmp_path, monkeypatch, ai)
    asked = [t for kind, t in ai.asked if kind == "report"]
    assert len(asked) == 2 and f"- stands/{left_out[0]}: has no text" in asked[1]
    assert words.stands[left_out[0]].text == "It stands where it stood."


def test_an_answer_that_is_no_report_is_asked_again(monkeypatch, tmp_path):
    _, words, asked = writing(monkeypatch, tmp_path, "I cannot do that.", {})
    assert words.headline and "Answer with the complete JSON" in asked[1]
    with pytest.raises(RuntimeError, match="no usable text"):
        writing(monkeypatch, tmp_path / "again", "No.", "No.")


def test_without_a_summary_there_is_no_report(monkeypatch, tmp_path):
    bad = {"points": [{"text": "Prices fell 77%.", "news": []}]}
    with pytest.raises(RuntimeError, match="nothing is left"):
        writing(monkeypatch, tmp_path, bad, bad)


def test_a_story_is_told_once_and_too_many_entries_are_cut(monkeypatch, tmp_path):
    say = lambda text, *news: {"text": text, "news": list(news)}
    wordy = {"points": [say(f"Point {n}: x.", 1) for n in "abcdef"], "news": [say("Again: x.", 1), say("New: y.", 2), say("Same: z.", 2)]}
    _, words, _ = writing(monkeypatch, tmp_path, wordy, wordy)
    assert [s.text for s in words.points] == ["Point a: x.", "Point b: x.", "Point c: x.", "Point d: x."]
    assert [s.text for s in words.news] == ["New: y."]


def test_the_writer_cannot_change_a_status(monkeypatch, tmp_path):
    """It answers with a status of its own: neither the report nor the page takes it over."""
    def told(text):
        plain = world.written(text)
        plain["lines"][0]["text"] = "It has fired."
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
