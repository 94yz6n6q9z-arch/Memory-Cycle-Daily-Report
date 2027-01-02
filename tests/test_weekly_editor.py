"""The second reading: every text with its sources, and only corrections that fit the report."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.weekly import editor, store, writer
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


def read(report, words, *entries, given="", file=""):
    return editor.corrected(report, words, json.dumps({"texts": list(entries)}), given, file)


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
               entry("points/2", text="Micron: flat.", news=[2, 2]), entry("[next]", text="Results come."),
               entry("lines/t2_ltas_signed", "drop"), entry("stands/t1_oem_inventory", text="Nine weeks.", news=[4]))
    assert got.headline == "Prices fall." and got.points == [Said("Micron: flat.", [2])] and got.next == Said("Results come.")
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


FORECAST = "TrendForce cut 2027 AI server shipment growth to 28–29%"


@pytest.mark.parametrize("text, loose, left", [
    (f"{FORECAST}, adding a server-demand dimension to the signal.", "adding a server-demand dimension to the signal", f"{FORECAST}."),
    ("Rubin ships with a 10× lower cost claim, though the source does not say this reduces HBM per chip.",
     "this does not reduce HBM per chip", "Rubin ships with a 10× lower cost claim."),
    ("ADATA sees a shortage through 2030; TrendForce expects easing in 2028, with no lead-time contraction now.",
     "consistent with no lead-time contraction now", "ADATA sees a shortage through 2030; TrendForce expects easing in 2028."),
    ("NVIDIA's share of HBM demand falls from 71% to 43%, broadening the customer base.",
     "broadening the customer base and supporting the score", "NVIDIA's share of HBM demand falls from 71% to 43%."),
    ("Spot fell below the contract price on 21 Dec, the clearest crack in pricing so far.", "clearest crack in pricing so far",
     "Spot fell below the contract price on 21 Dec."),
    ("SK Hynix fell 5.2% on Tue 22 Dec as sentiment soured; it is 58.9% below its high.", "as sentiment soured",
     "SK Hynix fell 5.2% on Tue 22 Dec; it is 58.9% below its high."),
    ("Spot fell 16% — a sign of panic selling.", "a sign of panic selling", "Spot fell 16%."),
    ("Buyers left the market; Micron cut its plan by 4%.", "buyers left the market", "Micron cut its plan by 4%."),
    ("Buyers left the market. Micron cut its plan by 4%.", "buyers left the market", "Micron cut its plan by 4%."),
    ("Buyers left the market.", "buyers left the market", "")])
def test_a_claim_without_proof_goes_even_if_the_second_reader_leaves_it_in(text, loose, left):
    """The first four stood on the page of the sixth preview, although the reader itself had found no proof for them."""
    assert editor.backed(text, [loose], text) == left


def test_what_is_proven_stays_as_it_is():
    for text, loose in (("SK Hynix fell 4% on Mon 28 Dec.", "SK Hynix fell 4% on the news"),
                        ("Alibaba, ByteDance and Tencent asked for lower prices, while spot fell.", "ByteDance and Tencent asked"),
                        ("Nvidia reportedly bought $10B of stock.", "Nvidia bought $10B of stock"),        # now it is proven
                        ("Spot falls below contract, SK Hynix starts early", "for the first time"), ("", "x y"),
                        (f"{FORECAST}, its second cut.", "longer than 21 words")):
        assert editor.backed(text, [loose], "The old text.") == text
        assert editor.backed(text, []) == text


def test_the_answer_is_held_to_its_own_proofs(december, words):
    given = "TrendForce cuts 2027 AI server growth to 28–29%"
    claims = [{"claim": "TrendForce cut 2027 AI server growth", "proof": "cuts 2027 AI server growth"},
              {"claim": "a sign of weak demand", "proof": ""}]
    said = "TrendForce cut 2027 AI server growth, a sign of weak demand."
    for verdict, text in (("changed", said), ("changed", said.replace(", a", " — a")), ("right", "")):
        got = read(december, replace(words, news=[Said(said, [1])]),
                   {**entry("news/1", verdict, text, [1]), "claims": claims}, given=given)
        assert got.news == [Said("TrendForce cut 2027 AI server growth.", [1])]


def test_a_correction_stays_with_its_story(december, words):
    """Seventh preview: the reader put the story of point 2 behind the label of point 1, which repeated the trigger box."""
    told = Said("Spot/contract: DDR5 spot fell below the contract price.", [1])
    old = replace(words, points=[told, *words.points])
    other = "Spot/contract: SK Hynix started HBM4E mass production ahead of schedule, boosting output by 50%."
    assert read(december, old, entry("points/1", text=other, news=[3])).points[0] == told
    assert read(december, old, entry("points/1", text="Spot/contract: DDR5 spot fell.", news=[1])).points[0].text.endswith("spot fell.")
    assert read(december, old, entry("stands/t4_layoffs", text="No cuts.")).stands["t4_layoffs"].text == "No cuts."      # was missing


def test_a_lasting_text_is_not_put_together_from_two_sentences(december, words):
    """Seventh preview: HBM3E was sold out through 2026, and Micron as a whole through 2027 and half of 2028."""
    row = ("- t1_lead_times | Lead times | Micron CEO (Dec 19) states market is undersupplied through 2028. | LPDDR5X lead times are "
           "above 26 weeks; HBM3E is sold out through 2026. Micron is sold out through 2027 and half of 2028.")
    given = f"LAST RESULTS\n- Micron, Thu 17 Dec 2026: earned 39.93 per share.\n{row}\n12 | Mon 21 Dec | SBS | HBM sold out to 2029 | Booked."
    def left(text, claim, proof, place="stands/t1_oem_inventory"):
        claims = [{"claim": "LPDDR5X lead times above 26 weeks", "proof": "LPDDR5X lead times are above 26 weeks"}, {"claim": claim, "proof": proof}]
        old = replace(words, stands={"t1_oem_inventory": Said(text)}, news=[Said(text, [1])])
        got = read(december, old, {**entry(place, "right"), "claims": claims}, given=given)
        return got.stands["t1_oem_inventory"].text if place.startswith("stands") else got.news[0].text
    start, mixed = "LPDDR5X lead times above 26 weeks", "HBM3E sold out through 2027 per Micron CEO"
    assert left(f"{start}; {mixed}.", mixed, "market is undersupplied through 2028") == f"{start}."
    assert left(f"{start}; {mixed}.", mixed, "market is undersupplied through 2028", "news/1") == f"{start}; {mixed}."
    for right, proof in (("HBM3E sold out through 2026", "HBM3E is sold out through 2026"),
                         ("Micron sold out through 2027 and H1 2028", "sold out through 2027 and half of 2028"),
                         ("HBM is booked through 2029", "Booked")):
        assert left(f"{start}; {right}.", right, proof) == f"{start}; {right}."


def test_the_second_reader_does_not_see_the_notes_of_the_first_steps(december, words):
    """Second trial: a note said “Samsung, SK Hynix lose government grants”, and it was taken for the proof."""
    news = [replace(n, why="A wrong note.", own="Its own words." if n.number == 1 else "") for n in december.news]
    report = replace(december, news=news)
    text = editor.request(report, words, writer.material(report, {}, own=True), [])["messages"][0]["content"]
    assert "A wrong note." not in text and text.count("Its own words.") == 3            # in the material and below two texts
    assert "A wrong note." in writer.material(report, {}) and "Its own words." not in writer.material(report, {})
    assert "This town will lose grants" in editor.RULES


def test_a_note_on_file_proves_only_where_a_signal_stands(december, words):
    given, file = "NEWS\n1 | Wed | Maeil | A town loses grants", "IDC sees PCs at −13.9% in 2026."
    claim = [{"claim": "IDC sees PCs at −13.9%", "proof": "IDC sees PCs at −13.9%"}]
    old = replace(words, stands={"t1_oem_inventory": Said("IDC sees PCs at −13.9%.")}, news=[Said("IDC sees PCs at −13.9%.", [1])])
    got = read(december, old, *({**entry(place, "right"), "claims": claim} for place in ("stands/t1_oem_inventory", "news/1")),
               given=given, file=file)
    assert got.stands == old.stands and got.news == []


def test_only_missing_texts_of_known_signals_are_added(december, words):
    got = read(december, words, entry("stands/t4_layoffs", text="No cuts."), entry("points/9", text="New."),
               entry("lines/t9_unknown", text="X."), entry("stands/t2_ltas_signed", "right", "X."), entry("somewhere", text="X."))
    assert got.stands == {"t1_oem_inventory": Said("Ten weeks."), "t4_layoffs": Said("No cuts.")}
    assert got.points == words.points and got.lines == words.lines


def test_a_correction_without_a_text_changes_nothing(december, words):
    assert read(december, words, entry("points/1"), entry("headline", text=" "), "points/2: fine") == words


def test_an_answer_that_was_cut_off_still_counts(december, words):
    whole = json.dumps({"texts": [entry("headline", text="Prices hold."), entry("next", text="Wait for the results of January.")]})
    assert editor.corrected(december, words, whole[:-40]).headline == "Prices hold."
    for nonsense in ("Sorry.", "[]", '{"texts": "none"}'):
        with pytest.raises(ValueError):
            editor.corrected(december, words, nonsense)
