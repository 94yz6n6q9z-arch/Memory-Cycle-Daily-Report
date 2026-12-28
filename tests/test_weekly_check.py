"""The check before sending: a sentence that does not fit the report never reaches the reader."""
from dataclasses import replace
from pathlib import Path

import pytest

from src.weekly import store
from src.weekly.check import figures, problems, without
from src.weekly.model import FIRED, PARTIAL, Move
from src.weekly.words import Card, Said, Theme
from src.weekly.writer import material

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.fixture
def december():
    report, words, _ = store.load(SAMPLES / "2026-12-25.json")
    return report, words


@pytest.fixture
def july():
    report, words, _ = store.load(SAMPLES / "2026-07-31.json")
    return report, words


def found(report, **changes):
    """Problems of a text that consists of these parts only."""
    given = changes.pop("given", "")
    empty = dict(headline="", changed=[], matters=[], same=[], moves={}, cards={}, chance_reason="", themes=[],
                 analysts="", next=[])
    from src.weekly.words import Words
    words = Words(**{**empty, **changes})
    return [p.what for p in problems(report, words, given) if p.drop]


def one(report, text, place="changed", news=(), given=""):
    return found(report, given=given, **{place: [Said(text, list(news))]})


@pytest.mark.parametrize("text, what", [
    ("Prices fell again today.", "names a day"), ("Spot slipped overnight.", "names a day"),
    ("The daily average is lower.", "names a day"), ("In the past 24 hours nothing happened.", "names a day"),
    ("The composite is calm.", "internal wording"), ("t2_ltas_signed stays on.", "internal wording"),
    ("The cell is R1 x C4.", "internal wording"), ("See https://example.org/x.", "contains a link"),
    ("As reported by example.com, prices fell.", "contains a link"),
    ("The cycle is in phase 4.", "wrong phase"), ("The tape alarm is at level 1.", "wrong tape alarm"),
    ("The alarm went to 2, de-risk.", "wrong tape alarm"),
    ("Spot fell by 23.7%.", "figure that was not in the material: 23.7"),
    ("Spending reaches $812 billion.", "figure that was not in the material: 812billion")])
def test_sentences_that_do_not_fit(december, text, what):
    assert any(what in w for w in one(december[0], text)), one(december[0], text)


@pytest.mark.parametrize("text", [
    "The cycle stays in phase 5.", "The tape alarm stays at 3, SELL.", "The tape alarm stays at 3.",
    "The alarm steps down on 2 January at the earliest.", "The alarm needs 2 sessions more.", "Three of the four hold their plans.",
    "SK Hynix shows its results on 28 January 2027.", "Samsung expects a shortage until 2028.",
    "Data centres need more memory.", "The holiday kept trading thin.", "A week without news on prices."])
def test_ordinary_sentences_pass(december, text):
    assert one(december[0], text) == []


def test_news_numbers_must_exist(december):
    assert one(december[0], "Buyers wait.", news=[1]) == []
    assert one(december[0], "Buyers wait.", news=[99]) == ["news number 99 does not exist"]


def test_figures_may_be_rounded_but_not_invented(december):
    given = "Spot at $49.17, −17.68% from its high. Capex of $145B, target ₩4,200,000."
    for text in ("Spot is almost 18% lower.", "Spot costs $49.2.", "The plan is 145 billion dollars.", "The target is ₩4.2 million."):
        assert one(december[0], text, given=given) == [], text
    for text in ("Spot is 19% lower.", "The plan is 154 billion dollars.", "The target is ₩4.4 million."):
        assert one(december[0], text, given=given), text


def test_figures_are_read_with_their_unit():
    assert figures("$1.5bn, ₩4,200,000 and 3%") == [1.5, 1.5e9, 4_200_000, 3]


def test_a_chance_must_belong_to_its_scenario(december):
    report = december[0]
    assert one(report, "The bear case stands at 29%.") == []
    assert one(report, "The bear case stands at 21%.")                  # that is the bull case
    assert one(report, "The bull case expects a low 50% under the high.") == []


