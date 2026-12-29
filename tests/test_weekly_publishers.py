"""Whose word counts: a list of publishers in place of every website Google finds."""
import pytest

from src.weekly import publishers
from src.weekly.collect import KOREAN_PAPERS


@pytest.mark.parametrize("name, sure, known", [
    ("Reuters", True, True), ("Bloomberg.com", True, True), ("The Korea Herald", True, True), ("CNBC Technology", True, True),
    ("Korea Herald National", True, True), ("mk.co.kr", True, True), ("THE ELEC, Korea Electronics Industry Media", True, True),
    ("DRAMeXchange Weekly Research", True, True), ("SEC Form 4", True, True), ("Tom's Hardware RAM", True, True),
    ("Yahoo Finance UK", False, True), ("finance.biggo.com", False, True), ("Investing.com Nigeria", False, True),
    ("Seeking Alpha", False, True), ("TheStreet", False, True), ("24/7 Wall St.", False, True), ("igor´sLAB", False, True),
    ("JournalArta", False, False), ("Business Upturn", False, False), ("shattered.io", False, False),
    ("Stocktwits", False, False), ("TradingKey", False, False), ("scanx.trade", False, False), ("Mashable India", False, False),
    ("The Guardian Nigeria News", False, False), ("Information Week", False, False), ("semivision", False, False),
    ("news.com.au", False, False), ("", False, False),
])
def test_two_groups_and_the_rest(name, sure, known):
    assert (publishers.sure(name), publishers.known(name)) == (sure, known)


def test_one_publisher_has_many_names():
    assert publishers.one("Yahoo Finance UK") == publishers.one("finance.yahoo.com") == publishers.one("Yahoo! Finance Canada")
    assert publishers.one("BigGo Finance") == publishers.one("finance.biggo.com") != publishers.one("Bloomberg.com")
    assert publishers.one("JournalArta") != publishers.one("Business Upturn")


def test_no_name_stands_there_twice_or_for_nothing():
    first, second = publishers.FIRST.split(), publishers.SECOND.split()
    assert len({*first, *second}) == len(first) + len(second)
    for name in second:
        assert not publishers.SURE.match(name.rstrip("=")), name
    for name in (*first, *second):
        assert publishers.known(name.rstrip("=")), name


def test_every_korean_paper_is_on_the_list():
    assert not [name for name in KOREAN_PAPERS.values() if not publishers.known(name)]


def test_what_the_report_reads_itself_needs_no_second_publisher():
    """Figures and filings the code fetches at their origin, under the names stories.py and dram.py give them."""
    for name in ("Finnhub", "SEC Form 4", "Korean filing (DART)", "TrendForce DRAM Spot (price table)", "TrendForce", "DRAMeXchange"):
        assert publishers.sure(name), name
