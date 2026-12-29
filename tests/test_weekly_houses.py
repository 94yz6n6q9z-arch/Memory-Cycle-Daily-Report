"""Headlines about the global analyst houses: the model copies, the code checks."""
import json
import re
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
    ("Morgan Stanley cuts SK hynix target to 1.6 million won", "SK Hynix", "1.6 million won", "₩1,600,000"),
    ("Morgan Stanley cuts SK Hynix target to ₩1.6M", "SK Hynix", "₩1.6M", "₩1,600,000"),
    ("모건스탠리, SK하이닉스 목표가 160만원으로 하향", "SK Hynix", "160만원", "₩1,600,000"),
    ("모건스탠리, SK하이닉스 목표가 160만원으로 하향", "SK Hynix", "₩1,600,000", "₩1,600,000"),
    ("모간스탠리 '30만9천원 삼성전자'", "Samsung", "30만9천원", "₩309,000"),
    ("모간스탠리 '30만9000원 삼성전자'", "Samsung", "30만9000", "₩309,000"),
    ("모간스탠리 \"46만전자 간다\" 삼성전자", "Samsung", "46만전자", "₩460,000"),
    ("Morgan Stanley: Samsung Electronics target 309,000 won", "Samsung", "309,000 won", "₩309,000"),
    ("Morgan Stanley lowers Micron price target to $1,000", "Micron", "$1,000", "$1,000"),
    ("Micron Technology (NASDAQ:MU) Price Target Cut to $950.00 by Analysts at Morgan Stanley", "Micron", "$950.00", "$950"),
    ("Morgan Stanley Cuts Micron (NASDAQ:MU) Price Target to $1,200.00", "Micron", "$1,200.00", "$1,200"),
    ("Morgan Stanley lowers Micron price target to 1000 from 1200", "Micron", "1000", "$1,000"),
    ("모건스탠리 하이닉스 ADR 목표가 330달러→300달러", "SK Hynix", "300달러", "$300"),
    ("Morgan Stanley slashes SK Hynix target by 38%", "SK Hynix", "-38%", "62%"),
    ("Morgan Stanley slashes SK Hynix target by 38%", "SK Hynix", "38%", "62%")])
def test_an_amount_is_copied_by_the_model_and_converted_here(title, stock, after, wanted):
    """The model made ₩2,300,000 of 23만원 in a trial. It may no longer convert anything."""
    got, = analysts.add(read(title, row(1, MORGAN, stock, TARGET, after, "", direction="down")), Log())
    assert (got.house, got.stock, got.after, got.day) == (MORGAN, stock, wanted, world.D("2027-01-06"))
    for wrong in ("₩16,000,000", "150만원", "$900", "-12%", "", "unknown", "260만→160만원"):
        assert read(title, row(1, MORGAN, stock, TARGET, wrong, "", direction="down")) == [], wrong


def test_the_old_amount_counts_only_if_it_stands_there_too():
    title = "모건스탠리, SK하이닉스 목표가 260만→160만원"
    got = lambda before: read(title, row(1, MORGAN, "SK Hynix", TARGET, "160만원", "", before=before))[0].before
    assert (got("260만"), got("300만"), got("160만원"), got("")) == ("₩2,600,000", "", "", "")


@pytest.mark.parametrize("title, after, there", [
    ("Argus Cuts Micron Stock Target by $300 and Still Says Buy", "$300", False),                       # December 2026
    ("MU Stock Downgraded, Price Target Cut By Almost $1,000: BNP Paribas Flags 2028 Risks", "$1,000", False),
    ("Raymond James Adjusts Price Target on Micron Technology to $990 From $1,500", "$1,500", False),
    ("Raymond James Adjusts Price Target on Micron Technology to $990 From $1,500", "$990", True),
    ("Argus cuts Micron target by $300 to $1,200", "$1,200", True),
    ("Micron target cut to $300 by Argus, by $300 less than before", "$300", True)])
def test_the_size_of_a_cut_and_the_old_target_are_no_new_target(title, after, there):
    house = next(name for name, words in houses.NAMES.items() if re.search(words, title, re.I))
    assert len(read(title, row(1, house, "Micron", TARGET, after, "", direction="down"))) == there


@pytest.mark.parametrize("change", [
    dict(house=GOLDMAN), dict(stock="Micron"), dict(item=2), dict(item="x"), dict(house="Unknown Partners"),
    dict(after="$1,600,000"), dict(after=""), dict(after="+20%"), dict(what=PROFIT), dict(stock="Memory"),
    dict(what=RATING, after="Hold"), dict(what=RATING, after=DOWNGRADED), dict(what="advice", after=SELL, quote="cuts"),
    dict(what="advice", after=SELL, quote="UBS cuts Samsung"), dict(what="advice", after="buy")])
