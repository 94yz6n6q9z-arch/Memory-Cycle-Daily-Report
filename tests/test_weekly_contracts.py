"""The contract price of the month: which answers count, how a gap is closed, and that a missing month is named."""
from datetime import timedelta
from types import SimpleNamespace as NS

import pytest
import requests

import weekly_world as world
from src.weekly import contracts
from src.weekly.collect import Log
from src.weekly.cost import Meter
from weekly_world import D

MONTHS = {"2026-07": 45.0, "2026-08": 46.5, "2026-09": 48.0, "2026-10": 50.0}
DAY, OCTOBER, NOVEMBER = D("2026-12-25"), D("2026-10-31"), D("2026-11-30")


@pytest.fixture
def file(tmp_path, monkeypatch):
    """Prices up to October. The press says nothing."""
    monkeypatch.chdir(tmp_path)
    world.contract_prices(MONTHS)
    monkeypatch.setattr(contracts, "press", lambda month: [])


class AI:
    """Gives one answer after the other and notes the questions."""

    def __init__(self, *answers, searches=0):
        self.answers, self.searches, self.asked = list(answers), searches, []
        self.messages = NS(create=self._create, batches=None)

    def _create(self, **question):
        self.asked.append(question)
        return NS(model=question["model"], content=[NS(type="server_tool_use"), NS(type="text", text=self.answers.pop(0))],
                  usage=NS(input_tokens=1000, output_tokens=100, server_tool_use=NS(web_search_requests=self.searches)))


def update(*answers, day=DAY):
    ai, log = AI(*answers), Log()
    contracts.update(day, Meter(ai), log)
    return ai, log, {f"{m.end:%Y-%m}": m.usd for m in contracts.on_file(day).values()}


# ------------------------------------------------------------- the saved file

def test_the_saved_prices_have_no_gap_and_are_known_on_the_first_of_the_next_month():
    header, *rows = contracts.FILE.read_text().splitlines()
    assert header.split(",") == contracts.COLUMNS and all("http" in row.split(",")[3] for row in rows)
    prices = list(contracts.on_file(D("2100-01-01")).values())
    assert prices[0].end == D("2025-10-31") and len(prices) >= 14
    for before, m in zip(prices, prices[1:]):
        assert contracts.month_end(m.end, 1) == before.end and m.known == m.end + timedelta(days=1)
        assert 0.5 < m.usd / before.usd < 2.5


def test_growth_over_three_months_with_a_new_figure_every_month():
    """The figures in the graph that the owner chose."""
    assert [v for _, v in contracts.growths(DAY)] == [227.6, 53.8, 49.0, 22.8, 25.0, 29.0, 28.6, 24.0, 20.0, 11.1, 9.7]
    assert contracts.growths(DAY)[-1][0] == NOVEMBER


def test_a_price_counts_from_the_day_it_came_out():
    assert contracts.newest(D("2026-11-30")).usd == 50.0 and contracts.newest(D("2026-12-01")).usd == 51.0


def test_a_missing_month_is_named_from_the_first_day_on(file):
    assert contracts.missing(D("2026-11-30")) == ""
    assert contracts.missing(D("2026-12-01")) == (
        "The DDR5 contract price of November was not found. The signals about prices rest on October.")


# -------------------------------------------------------------- what is asked

def test_nobody_is_asked_while_nothing_is_missing(file):
    ai, _, prices = update(day=D("2026-11-30"))
    assert not ai.asked and prices == MONTHS


def test_a_new_price_is_saved_with_the_page_that_states_it(file):
    ai, log, prices = update('{"prices": {"2026-11": 51.0, "2026-10": 50.0}, "source": "https://press.example/1"}')
    assert prices == {**MONTHS, "2026-11": 51.0} and log.down == [] == log.health
    assert contracts.FILE.read_text().splitlines()[-1] == "2026-11,51,2026-12-01,https://press.example/1"
    question, = ai.asked
    text = question["messages"][0]["content"]
    assert "Find the price for 2026-11. It was published on 2026-12-01 or a little later." in text
    assert "2026-08 $46.5, 2026-09 $48, 2026-10 $50." in text and "(nothing found)" in text
    assert "for 2026-11, search the web" in text and question["tools"][0]["max_uses"] == 2


def test_the_web_is_searched_only_if_the_press_does_not_settle_it(file, monkeypatch):
    monkeypatch.setattr(contracts, "press", lambda month: ["[https://press.example/1] DDR5 16Gb: 50 → 51"])
    good = '{"prices": {"2026-11": 51.0, "2026-10": 50.0}, "source": "https://press.example/1"}'
    ai, _, prices = update(good)
    question, = ai.asked
    text = question["messages"][0]["content"]
    assert "tools" not in question and "search the web" not in text and "DDR5 16Gb: 50 → 51" in text
    assert prices["2026-11"] == 51.0

    world.contract_prices(MONTHS)
    ai, log, prices = update('{"prices": {"2026-11": 51.0}, "source": ""}', good)      # no month to check it against
    assert ["tools" in question for question in ai.asked] == [False, True]
    assert prices["2026-11"] == 51.0 and log.down == []


def test_a_file_that_was_edited_by_hand_takes_the_next_month_too(file):
    contracts.FILE.write_text(contracts.FILE.read_text().rstrip("\n"))       # without the last line break
    assert update('{"prices": {"2026-11": 51.0, "2026-10": 50.0}, "source": ""}')[2] == {**MONTHS, "2026-11": 51.0}