def test_status_words_must_fit(december, july):
    report = december[0]
    assert found(report, moves={}, cards={"t1_spot_decline": Card(Said("It stays partially fired."), Said(""))}) == []
    assert found(report, cards={"t1_spot_decline": Card(Said("It is fully fired."), Said(""))}) == ["status “fired” does not fit"]
    assert one(report, "“Profit estimates cut” is not fired.")          # named, and wrong
    move, = [m for m in july[0].last_moves if m.id == "t2_eps_revisions"]
    said = Said(f"It moved from {move.before.lower()} to {move.after.lower()}.")
    assert found(july[0], moves={move.id: said}) == []


def test_no_signal_changed_only_if_that_is_true(december, july):
    assert one(december[0], "No signal changed.") == []
    assert one(july[0], "No signal changed.") == ["says that no signal changed"]
    undone = replace(december[0], moves=[Move("t1_spot_decline", PARTIAL, FIRED, december[0].period.end, undone=True)])
    assert one(undone, "No signal changed for good.") == []
    watched = replace(december[0], moves=[Move("t1_competitor_dynamics", FIRED, PARTIAL, december[0].period.end)])
    assert one(watched, "No signal changed, but the rivals look weaker.") == []       # an indicator, not a signal


def test_length_is_a_reason_to_ask_again_but_not_to_drop(december):
    report, words = december
    long = replace(words, headline="word " * 31, next=[Said("Results come.")] * 5)
    kept = [p for p in problems(report, long, "") if p.place in ("headline", "next")]
    assert [p.what for p in kept] == ["longer than 30 words", "more than 4 sentences"] and not any(p.drop for p in kept)


def test_the_summary_has_at_most_eight_sentences(december):
    report, words = december
    many = [Said("One thing. Another thing. A third thing, 3.5% lower. ₩2.8 million is the target.")] * 2
    kept = [p for p in problems(report, replace(words, headline="All calm.", changed=many, matters=[], same=[]), "")
            if "sentences" in p.what]
    assert [(p.what, p.drop) for p in kept] == [("headline, changed, matters and same are 9 sentences, at most 8 fit", False)]
    fine = replace(words, headline="All calm.", changed=many[:1], matters=[Said("So what.")], same=[])
    assert not [p for p in problems(report, fine, "") if "sentences" in p.what]


def test_the_summary_has_at_most_250_words(december):
    report, words = december
    of = lambda n: replace(words, headline="word " * 10, changed=[Said("word " * 40)] * 3, matters=[Said("word " * 40)] * 2,
                           same=[Said("word " * n)])
    said = lambda n: [(p.what, p.drop) for p in problems(report, of(n), "") if "have" in p.what]
    assert said(40) == [] and said(41) == [("headline, changed, matters and same have 251 words, at most 250 fit", False)]


def test_every_signal_needs_an_entry(december):
    report, words = december
    cards = {i: card for i, card in words.cards.items() if i not in ("t1_lead_times", "t4_layoffs")}
    missing, = [p for p in problems(report, replace(words, cards=cards), "") if p.what.startswith("no entry for")]
    assert missing.what.count(";") == 1 and not missing.drop


def test_only_the_bad_sentences_are_removed(december):
    report, words = december
    bad = replace(words, changed=[*words.changed, Said("Prices fell 77% today.")], headline="Nothing new overnight.",
                  themes=[*words.themes, Theme("Prices", [Said("Spot fell overnight.")])],
                  cards={**words.cards, "t9_unknown": Card(Said("x"), Said(""))})
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    kept = without(bad, problems(report, bad, given))
    assert kept.changed == words.changed and kept.headline == "" and kept.themes == words.themes
    assert kept.cards == words.cards


@pytest.mark.parametrize("name", ["2026-12-25", "2026-07-31"])
def test_both_samples_pass(name):
    report, words, _ = store.load(SAMPLES / f"{name}.json")
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    assert problems(report, words, given) == []
