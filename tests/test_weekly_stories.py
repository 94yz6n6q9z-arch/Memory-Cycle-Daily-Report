"""From everything collected to numbered, dated pieces of evidence."""
import json
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import stories
from src.weekly.collect import Beat, Sale, keys
from src.weekly.cost import Meter
from src.weekly.model import NOT_FIRED
from weekly_world import D, NOW, WEEK, item


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    world.enter(tmp_path, monkeypatch)
    return tmp_path


def read(news, **ai):
    return stories.read_news(world.harvest(news=news), Meter(world.AI(**ai), sleep=lambda s: None))


def test_a_memory_story_that_names_no_company_is_read():
    """F23: the daily report throws such headlines away unread."""
    law = item("Congress passes chip export controls", source="Axios")
    found = read([law, item("Local bakery wins award")], topics={"export": ["t1_competitor_dynamics", "made_up"]})
    assert [(s.title, s.source, s.day) for s in found] == [("Congress passes chip export controls", "Axios", D("2027-01-05"))]
    assert found[0].signals == ["t1_competitor_dynamics"] and found[0].note.startswith("Says:") and found[0].printable


def test_low_scores_are_dropped_and_the_best_stay(monkeypatch):
    monkeypatch.setattr(stories, "BEST", 2)
    found = read([item("DRAM one"), item("DRAM two"), item("DRAM three"), item("DRAM four")],
                 scores={"one": 2, "two": 9, "three": 5, "four": 7})
    assert [(s.title, s.score) for s in found] == [("DRAM two", 9), ("DRAM four", 7)]


def test_a_story_about_a_chinese_rival_is_always_read(monkeypatch):
    """The first trial missed that the US took CXMT off its list of military companies: the story had a score of 6."""
    monkeypatch.setattr(stories, "BEST", 2)
    asked = world.AI(scores={"one": 9, "two": 8, "CXMT": 1})
    news = [item("DRAM one"), item("DRAM two"),
            item("US removes CXMT from Pentagon's list of Chinese military companies", source="Reuters")]
    found = stories.read_news(world.harvest(news=news), Meter(asked, sleep=lambda s: None))
    assert [(s.source, s.score) for s in found] == [("Reuters", stories.SURE), ("Reuters", 9)]
    assert "US removes CXMT" not in next(text for kind, text in asked.asked if kind == "score")    # nothing to ask about
    for name in ("ChangXin", "YMTC", "Yangtze Memory's", "cxmt"):
        assert stories.POLITICS.search(f"{name} doubles output")
    assert not stories.POLITICS.search("Changxing prices rise")


@pytest.mark.parametrize("title, always", [
    ("Trump says he will let export control bill become law without his signature", True),
    ("Seoul shares fall over 2% on chip export curb woes", True), ("SK Hynix Stocks Slide on Trump’s Chip-Bill Flip", True),
    ("Kospi sinks 2.1% as US chip bill weighs on Asian stocks", True), ("How will US curbs hit the chips of Nvidia?", True),
    ("US grants SK Hynix an export licence for Wuxi", True), ("Korean exports of ships rise", False),
    ("Chip makers build in Texas", False), ("The act ends after three hours", False)])
def test_news_of_the_chip_export_rules_are_always_read(title, always):
    """They got scores of 3 to 7. The second trial had only the date on which the law of December 2026 comes into force."""
    assert bool(stories.POLITICS.search(title)) is always


