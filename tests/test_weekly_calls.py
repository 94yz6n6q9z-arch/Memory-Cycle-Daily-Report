"""What the texts say an analyst house has done must be on file."""
from dataclasses import replace
from datetime import date

import pytest

from src.weekly import analysts
from src.weekly.analysts import ALL, DOWNGRADED, PROFIT, RATING, TARGET, UPGRADED, Act, told
from src.weekly.calls import ADVICE, CUT, HOUSES, KINDS, LESS, MORE, RAISED, SELL, WARNED, on_file, unproven
from src.weekly.check import pared, problems
from src.weekly.model import FIRED, Crowd
from src.weekly.words import Said, Words, shorter
from test_weekly_check import december, one  # noqa: F401

DAY = date(2026, 12, 23)


def step(house, stock, what, before, after):
    return house, told(Act(DAY, house, stock, what, before, after))


STEPS = [step("Bernstein", "Micron", RATING, "Outperform", "Market Perform"), step("Bernstein", "Micron", TARGET, "$1,300", "$760"),
         step("Goldman Sachs", "Micron", RATING, "Neutral", "Buy"), step("Goldman Sachs", "SK Hynix", TARGET, "₩2,000,000", "₩1,800,000"),
         step("IBK", "Samsung", TARGET, "", "₩350,000"), step("Mirae Asset", "SK Hynix", PROFIT, "", "-12%"),
         ("Morgan Stanley", "SK Hynix: warned investors, target −38%"), ("Morgan Stanley", "Micron: warned investors, target −17%")]
HEADLINES = ["Micron downgraded to Sell as analyst warns memory boom could be nearing its peak",
             "Behind the dumping of Nanya: Citi's Micron downgrade was the key", "Citigroup raises Micron price target to $1,150",
             "Goldman downgrades Applied Materials to Neutral", "Hyperscalers to spend $1.7T in 2027, says Morgan Stanley's Serena Tang",
             "Nomura warns CXMT could flood the market", "노무라, 삼성전자 목표가 67만→50만원 하향", "KB증권, SK하이닉스 목표가 하향"]


@pytest.mark.parametrize("text, first", [
    # the headline of the test build of 29 December 2026: a private author had said Sell
    ("DDR5 spot slips below contract price as Morgan Stanley downgrades Micron to Sell", "Morgan Stanley, downgrades"),
    ("Morgan Stanley cuts Micron to Underweight.", "Morgan Stanley, cuts Micron to Underweight"),
    ("Morgan Stanley's Sell call on Micron stands.", "Morgan Stanley, Sell call"),
    ("Morgan Stanley rates Micron Sell.", "Morgan Stanley, rates Micron Sell"),
    ("Morgan Stanley cuts Samsung to Equal Weight.", "Morgan Stanley, cuts Samsung to Equal Weight"),
    ("Business Upturn reported Micron downgraded to Sell.", "downgraded"), ("Micron was rated Sell.", "rated Sell"),
    ("Micron was downgraded to Sell; Morgan Stanley sees $1.7T of capex.", "downgraded"),
    # one paper alone: Citi had only cut its target and kept its Buy
    ("Citi downgraded Micron.", "Citi, downgraded"), ("Bernstein and Citi downgraded Micron.", "Citi, downgraded"),
    # another rating, another stock, another direction
    ("Bernstein downgraded Micron to Sell.", "Bernstein, to Sell"), ("Bernstein downgraded Samsung.", "Bernstein, downgraded"),
    ("Goldman Sachs raised its SK Hynix target.", "Goldman Sachs, raised its SK Hynix target"),
    ("Citi raised its Samsung target.", "Citi, raised its Samsung target"), ("UBS upgraded SK Hynix to Buy.", "UBS, upgraded"),
    ("Samsung Securities cut its SK Hynix target.", "Samsung Securities, cut its SK Hynix target"),
    ("UBS cut its Micron profit estimate.", "UBS, cut its Micron profit estimate"),
    ("Goldman Sachs told investors to sell memory stocks.", "Goldman Sachs, told investors to sell"),
    ("Nomura told clients to sell chips.", "Nomura, told clients to sell"), ("Barclays warns of a peak in 2027.", "Barclays, warns"),
    ("UBS: Micron target cut.", "UBS, target cut"), ("Samsung Securities warned of a peak.", "Samsung Securities, warned")])
def test_a_step_that_is_not_on_file(text, first):
    assert unproven(text, STEPS, HEADLINES)[0] == first


@pytest.mark.parametrize("text", [
    "Bernstein downgraded Micron to Market Perform and cut its target to $760.", "Micron was downgraded by Bernstein.",
    "Goldman Sachs upgraded Micron to Buy but lowered its SK Hynix target.", "Goldman Sachs: SK Hynix target cut by 10%.",
    "After Goldman Sachs' SK Hynix target cut Micron falls.",
    "Mirae Asset cut its SK Hynix profit estimate by 12%.",
    # within a year, as the writer is told of the two leaders
    "Morgan Stanley warned investors to sell memory stocks.", "Morgan Stanley (warned investors, target −17%) has turned.",
    "Morgan Stanley and Goldman Sachs have both cut their targets.",
    # a headline says it, and it is no rating of the three stocks
    "Citi raised its Micron target to $1,150.", "Goldman Sachs downgraded Applied Materials.", "Nomura warns that CXMT could flood the market.",
    "Nomura cut its Samsung target to ₩500K.", "KB Securities cut its SK Hynix target.",
    # somebody else does it
    "Goldman Sachs cut its SK Hynix target after Samsung warned of a weak quarter.", "Citi says Micron raised its sales target.",
    "Goldman Sachs cut its SK Hynix target after TrendForce warned of falling prices.",
    # no step of a house
    "Morgan Stanley sees $1.7T of capex in 2027.", "Citi kept its Buy on Micron.", "TrendForce downgraded its forecast for Samsung.",
    "Samsung cut its DRAM output to lift prices.", "Samsung cuts prices to hold its share.", "Samsung cuts HBM4 time to market.",
    "Samsung upgrades its Pyeongtaek line for HBM4E.", "Micron raised its sales target to $30B.", "Moody's downgraded Samsung.",
    "The tape alarm stays at 3, SELL, as SK Hynix is 61% below its high.",
    "Hana keeps SK Hynix at Buy with a ₩2,800,000 target despite trimming its forecasts."])
