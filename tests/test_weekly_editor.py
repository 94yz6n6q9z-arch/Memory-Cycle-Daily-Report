"""The second reading: every text with its sources, and only corrections that fit the report."""
import json
from pathlib import Path

import pytest

from src.weekly import editor, store
from src.weekly.words import Said, Words

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.fixture
def december():
    return store.load(SAMPLES / "2026-12-25.json")[0]


@pytest.fixture
def words():
    return Words("Prices fall.", [Said("Spot: down.", [1]), Said("Micron: up.", [2, 3])], Said("Results matter."),
                 moves={"t4_layoffs": Said("Jobs go.", [2])}, stands={"t1_oem_inventory": Said("Ten weeks.")},
                 lines={"t2_ltas_signed": Said("A contract.", [3]), "t4_layoffs": Said("", [])}, news=[Said("Law: valid.", [1])])


def entry(place, verdict="changed", text="", news=(), proofs=()):
    return {"place": place, "claims": [{"claim": f"Claim {n}", "proof": p} for n, p in enumerate(proofs, 1)],
            "verdict": verdict, "text": text, "news": list(news)}


def read(report, words, *entries, given=""):
    return editor.corrected(report, words, json.dumps({"texts": list(entries)}), given)


def test_every_text_has_a_name_of_its_own(words):
    assert list(editor.places(words)) == ["headline", "points/1", "points/2", "news/1", "next", "moves/t4_layoffs",
                                          "stands/t1_oem_inventory", "lines/t2_ltas_signed"]


def test_the_question_shows_each_text_with_its_sources_and_the_faults(december, words):
    asked = editor.request(december, words, "GIVEN", ["next: too long in: Results matter."])
    text = asked["messages"][0]["content"]
    part = lambda name: text.split(f"<{name}>\n")[1].split(f"\n</{name}>")[0]
    two, three = (next(n for n in december.news if n.number == k) for k in (2, 3))
    assert part("material") == "GIVEN" and part("faults") == "next: too long in: Results matter."
    lines = part("texts").splitlines()
    at = lines.index("[points/2] Micron: up.")
    assert [f"news {n.number} | " in line and n.title in line and n.source in line
            for n, line in zip((two, three), lines[at + 1:at + 3])] == [True, True]
    assert lines[at + 3].startswith("[news/1] ") and "[stands/t1_oem_inventory] Ten weeks." in lines
    assert "<faults>\nnone\n</faults>" in editor.request(december, words, "", [])["messages"][0]["content"]


def test_corrections_are_taken_over_and_the_rest_stays(december, words):
    got = read(december, words, entry("headline", "right", "Ignored."), entry("points/1", "drop"),
               entry("points/2", text="Micron: flat.", news=[2, 2]), entry("[next]", text="Wait."),
               entry("lines/t2_ltas_signed", "drop"), entry("stands/t1_oem_inventory", text="Nine weeks.", news=[4]))
    assert got.headline == "Prices fall." and got.points == [Said("Micron: flat.", [2])] and got.next == Said("Wait.")
    assert got.lines == {"t2_ltas_signed": Said(""), "t4_layoffs": Said("")} and got.news == words.news
    assert got.stands == {"t1_oem_inventory": Said("Nine weeks.")} and got.moves == words.moves
    assert read(december, words) == words


def test_claims_without_a_proof_in_the_material_are_noted(december, words, caplog):
    caplog.set_level("INFO")
    given = "12 | Wed 23 Dec | SBS | SK Hynix Falls 4% Despite Starting Mass Production | …"
    got = read(december, words, given=given, *[
        entry("headline", "right", proofs=["falls 4% despite starting mass-production"]),
        entry("next", "right", proofs=["Falls 4%", "", "on the news", "…"])])
    assert got == words and [r.message for r in caplog.records] == [
        "second reading, next: “Results matter.” → “Results matter.” (without proof: Claim 2; Claim 3; Claim 4)"]


def test_only_missing_texts_of_known_signals_are_added(december, words):
    got = read(december, words, entry("stands/t4_layoffs", text="No cuts."), entry("points/9", text="New."),
               entry("lines/t9_unknown", text="X."), entry("stands/t2_ltas_signed", "right", "X."), entry("somewhere", text="X."))
    assert got.stands == {"t1_oem_inventory": Said("Ten weeks."), "t4_layoffs": Said("No cuts.")}
    assert got.points == words.points and got.lines == words.lines


def test_a_correction_without_a_text_changes_nothing(december, words):
    assert read(december, words, entry("points/1"), entry("headline", text=" "), "points/2: fine") == words


def test_an_answer_that_was_cut_off_still_counts(december, words):
    whole = json.dumps({"texts": [entry("headline", text="Calm."), entry("next", text="Wait for the results of January.")]})
    assert editor.corrected(december, words, whole[:-40]).headline == "Calm."
    for nonsense in ("Sorry.", "[]", '{"texts": "none"}'):
        with pytest.raises(ValueError):
            editor.corrected(december, words, nonsense)