def test_a_law_reaches_the_writer_although_the_sorting_step_throws_it_out(monkeypatch):
    """“If an item is not directly about memory, discard it”: so the chip export law was missing in the eleventh preview."""
    class Sorts(world.AI):
        def _answer(self, system, text):
            kind, answer = super()._answer(system, text)
            if kind == "sort":
                answer["relevant_news"] = [r for r in answer["relevant_news"] if "DRAM" in r["note"]]
            return kind, answer
    news = [item("Trump says he will let export control bill become law", "2027-01-04", source="CNBC Technology", summary="It bars chip tools."),
            item("Seoul shares fall on chip curbs", "2027-01-06", source="Korea Herald Business"), item("DRAM prices slip", "2027-01-05"),
            item("SSD maker sponsors a race", "2027-01-05")]
    ai = Sorts(scores={"SSD": 9}, topics={"DRAM": ["t1_spot_decline"]})
    found = {s.title: s for s in stories.read_news(world.harvest(news=news), Meter(ai, sleep=lambda s: None))}
    law, wrap, prices, race = (found[n.title] for n in news)
    assert (law.printable, wrap.printable, prices.printable, race.printable) == (True, True, True, False)
    assert law.score > wrap.score == stories.SURE and law.note == law.own == "It bars chip tools."
    assert [n.title for n in stories.printed([wrap, law, prices], D("2027-01-09"), limit=2)] == [prices.title, law.title]


def test_a_note_that_says_what_an_amount_is_for_needs_the_headline(monkeypatch):
    class Sorts(world.AI):
        def _answer(self, system, text):
            kind, answer = super()._answer(system, text)
            if kind == "sort":
                for row in answer["relevant_news"]:
                    row["note"] = "Micron locked in $172 billion capex commitment."
            return kind, answer
    news = [item("Wall Street fears the cycle, but Micron just locked in $172 billion", "2027-01-05"),
            item("Micron's capex plan grows to $172 billion for DRAM", "2027-01-05")]
    open_one, plain_one = (next(s for s in stories.read_news(world.harvest(news=news), Meter(Sorts(), sleep=lambda s: None))
                                if s.title == n.title) for n in news)
    assert open_one.note == open_one.title and plain_one.note == "Micron locked in $172 billion capex commitment."


def test_a_headline_that_hides_who_it_is_reaches_nobody(monkeypatch):
    """A town loses grants. The note said “Samsung, SK Hynix lose government grants”, and it came through two checks."""
    news = [item("Samsung and SK hynix Filled the Coffers; Now This Place Will Lose Government Grants", "2027-01-05"),
            item("This AI Memory Stock Rose 9%", "2027-01-05", summary="Micron shares rose on orders for HBM."),
            item("SK hynix says this year brings more HBM", "2027-01-05"),
            item("Amazon: Wall Street Wants Memory Spending Cuts-I Don't (NASDAQ:AMZN)", "2027-01-05", summary="Amazon keeps its HBM plans."),
            item("“I don't see a memory bubble,” says Micron's CEO", "2027-01-05")]
    place, stock, year, author, chief = (next(s for s in stories.read_news(world.harvest(news=news), Meter(world.AI(), sleep=lambda s: None))
                               if s.title == n.title) for n in news)
    assert (place.printable, stock.printable, year.printable, author.printable, chief.printable) == (False, True, True, False, True)
    assert place.note == place.title and stock.note == "Micron shares rose on orders for HBM." and year.note != year.title


def test_a_story_carries_the_words_of_its_source(monkeypatch):
    feed = item("DRAM prices slip", source="Korea Herald", summary="Spot prices fell 3 percent on Monday, traders said.")
    google = item("DRAM prices slip again - Reuters", source="Google News (DDR5)", summary="DRAM prices slip again Reuters")
    found = {s.title: s for s in stories.read_news(world.harvest(news=[feed, google]), Meter(world.AI(), sleep=lambda s: None))}
    assert found["DRAM prices slip"].own == feed.summary and found["DRAM prices slip again"].own == ""
    assert found["DRAM prices slip"].note == "Says: DRAM prices slip"                   # of the sorting step
    printed = stories.printed(list(found.values()), D("2027-01-09"))
    assert {n.title: n.own for n in printed} == {t: s.own for t, s in found.items()}


