"""The third look: one text, its sources and older headlines about the same thing."""
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import anthropic
import httpx
import pytest

import weekly_world as world
from src.weekly import proof, seen, store
from src.weekly.cost import LimitReached
from src.weekly.words import Said, Words

SAMPLES = Path(__file__).parent / "weekly_samples"
SLIDES = "SK Hynix Slides 4% Alongside Micron as China's CXMT Comes Off a Pentagon Blacklist, Despite Starting HBM4E Production Ahead of Schedule"
STARTS = "sk hynix starts mass production of hbm4e ahead of schedule memory price rally may extend to 2028"
CXMT = "The Pentagon removed CXMT from its blacklist; CXMT began HBM4E production ahead of schedule."
OTHERS = [f"memory stocks fall again on day number {n} of a long and weak week" for n in range(40)]


@pytest.fixture
def december():
    report = store.load(SAMPLES / "2026-12-25.json")[0]
    return replace(report, news=[replace(report.news[0], number=1, title=SLIDES, source="24/7 Wall St.", own=""),
                                 replace(report.news[0], number=2, title="DDR5 contract price drops", source="Reuters", own="Buyers wait.")])


def statement(verdict="said", proof="", text="It began."):
    return {"statement": text, "who": "CXMT", "source_who": "SK Hynix", "verdict": verdict, "proof": proof}


def look(old, *statements, text="", given=(SLIDES,)):
    return proof.settled(old, json.dumps({"statements": list(statements), "text": text}), list(given))


def test_texts_that_rest_on_news_are_looked_at(december):
    words = Words("Head.", [Said("Point.", [1]), Said("No source.")], Said("Next."), moves={"t4_layoffs": Said("Move.", [1])},
                  stands={"t1_oem_inventory": Said("On file.", [1])}, lines={"t2_ltas_signed": Said("Line.", [2]), "t4_layoffs": Said("", [1])},
                  news=[Said("News.", [2])])
    assert list(proof.resting(words)) == ["headline", "points/1", "news/1", "next", "moves/t4_layoffs", "stands/t1_oem_inventory",
                                          "lines/t2_ltas_signed"]


def test_older_headlines_stand_beside_the_sources(december):
    """The headline names two companies. An older one says plainly who had started the production."""
    older = [("2026-12-20", title) for title in OTHERS] + [("2026-12-27", STARTS)]
    words = Words("", [Said(CXMT, [1])], lines={"t3_contract_decline": Said("The contract price of DDR5 fell 9.8% in December.", [2])})
    asked = proof.requests(words, december, "DRAM: DDR5 contract price of December: $46.00, −9.8% in a month\nPRICES\n- ASML: $1,354", older)
    question, given = asked["points/1"]
    text = question["messages"][0]["content"]
    assert f"| 24/7 Wall St. | {SLIDES}\n</sources>" in text and f"<other_headlines>\n2026-12-27 | {STARTS}\n</other_headlines>" in text
    assert "contract price" not in text and len(given) == 2
    text = asked["lines/t3_contract_decline"][0]["messages"][0]["content"]
    assert "DDR5 contract price drops | Buyers wait.\nmeasured by the program | DRAM: DDR5 contract price of December: $46.00" in text
    assert "ASML" not in text and "<other_headlines>\nnone\n" in text


def test_the_headline_is_compared_with_the_news_that_speak_of_it(december):
    asked = proof.requests(Words("DDR5 contract price drops as buyers wait", []), december, "", [])
    assert SLIDES not in asked["headline"][0]["messages"][0]["content"] and len(asked["headline"][1]) == 1
    assert proof.requests(Words("Nothing that any of them tells", []), december, "", []) == {}


def test_of_a_signal_only_its_figure_is_given():
    row = "- t4_layoffs | Layoffs | Tier 4 | Not fired | — | {} | an assessment | latest | on file | on when | off when | line"
    assert proof.measured(f"{row.format('No layoffs at Micron')}\n{row.format('—')}\n- Micron: $680.03 | −2.6%\n") == [
        "Layoffs: No layoffs at Micron", "Micron: $680.03 | −2.6%"]