def test_what_the_headline_does_not_say_is_left_out(change):
    title = "UBS cuts SK Hynix target to 1,600,000 won, 20% less"
    right = row(1, "UBS", "SK Hynix", TARGET, "1,600,000 won", "UBS cuts SK Hynix target")
    assert len(read(title, right)) == 1 and read(title, {**right, **change}) == []


def test_ratings_need_their_words():
    title = "Bernstein downgrades Micron to Market Perform from Outperform"
    said = lambda after, title=title, **more: read(title, row(1, "Bernstein", "Micron", RATING, after, "", **more))
    got, = said("Market Perform", before="Outperform")
    assert (got.before, got.after) == ("Outperform", "Market Perform")
    assert said("Market Perform", before="Buy")[0].before == ""         # “Buy” does not stand there
    assert said("Fairly nice") == []


@pytest.mark.parametrize("title, after, before, wanted", [
    ("번스타인, 마이크론 투자의견 '시장수익률'로 하향", "시장수익률", "", ("", "Market Perform")),      # December 2026
    ("번스타인, 마이크론 투자의견 매수→중립 하향", "중립", "매수", ("Buy", "Neutral")),
    ("번스타인, 마이크론 투자의견 '비중 확대'로 상향", "비중 확대", "", ("", "Overweight")),
    ("번스타인, 마이크론 투자의견 매수 유지", "매수", "", ("", "Buy")),
    ("번스타인, 마이크론 투자의견 중립", "매도", "", None)])
def test_korean_ratings_are_kept_in_english(title, after, before, wanted):
    got = read(title, row(1, "Bernstein", "Micron", RATING, after, "", before=before))
    assert [(a.before, a.after) for a in got] == ([wanted] if wanted else [])


def test_a_won_target_in_dollars_is_none_for_the_new_york_share():
    """May 2026: “Nomura Lifts Samsung, SK Hynix Targets to $2,684 and $395”, which were ₩4,000,000 and ₩590,000."""
    said = lambda amount: read(f"Nomura cuts SK Hynix target to {amount}", row(1, "Nomura", "SK Hynix", TARGET, amount, ""))
    assert [a.after for a in said("$2,684")] == ["$2,684"]              # nothing to compare it with
    analysts.add([act("2026-08-04", house, f"${n}") for house, n in (("Stifel", 240), ("Cantor Fitzgerald", 300))], Log())
    assert said("$2,684") == [] and said("$601") == []
    assert [a.after for a in said("$220")] == ["$220"] and [a.after for a in said("$600")] == ["$600"]


@pytest.mark.parametrize("title, after, direction, wanted", [
    ("번스타인, 마이크론 목표가 42%↓·투자의견 하향", "Market Perform", "down", DOWNGRADED),       # a Korean paper, English words
    ("Bernstein cuts Micron rating as memory stocks slide", DOWNGRADED, "down", DOWNGRADED),
    ("Bernstein lifts Micron to buy", "Buy", "up", "Buy"), ("Bernstein upgrades Micron", "Outperform", "up", "upgraded"),
    ("Bernstein steps back from Micron as Wall Street splits", DOWNGRADED, "down", None),       # August 2026: nothing had changed
    ("Bernstein lowers Micron target, keeps its view", DOWNGRADED, "down", None),
    ("Bernstein cuts Micron target to $900", "Hold", "down", None), ("Bernstein on Micron", "Hold", "same", None)])
def test_a_changed_rating_must_be_said(title, after, direction, wanted):
    rows = [row(n, "Bernstein", "Micron", RATING, after, "", direction=direction) for n in (1, 2)]
    got = read(title, *rows, more=[item(title, "2027-01-07", source="Bloomberg")])
    assert [a.after for a in got] == ([wanted] * 2 if wanted else [])
    assert len(analysts.add(got, Log())) == bool(wanted)                # one step, however many papers print it


def test_a_downgrade_without_the_new_rating_needs_two_publishers():
    """Test build of 29 December 2026: Citi had cut its target and kept its Buy, a translated headline said “downgrade”."""
    title = "Behind the “Golden Mother” Dumping Nanya Tech: Citi's Micron Downgrade Was the Key"
    says = lambda n, after=DOWNGRADED, stock="Micron": row(n, "Citi", stock, RATING, after, "Micron Downgrade", direction="down")
    other = lambda text: item(text, "2027-01-06", source="Bloomberg")
    assert read(title, says(1)) == [] == read(title, says(1), says(2), more=[item(title, "2027-01-07")])
    assert len(read(title, says(1), says(2), more=[other("Citi downgrades Micron")])) == 2
    assert read(title, says(1), says(2, stock="Samsung"), more=[other("Citi downgrades Samsung")]) == []
    named, = read(title, says(1), says(2, "Neutral"), more=[other("Citi downgrades Micron to Neutral")])
    assert (named.after, named.source) == ("Neutral", "Bloomberg")      # who names the new rating needs no second one