def test_a_call_carries_its_figures_and_quotes():
    call = {"source_type": "earnings_transcript", "source_id": "Yahoo Finance / SK Hynix / 2027-01-28", "raw_url": "https://y.example",
            "published_date_iso": "2027-01-28", "key_metrics": {"revenue": "₩97.5T"}, "key_quotes": ["We keep our plan."],
            "signal_relevance": ["t4_guidance_cuts"]}
    story = stories.from_document(call, {})
    assert "₩97.5T" in story.own and "We keep our plan." in story.own and len(story.own) <= stories.OWN


def test_events_are_logged_once_with_the_day_of_the_article():
    won = {"HBM output": {"competitor_signals": {"cxmt_oem_mainstream_win": "Dell"}}}
    news = [item("SK Hynix raises HBM output", "2027-01-04")]
    read(news, events=won)
    log = Path("state/extraction_log_2027-01-08.jsonl")
    entry, = map(json.loads, log.read_text().splitlines())
    assert entry["published_date_iso"].startswith("2027-01-04")
    log.rename("state/extraction_log_2027-01-02.jsonl")
    read(news, events=won)
    assert not log.exists()                                 # known from the week before


# ---------------------------------------------------- documents and filings

def document(company="Micron", day="2026-12-22", **more):
    return {"source_id": f"Motley Fool / {company} / {day}", "source_type": "earnings_transcript",
            "published_date_iso": day, "title": "FQ1 2027", "raw_url": "https://fool.example/mu",
            "key_quotes": ["We are sold out.", "Prices hold.", "Third."], "key_metrics": {"capex": 24},
            "signal_relevance": ["t2_ltas_signed", "unknown"], **more}


def test_a_call_is_dated_by_the_results_not_by_the_day_it_went_online():
    story = stories.from_document(document(), {"MU": [D("2026-12-17"), D("2027-03-18")]})
    assert (story.title, story.source, story.day) == ("Micron: earnings call", "Motley Fool", D("2026-12-17"))
    assert story.note == "“We are sold out.” / “Prices hold.”" and story.signals == ["t2_ltas_signed"]
    assert json.loads(story.facts)["key_metrics"] == {"capex": 24} and story.printable
    assert stories.from_document(document(), {}).day == D("2026-12-22")
    assert stories.from_document(document(), {"MU": [D("2026-09-24")]}).day == D("2026-12-22")


def test_a_broker_note_keeps_its_own_day_and_title():
    note = document("Mirae", "2027-01-05", source_type="korean_broker_pdf", source_id="Mirae Asset / 2027-01-05",
                    title="[Semiconductors] Outlook", raw_url="")
    story = stories.from_document(note, {})
    assert (story.title, story.source, story.day, story.printable) == (
        "[Semiconductors] Outlook", "Mirae Asset", D("2027-01-05"), False)


def test_the_newest_call_of_each_cloud_company_is_always_there(folder):
    def put(company, day, name=""):
        target = folder / "state" / "digests" / day
        target.mkdir(parents=True, exist_ok=True)
        (target / f"transcript_{company}_{day}{name}.json").write_text(json.dumps(document(company, day)))
    put("Amazon", "2026-07-30")
    put("Amazon", "2026-10-29")
    put("Amazon", "2026-10-30")                             # the same call from a second source
    put("Amazon", "2027-01-04", "_GAP")
    put("Meta", "2026-07-22")                               # older than a quarter
    assert [(s.title, s.day) for s in stories.cloud_calls(WEEK.end, {})] == [
        ("Amazon: earnings call", D("2026-10-29")), ("Amazon: earnings call", D("2026-10-30"))]


