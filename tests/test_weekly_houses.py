"""Headlines about the global analyst houses: the model copies, the code checks."""
import json
from datetime import datetime, timezone

import pytest

import weekly_world as world
from src.weekly import analysts, houses
from src.weekly.analysts import DOWNGRADED, PROFIT, RATING, SELL, TARGET
from src.weekly.collect import Log
from src.weekly.cost import Meter
from weekly_world import act, item

MORGAN, GOLDMAN = "Morgan Stanley", "Goldman Sachs"


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)


def row(n, house, stock, what, after, quote, before="", direction="unknown"):
    return dict(item=n, house=house, stock=stock, what=what, before=before, after=after, direction=direction, quote=quote)


def read(title, *rows, more=()):
    """What becomes of the answer to one headline. The rows name item 1."""
    news = [item(title, "2027-01-06"), *more]
    return houses.read(news, Meter(world.AI(houses=rows), sleep=lambda s: None))


def test_only_headlines_with_a_house_and_a_stock_are_shown():
    ai = world.AI()
    quiet = houses.read([item("DRAM prices rise"), item("Goldman Sachs hires a banker"), item("Micron opens a plant")], Meter(ai))
    assert quiet == [] and ai.asked == []                               # a quiet week costs nothing
    news = [item("Morgan Stanley on Micron and the weather", "2027-01-07"), item("골드만삭스, 삼성전자 목표가 하향", "2027-01-04"),
            item("DRAM prices rise"), item("UBS cuts Micron target", "2027-01-05", summary="<b>UBS</b> sees weaker demand.")]
    houses.read(news, Meter(ai, sleep=lambda s: None))
    (kind, text), = ai.asked
    assert kind == "houses" and [line.split(" | ")[:2] for line in text.splitlines()[1:]] == [
        ["1", "2027-01-05"], ["2", "2027-01-04"], ["3", "2027-01-07"]]  # those with a word for a step first
    assert "| UBS cuts Micron target | <b>UBS</b> sees weaker demand." in text


@pytest.mark.parametrize("title, stock, after, wanted", [
    ("Morgan Stanley cuts SK hynix target to 1.6 million won", "SK Hynix", "₩1,600,000", "₩1,600,000"),
    ("Morgan Stanley cuts SK Hynix target to ₩1.6M", "SK Hynix", "₩1,600,000", "₩1,600,000"),
    ("모건스탠리, SK하이닉스 목표가 160만원으로 하향", "SK Hynix", "₩1,600,000", "₩1,600,000"),
    ("모간스탠리 '30만9000원 삼성전자'", "Samsung", "₩309,000", "₩309,000"),
    ("Morgan Stanley: Samsung Electronics target 309,000 won", "Samsung", "₩309,000", "₩309,000"),
    ("Morgan Stanley lowers Micron price target to $1,000", "Micron", "$1,000", "$1,000"),
    ("Morgan Stanley slashes SK Hynix target by 38%", "SK Hynix", "-38%", "62%")])
def test_an_amount_must_stand_in_the_headline_in_any_notation(title, stock, after, wanted):
    quote = " ".join(title.split()[:4])
    got, = analysts.add(read(title, row(1, MORGAN, stock, TARGET, after, quote)), Log())
    assert (got.house, got.stock, got.after, got.day) == (MORGAN, stock, wanted, world.D("2027-01-06"))
    wrong = {"₩": "₩1,500,000", "$": "$900", "-": "-12%"}[after[0]]
    assert read(title, row(1, MORGAN, stock, TARGET, wrong, quote)) == []


@pytest.mark.parametrize("change", [
    dict(house=GOLDMAN), dict(stock="Micron"), dict(item=2), dict(item="x"), dict(quote="UBS cuts Samsung"), dict(quote="cuts"),
    dict(house="Unknown Partners"), dict(after="$1,600,000"), dict(after=""), dict(after="+20%"), dict(what=PROFIT),
    dict(stock="Memory"), dict(what=RATING, after="Hold"), dict(what="advice", after=SELL)])