def test_a_step_reported_by_an_unknown_website_needs_a_second_one():
    """It need not give the amount: of all papers that had Goldman's cuts of 23 November 2026 only a small one did."""
    says = row(1, GOLDMAN, "SK Hynix", TARGET, "200만원", "하향")
    story = lambda title, site: item(title, "2027-01-06", source=site)
    first = story("골드만삭스, SK하이닉스 목표주가 350만→200만원 하향", "이코노미블록")
    kept = lambda *others: [(a.after, a.source) for a in houses.accepted([says], houses.chosen([first, *others]))]
    same = story("Goldman cuts SK Hynix target", "이코노미블록")
    raised, other = story("Goldman raises SK Hynix target", "Reuters"), story("Goldman cuts Samsung target", "Reuters")
    assert kept() == [] == kept(same) == kept(raised) == kept(other) == kept(story("UBS cuts SK Hynix target", "Reuters"))
    assert kept(story("Goldman Sachs Slashes Samsung, SK Hynix Price Targets", "BigGo Finance")) == [("₩2,000,000", "이코노미블록")]
    assert kept(story("골드만삭스, 삼전닉스 목표주가 하향", "지방신문")) == [("₩2,000,000", "이코노미블록")]


def test_a_warning_needs_two_publishers():
    """One paper alone may have made it from half a sentence."""
    first = "Morgan Stanley tells clients to sell chip stocks"
    says = lambda n: row(n, MORGAN, "Memory", "advice", SELL, "Morgan Stanley")
    other = item("'Sell chips, buy cloud': Morgan Stanley", "2027-01-06", source="Bloomberg")
    same = item("Morgan Stanley: time to sell chips", "2027-01-07")
    assert read(first, says(1)) == [] == read(first, says(1), says(2), more=[same])
    got = read(first, says(1), says(2), more=[other])
    assert {(a.house, a.stock, a.after) for a in got} == {(MORGAN, "Memory", SELL)}
    assert len(analysts.add(got, Log())) == 1                           # one warning, however many papers print it
    early = "How the chip trade has come to resemble silver — a warning from Morgan Stanley’s Wilson"     # 29 June 2026
    final = item("Morgan Stanley's Wilson: the semiconductor sector may be experiencing its final rally", "2027-01-07", source="Moomoo")
    assert len(read(early, says(1), says(2), more=[final])) == 2
    kind = "Morgan Stanley sees a good entry point in memory chips"
    assert read(kind, says(1), says(2), more=[item("Morgan Stanley likes memory chips", source="B")]) == []


def test_a_raise_below_the_last_known_target_is_no_cut():
    analysts.add([act("2026-10-01", "Bank of America", "$1,550", stock="Micron")], Log())
    title = "Bank of America raises Micron target to $1,100"
    said = row(1, "Bank of America", "Micron", TARGET, "$1,100", "", direction="up")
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
    good = json.dumps({"steps": [row(1, "UBS", "Micron", TARGET, "$900", "")]})
    for ai.text, found in ((good[:-6], 1), ("no idea", 0), ("[]", 0), ('{"steps": "none"}', 0), ('{"steps": ["x"]}', 0)):
        assert len(houses.read([item("UBS cuts Micron target to $900")], Meter(ai, sleep=lambda s: None))) == found, ai.text


def test_a_busy_week_is_asked_in_parts():
    """Every headline keeps its own number, and the two publishers of a warning may stand in different parts."""
    news = [item(f"UBS cuts Micron target, story {n}", "2027-01-06") for n in range(houses.MOST)]
    news += [item("Morgan Stanley tells clients to sell chip stocks", "2027-01-07"),
             item("'Sell chips', says Morgan Stanley", "2027-01-05", source="Bloomberg")]
    says = lambda n: row(n, MORGAN, "Memory", "advice", SELL, "Morgan Stanley")
    ai = world.AI(houses=[says(1), says(houses.MOST + 2)])          # the newest comes first
    got = houses.read(news, Meter(ai, sleep=lambda s: None))
    assert ai.kinds() == ["houses", "houses"] and {a.source for a in got} == {"Reuters", "Bloomberg"}
    lines = [text.splitlines() for _, text in ai.asked]
    assert sorted(len(x) - 1 for x in lines) == [2, houses.MOST]
    numbers = [int(line.split(" | ")[0]) for x in lines for line in x[1:]]
    assert sorted(numbers) == list(range(1, houses.MOST + 3))


def test_the_question_stays_small():
    news = [item(f"UBS cuts Micron target, story {n}") for n in range(700)]
    assert len(houses.chosen(news)) == houses.MOST * houses.QUESTIONS
    asked = houses.request(houses.chosen(news)[:houses.MOST])
    assert asked["temperature"] == 0 and len(asked["system"]) < 5000 and set(houses.NAMES) >= {MORGAN, GOLDMAN}