def test_share_sales_and_korean_filings_become_evidence():
    row = lambda name, material, day="20270105": {"report_nm": name, "flr_nm": "Kim", "is_material": material,
                                                  "rcept_dt": day, "url": "https://dart.example/1"}
    new, old, long_ago = (Sale(name, D(day), D(filed), 28_545, 25_690_500.0) for name, day, filed in (
        ("Scott Deboer", "2027-01-05", "2027-01-07"), ("Ann Older", "2026-12-21", "2026-12-23"),
        ("Bob Summer", "2026-08-18", "2026-08-20")))
    found = stories.from_filings(world.harvest(sales=[new, old, long_ago],
        disclosures={"tickers": {"SK_Hynix": {"disclosures": [row("Minor", False), row("Officer shares", True), row("Bad", True, "")]}}}))
    title = "Scott Deboer sold Micron shares for $25.7M on 5 Jan"
    assert [s.title for s in found] == [title, "Ann Older sold Micron shares for $25.7M on 21 Dec",
                                        "SK Hynix: Officer shares (Kim)", "SK Hynix: Minor (Kim)"]
    assert all(s.signals == ["t2_insider_sales"] for s in found) and [s.printable for s in found] == [True, False, False, False]
    assert found[0].day == D("2027-01-07") and found[0].note == "28,545 shares at $900 on average"
    again = stories.from_filings(world.harvest(sales=[new]), keys(title, ""))
    assert not again[0].printable               # the reader knows it from the last report


def test_results_against_estimates_are_evidence_once():
    harvest = world.harvest(beats=[Beat("Micron", D("2027-01-05"), 39.93, 38.5), Beat("SK Hynix", D("2026-10-28"), 7.0, 7.5)])
    new, old = stories.from_results(harvest, WEEK.after)
    assert new.title == "Micron earned 39.93 per share in its last quarter, 3.7% more than the 38.50 analysts expected"
    assert "6.7% less than the 7.50" in old.title and new.signals == ["t3_eps_miss_guidance"]
    assert [s.standing for s in (new, old)] == [False, True] and not new.printable        # a figure, no article


# ------------------------------------------------------------ for the writer

def test_what_decided_a_change_is_always_printed():
    old = stories.Story("Old call", "Fool", "https://a/0", D("2026-10-29"), printable=False)
    many = [stories.Story(f"n{n}", "S", f"https://a/{n}", D("2027-01-05"), score=n % 10) for n in range(100)]
    hidden = stories.Story("table", "S", "https://a/t", D("2027-01-05"), printable=False)
    late = stories.Story("next week", "S", "https://a/l", D("2027-01-12"))
    news = stories.printed([hidden, late, *many], NOW.date(), must=[old, old])
    assert len(news) == stories.PRINTED and news[-1].title == "Old call"
    assert [n.number for n in news] == list(range(1, 81))
    assert not {"table", "next week", "n0"} & {n.title for n in news}


def test_a_loud_story_does_not_crowd_out_the_others():
    story = lambda title, score, *signals: stories.Story(title, "S", f"https://a.com/{title}", D("2027-01-06"), signals=list(signals),
                                                 score=score)
    loud = [story(f"HBM {n}", 9, "t2_ltas_signed") for n in range(9)]
    quiet = [story("Stocks", 6, "t1_oem_inventory"), story("Law", 5), story("Both", 6, "t4_layoffs", "t1_oem_inventory")]
    must = story("Proof", 1, "t2_ltas_signed")
    news = stories.printed([*loud, *quiet, must], NOW.date(), [must], limit=6)
    assert sorted(n.title for n in news) == ["Both", "HBM 0", "HBM 1", "Law", "Proof", "Stocks"]
    assert [n.number for n in news] == [1, 2, 3, 4, 5, 6] and len(stories.printed([*loud, *quiet], NOW.date())) == 12


def test_the_price_table_is_evidence_for_the_price_signals():
    from src.weekly import dram
    story = stories.price_table(dram.story(WEEK))
    assert "t3_contract_decline" in story.signals and "50 to 50 USD" in story.facts and not story.printable
    assert "Contract price of a DDR5 16Gb chip by month: December 20 USD, August 40 USD, September 40 USD" in story.facts
    assert world.before().statuses["t3_contract_decline"] == NOT_FIRED