@pytest.mark.parametrize("statements, text, left", [
    ([statement(proof="Comes Off a Pentagon Blacklist")], "The Pentagon removed CXMT.", CXMT),          # all is said: it stays as it is
    ([statement("wrong")], "The Pentagon removed CXMT from its blacklist.", "The Pentagon removed CXMT from its blacklist."),
    ([statement("wrong")], "The Pentagon removed CXMT from its blacklist; SK Hynix began HBM4E production ahead of schedule.",
     "The Pentagon removed CXMT from its blacklist; SK Hynix began HBM4E production ahead of schedule."),
    ([statement("open", text="CXMT began HBM4E production ahead of schedule")], CXMT, "The Pentagon removed CXMT from its blacklist."),   # left in
    ([statement(proof="$46.00 in December … $51.00 in November")], "", CXMT),                           # a proof from two lines: the verdict counts
    ([statement("wrong", text="CXMT began HBM4E production ahead of schedule")], "Micron sells robots to Apple and Tesla.",
     "The Pentagon removed CXMT from its blacklist."),                                                  # another story: only what is wrong goes
    ([statement("wrong", text="CXMT began HBM4E production ahead of schedule")], "The Pentagon removed CXMT from its blacklist and " + "so on " * 9,
     "The Pentagon removed CXMT from its blacklist."),                                                  # too long
    ([statement("wrong")], "Micron sells robots to Apple and Tesla.", ""),                              # and nobody can tell which part is wrong
    ([statement("open")], "The Pentagon removed CXMT from its blacklist next year (2027).", "The Pentagon removed CXMT from its blacklist in 2027."),
    ([statement("wrong")], "", "")])
def test_what_no_source_says_goes_and_the_rest_stays(statements, text, left):
    assert look(CXMT, *statements, text=text) == left


@pytest.mark.parametrize("answer", ["I cannot do that.", "{}", '{"statements": [], "text": "x"}', "[1]"])
def test_without_a_usable_answer_the_text_stays(answer):
    assert proof.settled(CXMT, answer, [SLIDES]) == CXMT


def test_the_texts_get_back_to_their_places():
    words = Words("Head.", [Said("One.", [1]), Said("Two.", [2])], Said("Next."), stands={"a": Said("Stays.")},
                  lines={"a": Said("Line.", [1]), "b": Said("Other.", [2])}, news=[Said("News.", [3])])
    new = proof.corrected(words, {"headline": "", "points/1": "", "points/2": "Zwei.", "lines/a": "", "next": "Then."})
    assert new == Words("", [Said("Zwei.", [2])], Said("Then."), stands={"a": Said("Stays.")},
                        lines={"a": Said("", [1]), "b": Said("Other.", [2])}, news=[Said("News.", [3])])


def test_the_page_has_the_text_of_the_third_look(tmp_path, monkeypatch):
    ai = world.AI(third={"buyers of memory chips are waiting": "Demand: buyers wait.", "one more long contract": ""})
    page, words = world.finished(tmp_path, monkeypatch, ai)
    assert [p.text for p in words.points] == ["Demand: buyers wait.", "Cycle: the decline goes on."] and words.news == []
    assert ai.kinds().index("proof") > ai.kinds().index("second") and any("Text check: 1 sentence left out" in line for line in page.health)


@pytest.mark.parametrize("error", [LimitReached("too dear"), anthropic.APIConnectionError(request=httpx.Request("POST", "https://a.example"))])
def test_the_report_does_not_wait_for_the_third_look(tmp_path, monkeypatch, error):
    def ask(self, step, requests, real=world.Meter.ask):
        if step == "proof":
            raise error
        return real(self, step, requests)
    monkeypatch.setattr(world.Meter, "ask", ask)
    page, words = world.finished(tmp_path, monkeypatch)
    assert words.points and "The last check of each text by itself was not possible this time." in page.health


def test_headlines_about_the_same_thing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    day = date(2026, 12, 30)
    seen.add([(day, STARTS), (date(2026, 9, 1), STARTS.replace("starts", "plans")), *((day, title) for title in OTHERS),
              (date(2026, 12, 21), "Micron's $172 Billion Order Book Cuts Both Ways as Wall Street Splits")], day)
    recent = seen.recent(date(2027, 1, 1))
    found = lambda text: [words for _, words in seen.about(text, recent)]
    assert len(recent) == 42 and found(CXMT) == [STARTS]                                # a headline of September is too old
    assert found("Micron locked in $172 billion.") == ["micron s 172 billion order book cuts both ways as wall street splits"]
    assert found("Micron shares fell.") == [] == seen.about(CXMT, [])