def test_several_missing_months_are_closed_one_after_the_other(file):
    ai, _, prices = update('{"prices": {"2026-11": 51, "2026-10": 50}, "source": ""}',
                           '{"prices": {"2026-12": 52, "2026-11": 51}, "source": ""}', day=D("2027-01-08"))
    assert len(ai.asked) == 2 and prices == {**MONTHS, "2026-11": 51.0, "2026-12": 52.0}


def test_without_an_accepted_answer_the_file_stays_and_the_rest_goes_on(file, monkeypatch):
    ai, log, prices = update('{"prices": {}, "source": ""}', day=D("2027-01-08"))
    assert len(ai.asked) == 1 and prices == MONTHS                  # December cannot be checked without November
    ai = NS(messages=NS(create=lambda **q: 1 / 0, batches=None))
    log = Log()
    contracts.update(DAY, Meter(ai), log)
    assert log.down == [contracts.SOURCE]


# ----------------------------------------------------------- which answers count

@pytest.mark.parametrize("text", [
    '{"prices": {"2026-11": 51.0}, "source": ""}',                      # nothing to check it against
    '{"prices": {"2026-11": 28.0, "2026-10": 27.5}, "source": ""}',     # the DDR4 chip
    '{"prices": {"2026-11": 510.0, "2026-10": 50.0}, "source": ""}',    # a slip of the comma
    '{"prices": {"2026-12": 52.0, "2026-10": 50.0}, "source": ""}',     # a month left out
    '{"prices": {"2026-11": null, "2026-10": 50.0}, "source": ""}',
    '{"prices": {"November": 51.0, "2026-10": 50.0}, "source": ""}',
    '{"prices": [], "source": ""}', "The price was $51 in November and $50 in October.", ""])
def test_an_answer_that_does_not_fit_the_file_brings_nothing(file, text):
    assert contracts.accepted(text, contracts.on_file(DAY), D("2026-12-31")) == ([], "")


def test_words_around_the_answer_and_later_months_do_no_harm(file):
    text = ('I first thought {"prices": {"2026-11": 1}}. Final answer: {"prices": {"2027-01": 60, "2026-11": 51, "2026-10": 50.1},'
            ' "source": "see, \\"this\\" page"} Done.')
    (month,), address = contracts.accepted(text, contracts.on_file(DAY), NOVEMBER)
    assert (month.end, month.usd, month.known) == (NOVEMBER, 51.0, D("2026-12-01")) and address == ""


# ------------------------------------------------------------------ the press

FEED = """<?xml version="1.0"?><rss version="2.0"><channel>{}</channel></rss>"""
ENTRY = ("<item><title>t</title><link>http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2f{}&amp;c=1</link>"
         "<pubDate>{} 03:00:00 GMT</pubDate></item>")
PAGE = "<script>DDR5(16Gb) 99</script><p>{} DDR5(16Gb) 고정거래가격은 51달러로 10월(50달러)보다 올랐다. {}</p>".format("가 " * 300, "나 " * 600)


def test_only_the_passages_about_the_chip_from_the_days_after_the_month(monkeypatch):
    asked = []

    def get(address, **more):
        asked.append(address)
        if address == contracts.NEWS_SEARCH:
            content = FEED.format(ENTRY.format("good.example/1", "Tue, 01 Dec 2026") + ENTRY.format("closed.example/2", "Wed, 02 Dec 2026")
                                  + ENTRY.format("old.example/3", "Sun, 01 Nov 2026"))
        else:
            content = PAGE
        failed = requests.HTTPError("403") if "closed" in address else None

        def check():
            if failed:
                raise failed
        return NS(content=content.encode(), raise_for_status=check)
    monkeypatch.setattr(contracts.requests, "get", get)
    passage, = contracts.press(NOVEMBER)
    assert asked == [contracts.NEWS_SEARCH, "https://good.example/1", "https://closed.example/2"]
    assert passage.startswith("[https://good.example/1] ") and "51달러로 10월(50달러)" in passage
    assert "99" not in passage and len(passage) < 650


def test_a_dead_news_search_stands_among_the_sources_and_the_question_is_asked_all_the_same(file, monkeypatch):
    def dead(month):
        raise requests.ConnectionError("down")
    monkeypatch.setattr(contracts, "press", dead)
    ai, log, prices = update('{"prices": {"2026-11": 51.0, "2026-10": 50.0}, "source": ""}')
    assert len(ai.asked) == 1 and prices["2026-11"] == 51.0
    source, = log.sources
    assert (source.name, source.health) == (contracts.SOURCE, "fail")


@pytest.mark.parametrize("prices, found", [
    ([8, 9, 10, 9], (2, True)), ([10, 8, 9, 10, 11, 9], (3, False)), ([8, 9, 10, 11], (0, False)), ([8, 9, 8, 7], (0, False)), ([9, 8], (0, False))])
def test_how_long_the_price_had_risen_before_its_first_fall(tmp_path, monkeypatch, prices, found):
    monkeypatch.setattr(contracts, "FILE", tmp_path / "prices.csv")
    rows = [f"2026-{n:02},{usd},2026-{n + 1:02}-01,https://a.example" for n, usd in enumerate(prices, 1)]
    contracts.FILE.write_text("\n".join([",".join(contracts.COLUMNS), *rows]) + "\n", encoding="utf-8")
    assert contracts.rises_before(D("2026-12-31")) == found
