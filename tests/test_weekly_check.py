"""The check before sending: a sentence that does not fit the report never reaches the reader."""
from dataclasses import replace
from pathlib import Path

import pytest

from src.weekly import store
from src.weekly.catalog import DRAM, LABEL, RIVALS
from src.weekly.check import LIMITS, figures, problems, without
from src.weekly.model import FIRED, PARTIAL, Move
from src.weekly.words import Said, Words
from src.weekly.writer import material, wanted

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
    words = Words(**{"headline": "", "points": [], **changes})
    return [p.what for p in problems(report, words, given) if p.drop]


def one(report, text, place="points", news=(), given=""):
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


def test_status_words_must_fit(december, july):
    report = december[0]
    assert found(report, lines={DRAM: Said("It stays fully fired.")}) == []
    assert found(report, lines={DRAM: Said("It is partially fired.")}) == ["status “partially fired” does not fit"]
    assert one(report, f"“{LABEL['t2_eps_revisions']}” is not fired.")          # named, and wrong
    assert one(report, "Contracts: this one is not fired.")                     # of whom? better left out
    move, = [m for m in july[0].last_moves if m.id == "t2_eps_revisions"]
    said = Said(f"It moved from {move.before.lower()} to {move.after.lower()}.")
    assert found(july[0], moves={move.id: said}) == []


def test_no_signal_changed_only_if_that_is_true(december, july):
    assert one(replace(december[0], moves=[]), "No signal changed.") == []
    for report in (december[0], july[0]):
        assert one(report, "No signal changed.") == ["says that no signal changed"]
    undone = replace(december[0], moves=[Move("t1_spot_decline", PARTIAL, FIRED, december[0].period.end, undone=True)])
    assert one(undone, "No signal changed for good.") == []
    watched = replace(december[0], moves=[Move(RIVALS, FIRED, PARTIAL, december[0].period.end)])
    assert one(watched, "No signal changed, but the rivals look weaker.") == []       # an indicator, not a signal


def test_length_is_a_reason_to_ask_again_but_not_to_drop(december):
    report, _ = december
    text = lambda place, more=0: Said("word " * (LIMITS[place] + more))
    of = lambda more: Words(
        headline=text("headline", more).text, points=[text("points", more)], next=text("next", more), news=[text("news", more)],
        moves={"t4_layoffs": text("moves", more)}, stands={"t4_layoffs": text("stands", more)},
        lines={"t4_layoffs": text("lines", more), DRAM: text("cards", more)})
    long = lambda more: [(p.place, p.what, p.drop) for p in problems(report, of(more), "") if "longer" in p.what]
    assert long(0) == [] and long(1) == [
        ("headline", "longer than 25 words", False), ("next", "longer than 38 words", False),
        ("points", "longer than 35 words", False), ("news", "longer than 26 words", False),
        ("moves/t4_layoffs", "longer than 44 words", False), ("stands/t4_layoffs", "longer than 26 words", False),
        ("lines/t4_layoffs", "longer than 21 words", False),
        (f"lines/{DRAM}", "longer than 38 words", False)]


def gaps(report, words, part, text):
    """What is said about missing entries if the first two that are wanted have this text, or none at all."""
    asked = [s.id for s in report.signals if part in wanted(report, s)][:2]
    kept = {i: s for i, s in getattr(words, f"{part}s").items() if i not in asked}
    given = {} if text is None else dict.fromkeys(asked, Said(text))
    found = problems(report, replace(words, **{f"{part}s": kept | given}), "")
    names = f"no entry for: {LABEL[asked[0]]}; {LABEL[asked[1]]}"
    return [(p.place, p.what == names, p.drop) for p in found if p.what.startswith("no entry for")]


def test_every_signal_with_news_needs_an_entry(december):
    """An empty text is an answer too: nothing worth saying. No entry at all is a gap."""
    assert gaps(*december, "line", None) == [("lines", True, False)] and gaps(*december, "line", "") == []


def test_where_a_signal_stands_must_be_said(december):
    """Here an empty text is no answer: the reader would look at an empty place."""
    assert gaps(*december, "stand", None) == gaps(*december, "stand", "") == [("stands", True, False)]
    assert gaps(*december, "stand", "It stands where it stood.") == []


@pytest.mark.parametrize("text, fits", [
    ("Buyers still wait.", True), ("Buyers came back this week.", False), ("Nothing moved in the past week.", False),
    ("Stock covers 2 to 3 weeks.", True), ("The last weekly count was low.", True)])
def test_a_sentence_that_later_reports_repeat_names_no_week(december, text, fits):
    wrong = found(december[0], stands={"t4_layoffs": Said(text)}, given="2 3")
    assert wrong == ([] if fits else ["later reports print this sentence again, so it cannot say “this week”"])
    assert found(december[0], lines={"t4_layoffs": Said(text)}, given="2 3") == []


def test_every_change_needs_a_text(july):
    report, words = july
    first = report.last_moves[0].id
    gap, = [p for p in problems(report, replace(words, moves={i: s for i, s in words.moves.items() if i != first}), "")
            if p.what == "no text for this change"]
    assert gap.place == f"moves/{first}" and not gap.drop


def test_only_the_bad_sentences_are_removed(december):
    report, words = december
    bad = replace(words, points=[*words.points, Said("Prices fell 77% today.")], headline="Nothing new overnight.",
                  news=[*words.news, Said("Spot fell overnight.")], next=Said("Results come today."),
                  lines={**words.lines, "t9_unknown": Said("x"), "t4_layoffs": Said("Nothing overnight.", [1])})
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    kept = without(bad, problems(report, bad, given))
    assert kept.points == words.points and kept.headline == "" == kept.next.text and kept.news == words.news
    assert kept.lines == {**words.lines, "t4_layoffs": Said("", [1])}       # the page then shows the title of the story


@pytest.mark.parametrize("name", ["2026-12-25", "2026-07-31"])
def test_both_samples_pass(name):
    report, words, _ = store.load(SAMPLES / f"{name}.json")
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    assert problems(report, words, given) == []