def test_a_step_on_file_or_in_a_headline(text):
    assert unproven(text, STEPS, HEADLINES) == []


@pytest.mark.parametrize("wanted, act", [
    ({DOWNGRADED}, (RATING, "Buy", "Hold")), ({DOWNGRADED}, (RATING, "Buy", DOWNGRADED)), ({DOWNGRADED, SELL}, (RATING, "Buy", "Sell")),
    ({UPGRADED}, (RATING, "Hold", "Buy")), ({UPGRADED}, (RATING, "Hold", UPGRADED)), ({CUT}, (TARGET, "$1,300", "$760")),
    ({CUT}, (TARGET, "100%", "57%")), ({RAISED}, (TARGET, "$760", "$1,300")), ({LESS}, (PROFIT, "", "-12%")),
    ({MORE}, (PROFIT, "", "+12%")), ({ADVICE, WARNED}, (analysts.ADVICE, "", analysts.SELL))])
def test_the_words_of_the_memory_are_understood(wanted, act):
    """`told` and `in_words` write the steps, KINDS has to read them."""
    kinds = lambda text: {kind for kind, rule in KINDS.items() if rule.search(text)}
    what, before, after = act
    assert kinds(told(Act(DAY, "UBS", ALL if what == analysts.ADVICE else "Micron", *act))) == wanted
    if wanted & {UPGRADED, RAISED, MORE}:
        return
    size = {TARGET: -42.0, PROFIT: -12.0}.get(what, after)
    assert kinds(f"Micron: {analysts.in_words({what: size})}") == wanted


def test_every_house_is_known_by_its_name():
    assert {"Morgan Stanley", "Goldman Sachs", "BNK", "Samsung Securities", "Mirae Asset", "Korea Investment"} <= set(HOUSES)
    assert HOUSES["Samsung Securities"].search("삼성증권") and not HOUSES["Samsung Securities"].search("Samsung cut")
    assert not any(rule.search("Samsung, SK Hynix and Micron raise CapEx, says TrendForce. 삼성전자, SK하이닉스") for rule in HOUSES.values())


def test_the_leaders_of_the_year_are_on_file(december):
    crowds = [Crowd("Micron", FIRED, ["Morgan Stanley"], 31, {"Morgan Stanley": "warned investors, target −17%", "Goldman Sachs": ""}, "")]
    report = replace(december[0], steps=[("UBS", DAY, "cut its Micron target by 5%")], crowds=crowds)
    assert on_file(report) == [("UBS", "cut its Micron target by 5%"), ("Morgan Stanley", "Micron: warned investors, target −17%")]


def test_the_false_headline_loses_only_its_false_part(december):
    news = [replace(n, title={1: HEADLINES[0], 2: HEADLINES[4]}.get(n.number, ""), why="") for n in december[0].news]
    report = replace(december[0], news=news, steps=[], crowds=[])
    given = f"Morgan Stanley (warned investors, target −17%) SK Hynix Micron Samsung {' '.join(n.title for n in news)}"
    words = Words("DDR5 spot slips below contract price as Morgan Stanley downgrades Micron to Sell", [])
    assert "on file" in problems(report, words, given)[0].what
    assert pared(report, words, given).headline == "DDR5 spot slips below contract price."


def test_the_news_item_must_be_named_with_the_text(december):
    news = [replace(n, title=HEADLINES[2] if n.number == 1 else "", why="") for n in december[0].news]
    report, text = replace(december[0], news=news, steps=[], crowds=[]), "Citi raised its Micron target to $1,150."
    of_house = lambda *numbers: [w for w in one(report, text, news=numbers, given="Citi 1,150") if "on file" in w]
    assert of_house(1) == [] and of_house(2) == ["no step of an analyst house on file: “Citi, raised its Micron target”"]


def test_only_before_a_name_a_sentence_is_cut_at_as():
    assert shorter("Prices slip as Micron cuts output") == ["Prices slip."]
    assert shorter("Prices fell as much as 5% while demand held") == []


def test_an_upgrade_limit_is_no_step_of_an_analyst_house():
    """Two previews lost the news on the Chinese plants of Samsung and SK Hynix to this word."""
    for text in ("Samsung and SK Hynix China plants face upgrade limits.", "US rules bring SK Hynix upgrade restrictions in Wuxi.",
                 "Samsung delays its upgrade plans."):
        assert unproven(text, [], []) == [], text
    assert unproven("An upgrade of Micron lifted the stock.", [], []) == ["upgrade"]