def test_what_the_headline_does_not_say_is_left_out(change):
    title = "UBS cuts SK Hynix target to 1,600,000 won, 20% less"
    right = row(1, "UBS", "SK Hynix", TARGET, "₩1,600,000", "UBS cuts SK Hynix target")
    assert len(read(title, right)) == 1 and read(title, {**right, **change}) == []


def test_ratings_need_their_words():
    title = "Bernstein downgrades Micron to Market Perform from Outperform"
    quote = "Bernstein downgrades Micron"
    got, = read(title, row(1, "Bernstein", "Micron", RATING, "Market Perform", quote, before="Outperform"))
    assert (got.before, got.after) == ("Outperform", "Market Perform")
    got, = read(title, row(1, "Bernstein", "Micron", RATING, DOWNGRADED, quote, before="Buy"))
    assert (got.before, got.after) == ("", DOWNGRADED)                  # “Buy” does not stand there
    assert read(title, row(1, "Bernstein", "Micron", RATING, "Fairly nice", quote)) == []


def test_an_advice_to_sell_needs_two_publishers():
    """One paper alone may have made it from half a sentence."""
    first = "Morgan Stanley tells clients to sell chip stocks"
    says = lambda n: row(n, MORGAN, "Memory", "advice", SELL, "Morgan Stanley")
    other = item("'Sell chips, buy cloud': Morgan Stanley", "2027-01-06", source="Bloomberg")
    same = item("Morgan Stanley: time to sell chips", "2027-01-07")
    assert read(first, says(1)) == [] == read(first, says(1), says(2), more=[same])
    got = read(first, says(1), says(2), more=[other])
    assert {(a.house, a.stock, a.after) for a in got} == {(MORGAN, "Memory", SELL)}
    assert len(analysts.add(got, Log())) == 1                           # one warning, however many papers print it
    kind = "Morgan Stanley sees a good entry point in memory chips"
    assert read(kind, says(1), says(2), more=[item("Morgan Stanley likes memory chips", source="B")]) == []


def test_a_raise_below_the_last_known_target_is_no_cut():
    analysts.add([act("2026-10-01", "Bank of America", "$1,550", stock="Micron")], Log())
    title = "Bank of America raises Micron target to $1,100"
    said = row(1, "Bank of America", "Micron", TARGET, "$1,100", "Bank of America raises Micron", direction="up")
    got, = analysts.add(read(title, said), Log())
    assert (got.before, got.percent) == ("", None)


@pytest.mark.parametrize("day, hour, counts_for", [
    ("2027-01-08", 21, "2027-01-08"), ("2027-01-09", 9, "2027-01-08"), ("2027-01-10", 9, "2027-01-08"),
    ("2027-01-10", 20, "2027-01-11")])
def test_no_house_publishes_on_a_weekend(day, hour, counts_for):
    """On Sunday evening it is Monday in Korea."""
    story = item("UBS cuts Micron target", day)
    story.published = datetime.combine(world.D(day), datetime.min.time(), timezone.utc).replace(hour=hour)
    assert houses.chosen([story])[0].day.isoformat() == counts_for


def test_a_broken_answer_stops_nothing():
    class Cut(world.AI):
        def _answer(self, system, text):
            return "houses", self.text
    ai = Cut()
    good = json.dumps({"steps": [row(1, "UBS", "Micron", TARGET, "$900", "UBS cuts Micron")]})
    for ai.text, found in ((good[:-6], 1), ("no idea", 0), ("[]", 0), ('{"steps": "none"}', 0), ('{"steps": ["x"]}', 0)):
        assert len(houses.read([item("UBS cuts Micron target to $900")], Meter(ai, sleep=lambda s: None))) == found, ai.text


def test_the_question_stays_small():
    news = [item(f"UBS cuts Micron target, story {n}") for n in range(400)]
    assert len(houses.chosen(news)) == houses.MOST
    asked = houses.request(houses.chosen(news))
    assert asked["temperature"] == 0 and len(asked["system"]) < 5000 and set(houses.NAMES) >= {MORGAN, GOLDMAN}
