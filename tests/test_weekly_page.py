"""The page: every fact printed by code, short, each story once, and nothing only a daily report would say."""
import re
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import pytest
from matplotlib.text import Text

import weekly_world as world
from src.weekly import charts, layout, store
from src.weekly.catalog import BOOM, CAPTIVE, CATALOG, DEEP, DRAM, ESTIMATES, FIRST_FALL, INSIDERS, LABEL, PLATEAU, RIVALS
from src.weekly.charts import (
    captive_chart, cycle_chart, drawn, houses_chart, matrix_chart, phase_dates, spectrum_chart, spot_chart,
)
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Move, Source
from src.weekly.words import Said
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"
CHARTS = {"cycle": cycle_chart, "matrix": matrix_chart, "spot": spot_chart, "captive": captive_chart,
          "spectrum": spectrum_chart, "analysts": houses_chart}
IMAGES = {name: f"cid:{name}" for name in CHARTS}


def load(name):
    return store.load(SAMPLES / f"{name}.json")[:2]


def text(page):
    page = re.sub(r"<style.*?</style>|<title>.*?</title>", "", page, flags=re.S)
    page = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("&nbsp;", " ")
    return page.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def section(page, number):
    """One section of the page, "0" for everything above the first."""
    parts = re.split(r"<h2>(?=\d)", page)
    return next(p for p in parts[1:] if p.startswith(f"{number}.")) if number != "0" else parts[0]


class Balance(HTMLParser):
    """Every opened tag is closed, in order."""
    def __init__(self):
        super().__init__()
        self.open = []

    def handle_starttag(self, tag, attrs):
        self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        assert tag in ("meta", "img", "br")

    def handle_endtag(self, tag):
        assert self.open.pop() == tag


@pytest.fixture(scope="module")
def made_up(tmp_path_factory):
    """The invented week, built once: a finished report needs nothing from its folder any more."""
    with pytest.MonkeyPatch.context() as patch:
        return world.finished(tmp_path_factory.mktemp("week"), patch)


@pytest.fixture(params=["2026-12-25", "2026-07-31", "made up"])
def finished(request, made_up):
    return deepcopy(made_up) if request.param == "made up" else load(request.param)


def test_a_complete_page(finished):
    report, words = finished
    page = layout.page(report, words, IMAGES)
    checked = Balance()
    checked.feed(page)
    assert not checked.open and len(page.encode()) < layout.LARGEST
    assert all(layout.escape(s.name) in page for s in report.signals)
    # Without the links: "Korea JoongAng Daily" is the name of a paper.
    shown = text(re.sub(r"<a .*?</a>", "", layout.page(replace(report, sample="", health=[]), words, IMAGES)))
    assert not re.search(r"\b(nan|today|yesterday|daily|overnight|last 24 hours)\b", shown, re.I)
    assert not re.search(r"\bNone\b(?! of| has|\. )", shown)


def test_the_page_stays_short(finished):
    """The daily email has about 11,000 words. Without the texts on every signal the page would have 1,500, but
    the names of the signals do not explain themselves, and the owner missed that."""
    page = layout.page(*finished, IMAGES)
    assert len(text(page).split()) < 3000 and len(page.encode()) < 50_000


def test_the_cases_and_the_us_listing_are_gone(finished):
    page = text(layout.page(*finished, IMAGES))
    assert not re.search(r"\b(base|bull|bear)\b|scenario|probabilit|peak window|\bADR\b|\bF-1\b|US listing|roadshow", page, re.I)


def test_every_link_is_a_dated_source_and_no_story_is_told_twice(finished):
    report, words = finished
    page = layout.page(report, words, IMAGES)
    links = re.findall(r"<a href='([^']+)'>([^<]+)</a>", page)
    assert links and all(url.startswith("http") and re.search(r", \d{1,2} [A-Z][a-z]{2}$", shown) for url, shown in links)
    told = {n for place, s in words.sentences() if place != "news" for n in s.news}
    others = Counter(n for s in words.news for n in s.news)
    assert not told & set(others) and set(others.values()) <= {1}


def test_a_sentence_names_at_most_three_different_sources():
    report, words = load("2026-12-25")
    first, *others = report.news[:5]
    news = [first, replace(others[0], source=first.source, day=first.day), *others[1:]]
    page = layout.page(replace(report, news=news), replace(words, points=[Said("Only this.", [n.number for n in news])]), IMAGES)
    links = re.findall(r"href='([^']+)'", page.split("Only this.")[1].split("</li>")[0])
    assert links == [layout.escape(n.url, quote=True) for n in (first, *others[1:3])]


def test_text_from_outside_cannot_break_the_page():
    report, words = load("2026-12-25")
    report.news[0] = replace(report.news[0], source="<b>A&B</b>", url="https://x.example/?a='><script>")
    words = replace(words, headline="<script>alert(1)</script>", points=[Said("5 < 6", [report.news[0].number])])
    page = layout.page(report, words, IMAGES)
    assert "<script>" not in page and "&lt;b&gt;A&amp;B&lt;/b&gt;" in page and "5 &lt; 6" in page


def test_the_subject_says_what_changed():
    report, _ = load("2026-12-25")
    assert layout.title(report) == "Memory Cycle Brief — week to Fri 25 Dec: 1 signal changed"
    assert layout.title(replace(report, moves=[])).endswith(": no signal changed")
    move = Move(DRAM, PARTIAL, FIRED, D("2026-12-23"))
    assert layout.title(replace(report, moves=[move], phase_before=4)).endswith("1 signal changed, phase 5 begins")
    assert layout.title(replace(report, moves=[replace(move, undone=True)])).endswith("no signal changed")
    assert layout.title(load("2026-07-31")[0]).endswith("3 signals changed, tape alarm now 3 · SELL")
    assert layout.headline(replace(report, moves=[move])) == "“DRAM Price Evolution” has fired."


def test_the_headline_of_the_program_tells_the_change_that_weighs_most():
    """Second trial: “3 signals changed: Pure-plays vs S&P 500, Contract first decline, Spot/contract inverted.”"""
    report, _ = load("2026-12-25")
    day, fall = D("2026-12-23"), "DDR5 contract price of December: $46.00, −9.8% in a month"
    moves = [Move("t3_relative_strength", NOT_FIRED, PARTIAL, day, "Behind."), Move(FIRST_FALL, NOT_FIRED, FIRED, day, fall),
             Move("t2_ltas_signed", FIRED, NOT_FIRED, day, "Cancelled.")]
    assert layout.headline(replace(report, moves=moves)) == (
        "“Contract first decline” has fired: DDR5 contract price of December: $46.00, −9.8% in a month. 2 other signals changed.")
    assert layout.headline(replace(report, moves=moves[2:])) == "“LTAs aggressive” is off: Cancelled."


def test_a_changed_signal_without_a_text_says_why_it_changed():
    report, words = load("2026-12-25")
    signals = [replace(s, status=FIRED, before=NOT_FIRED, stand="") if s.id == "t4_layoffs" else s for s in report.signals]
    report = replace(report, signals=signals, moves=[Move("t4_layoffs", NOT_FIRED, FIRED, D("2026-12-23"), "Micron idles a line.")])
    row = text(layout.page(report, replace(words, stands={}), IMAGES)).split("Layoffs / fab idling Fired")[-1][:400]
    assert "Now: Micron idles a line." in row


def test_a_watched_indicator_is_no_signal():
    """The two of section 4 are not counted in the tiers. If one moves, no signal has fired."""
    report, words = load("2026-12-25")
    move, signal = Move(RIVALS, FIRED, PARTIAL, D("2026-12-23"), "R", "E"), Move(DRAM, PARTIAL, FIRED, D("2026-12-23"))
    alone, both = replace(report, moves=[move]), replace(report, moves=[move, signal])
    assert layout.title(alone).endswith(": no signal changed, 1 watched indicator moved")
    assert layout.title(both).endswith(": 1 signal changed, 1 watched indicator moved")
    assert layout.headline(alone) == f"No signal changed this week. Among the watched indicators moved: {LABEL[RIVALS]}."
    page = text(layout.page(alone, words, IMAGES))
    assert f"INDICATOR CHANGED STATUS — WATCH ONLY {LABEL[RIVALS]} — Fired → Partially fired on Wed 23 Dec." in page
    assert "TRIGGER EVENT —" not in page and "DOWNGRADE" not in page


# ------------------------------------------------------------------- on top

def test_the_tiers_are_counted_as_in_the_daily_email():
    """Fired and partially fired count, and Tier 3 has six signals."""
    summary = text(section(layout.page(*load("2026-07-31"), IMAGES), "0"))
    assert "T1: 4/6 fired | T2: 6/7 fired, was 6/7 (1 partial) | T3: 2/6 fired, was 1/6 (1 partial) | T4: 0/4 fired" in summary


def entry(report, words, move):
    """How the summary shows this change: its colours and its text."""
    top = section(layout.page(replace(report, moves=[move]), words, IMAGES), "0")
    box, = re.findall(r"<div class='ev' style='background:(#\w+);border-left:4px solid (#\w+);.*?>(.*?)</div>", top)
    return box[:2], text(box[2])


def test_each_change_stands_in_the_summary_in_the_colour_of_its_status():
    report, words = load("2026-07-31")
    top = section(layout.page(report, words, IMAGES), "0")
    assert top.count("<div class='ev'") == len(report.last_moves) == 3
    for move in report.last_moves:
        assert (f"<strong>{layout.escape(LABEL[move.id])}</strong> — {move.before} → {move.after} on "
                f"{layout.day_text(move.day)}. {layout.escape(words.moves[move.id].text, quote=False)}") in top
    colors, shown = entry(report, words, Move(DRAM, PARTIAL, FIRED, D("2026-07-30"), "Spot broke the line"))
    assert colors == ("#B91C1C", "#7A1212") and "NEW TRIGGER EVENT — TIER 1" in shown and "Spot broke the line." in shown
    assert entry(report, words, Move(DRAM, NOT_FIRED, PARTIAL, D("2026-07-30")))[0] == ("#FAC775", "#B58A1A")


def test_a_step_back_is_no_new_trigger_and_shows_its_reason():
    report, words = load("2026-12-25")
    move = Move("t2_ltas_signed", FIRED, NOT_FIRED, D("2026-12-23"), "Contract ended", "The five-year contract was cancelled")
    colors, shown = entry(report, words, move)
    assert "SIGNAL DOWNGRADE — TIER 2" in shown and "NEW TRIGGER" not in shown and colors == ("#C0DD97", "#6B8B4A")
    assert "Stepped back because: The five-year contract was cancelled." in shown


@pytest.mark.parametrize("after", [PARTIAL, NOT_FIRED])
def test_the_end_of_the_spending_boom_is_a_later_stage_and_no_relief(after):
    """Never green or amber while the large cloud companies only hold their plans, as in the daily email."""
    report, words = load("2026-12-25")
    ended = Move(BOOM, FIRED, after, D("2026-12-23"), "Plans are held", "E")
    assert report.signal(PLATEAU).status == PARTIAL
    colors, shown = entry(report, words, ended)
    assert "STAGE PROGRESSION — TIER 2" in shown and "DOWNGRADE" not in shown and colors == ("#EEEBF5", "#5B4B8A")
    assert "“CapEx plateau” is Partially fired: a later stage of the cycle, not an improvement." in shown
    calm = replace(report, signals=[replace(s, status=NOT_FIRED) if s.id == PLATEAU else s for s in report.signals])
    assert "SIGNAL DOWNGRADE" in entry(calm, words, ended)[1]


def test_the_alarm_has_a_box_as_long_as_it_is_on():
    report, words = load("2026-12-25")
    top = lambda **new: section(layout.page(replace(report, **new), words, IMAGES), "0")
    calm = top()
    assert calm.count("urgent-banner'") == 1 and "LEVEL 3: SELL" in calm
    assert "SK Hynix is 58.9% below its peak of 22 Jun. Level held since 2 Jul. Steps down after" in text(calm)
    assert "urgent-banner'" not in top(alarm_level=0, alarm_before=0)
    cleared = top(alarm_level=0, alarm_before=3)
    assert "TAPE CIRCUIT BREAKER — CLEARED" in cleared and "Stepped down from 3 · SELL" in cleared
    begins = top(phase_before=4, phase_reason="The analysts have turned.")
    assert "🛑 GET OUT — PHASE 5 (DECLINE) BEGINS" in begins and "The analysts have turned." in begins
    ends = top(phase=4, phase_before=5, phase_reason="Back at its record.")
    assert "PHASE CHANGE — PHASE 4 (BOOM) BEGINS" in ends and "GET OUT" not in ends and "PEAK WARNING" not in ends
    report, words = load("2026-07-31")
    assert "Moved from 0 · Clear on Fri 31 Jul. SK Hynix is 41.1% below its high" in text(layout.page(report, words, IMAGES))


def test_a_calm_week_names_the_last_change():
    report, words = load("2026-12-25")
    report = replace(report, moves=[])
    newest = max((s for s in report.signals if s.since), key=lambda s: s.since)
    assert (f"No new trigger events this week. Last change: {layout.day_text(newest.since, weekday=False)}, "
            f"{newest.name} → {newest.status}.") in text(layout.page(report, words, IMAGES))


def test_what_came_and_went_and_what_was_missed_is_shown():
    report, words = load("2026-12-25")
    there = Move(DRAM, PARTIAL, FIRED, D("2026-12-22"), "Spot fell below the line", undone=True)
    back = Move(DRAM, FIRED, PARTIAL, D("2026-12-24"), "Spot recovered", undone=True)
    late = replace(report, moves=[there, back], period=type(report.period)(D("2026-12-11"), D("2026-12-25")), down=["Google"])
    shown = text(layout.page(late, words, IMAGES))
    assert ("Changed and changed back: DRAM Price Evolution: Tue 22 Dec Partially fired → Fired; "
            "Thu 24 Dec Fired → Partially fired. Spot recovered.") in shown
    assert "covers 2 weeks" in shown and "Not reachable this week: Google." in shown


# --------------------------------------------------------------- price table

def test_the_price_table_shows_the_last_day_and_three_indices():
    report, words = load("2026-12-25")
    table = section(layout.page(report, words, IMAGES), "1")
    assert re.findall(r"<th[^>]*>([^<]+)</th>", table) == ["Ticker", "Last", "1D", "1W", "1M", "3M", "6M", "1Y"]
    stocks, indices = table.split("Indices</td>")
    name = r"<tr><td><strong>([^<]+)</strong>"
    assert len(re.findall(name, stocks)) == 11 and re.findall(name, indices) == ["S&amp;P 500", "Nasdaq 100", "SOX"]
    assert "S&P 500 ^GSPC 7,430.93 7,430.93 +0.71% +1.8%" in text(indices)
    assert "SOX ^SOX 9,743.25 9,743.25 −0.90% −4.4% +10.3% −23.1% −26.2% +35.6%" in text(indices)
    assert "Nasdaq 100 ^NDX 28,003.51 28,003.51 +0.50%" in text(indices)
    assert "1D: the last session (Thu 24 Dec) against the one before. 1W: since the last report, Fri 18 Dec." in text(table)


def test_missing_figures_are_named_and_not_invented():
    report, words = load("2026-12-25")
    price = replace(report.prices[1], close=None, note="closed", session=None, week=None)
    page = layout.page(replace(report, prices=[report.prices[0], price, *report.prices[2:]], captive=None, sources=[],
                               health=[], cost_usd=None), words, IMAGES)
    row = page.split(f"<strong>{price.name}</strong>")[1].split("</tr>")[0]
    assert "closed" in row and row.count("n/a") == 2 and "Not computed this week." in section(page, "4")
    assert "AI cost" not in page


@pytest.mark.parametrize("value, digits, shown", [
    (0.08, 2, "+0.08%"), (-1.416, 2, "−1.42%"), (29.96, 2, "+30.0%"), (-53.04, 1, "−53.0%"), (110.8, 1, "+111%"),
    (0.0, 1, "±0.0%")])
def test_large_changes_have_fewer_digits(value, digits, shown):
    assert text(layout._change(value, digits)).strip() == shown and len(shown) <= 6


# ------------------------------------------------------------- section 2 to 7

def test_the_decline_begins_at_the_high():
    page = text(section(layout.page(*load("2026-12-25"), IMAGES), "2"))
    assert "Phase 5 began at the highest close, ₩2,862,938 on 22 Jun 2026 (adjusted for dividends). It is 6 months old" in page
    assert "Phase 5 ends when SK Hynix closes above ₩2,577,000 on two days, which is 10% below its record" in page
    before = text(section(layout.page(*load("2026-07-31"), IMAGES), "2"))
    assert "The cycle is ripe. Phase 5 begins when one of these holds" in before and "began" not in before


def signals(page):
    """Section 3 as the reader sees it: by signal, what we look for, where it stands and what is new."""
    out = {}
    for row in re.findall(r"<tr><td><strong>.*?</tr>", section(page, "3"), re.S):
        name, *cells = re.findall(r"<td.*?</td>", row, re.S)
        said = [text(re.sub(r"<span class='lb'>.*?</span>", "", c)).strip() for c in cells]
        out[re.search(r"<strong>(.*?)</strong>", name)[1].replace("&amp;", "&")] = said
    return out


def test_every_signal_says_what_we_look_for_where_we_stand_and_what_is_new(finished):
    """The names alone do not explain themselves, so the owner wants all three for each of them, every week."""
    report, words = finished
    shown = signals(layout.page(report, words, IMAGES))
    assert list(shown) == [s.name for s in report.signals if s.counted] and len(shown) == 23
    for s in (s for s in report.signals if s.counted):
        look_for, stand, new = shown[s.name]
        assert look_for == f"{CATALOG[s.id].fires}." and stand and new, s.id
        assert stand.startswith(s.reading or words.stands[s.id].text or s.stand), s.id
        assert (new == "No news that matters.") == bool(
            report.news_on(s) and not (s.moved or s.fresh or s.id in DEEP or words.lines[s.id].text
                                       or s.id == ESTIMATES and report.steps_count)), s.id
        if s.moved or s.fresh:
            assert new != "Nothing new.", s.id


def test_the_change_of_a_figure_stands_before_the_story_of_the_week():
    shown = signals(layout.page(*load("2026-12-25"), IMAGES))
    assert shown["Fwd P/E to 3-5×"][1:] == ["P/E on next year's profit: SK Hynix 2.2, Samsung 2.4, Micron 3.7.",
                                           "Last report: SK Hynix 2.3, Samsung 2.4, Micron 3.9."]
    assert shown["Pure-plays vs S&P 500"][2].startswith("Last report: SK Hynix −0.2 and +7.5, Micron +7.2 and +1.7. Micron")
    assert shown["DRAM Price Evolution"][2] == "Spot −4.2% to $49.17. Last report: −13.3% from the high. More in section 4."
    assert shown["Insider sales"][1:] == ["Last sale above $1M at Micron: Scott DeBoer, $25.7M on 16 Oct.", "Nothing new."]
    july = signals(layout.page(*load("2026-07-31"), IMAGES))
    assert july["Analyst sentiment"][2].startswith("SK Hynix: 9 targets cut, 4 raised; Samsung: 4 targets cut, 1 raised.")


def test_an_older_sentence_stands_in_until_there_is_a_new_one():
    report, words = load("2026-12-25")
    known = replace(report, signals=[replace(s, stand="Known for long") if s.id == "t4_layoffs" else s for s in report.signals])
    none = replace(words, stands={i: s for i, s in words.stands.items() if i != "t4_layoffs"})
    stand = lambda *made: signals(layout.page(*made, IMAGES))["Layoffs / fab idling"][1]
    assert stand(known, none) == "Known for long." and stand(report, none) == "No assessment yet."
    assert stand(known, words) == words.stands["t4_layoffs"].text


def test_the_story_of_the_week_stands_in_one_column():
    """The next report prints the whole text, so only this page leaves the sentence out."""
    report, words = load("2026-12-25")
    lasting, story = "HBM is booked through 2029.", "Samsung extended its contracts to 7 years."
    def row(stand, line):
        said = replace(words, stands={**words.stands, "t2_ltas_signed": Said(stand)}, lines={**words.lines, "t2_ltas_signed": Said(line, [1])})
        return signals(layout.page(report, said, IMAGES))["LTAs aggressive"][1:]
    assert row(f"{lasting} {story}", story)[0] == lasting and row(f"{lasting} {story}", story)[1].startswith(story)
    assert row(f"{lasting} {story}", "Buyers wait.")[0] == f"{lasting} {story}"
    now, new = row(story, story)
    assert now == story and new.startswith("That is this week's news.") and "(" in new         # the sources stay


def test_the_watched_indicators_stand_in_section_four_only(finished):
    """The owner asked for it several times: the captive ratio is never in section 3."""
    page = layout.page(*finished, IMAGES)
    for signal_id in (CAPTIVE, RIVALS):
        assert LABEL[signal_id] not in section(page, "3") and f"<h3>{LABEL[signal_id]} &nbsp;" in section(page, "4")
    assert re.findall(r"<h3>([^<]+) &nbsp;", section(page, "4")) == [LABEL[i] for i in (DRAM, CAPTIVE, RIVALS)]


def test_a_changed_signal_never_reads_as_nothing_new():
    report, words = load("2026-07-31")
    third = section(layout.page(report, replace(words, lines={}), IMAGES), "3")
    row = third.split("<strong>EPS miss / beat narrows</strong>")[1].split("</tr>")[0]
    assert "since 29 Jul · was Partially fired" in row and "Changed this week, see the executive summary." in row


def test_share_sales_that_could_not_be_read_are_not_no_sales():
    report, words = load("2026-12-25")
    quiet = replace(words, lines={i: s for i, s in words.lines.items() if i != INSIDERS})
    page = lambda *down: layout.page(replace(report, down=list(down)), quiet, IMAGES)
    assert signals(page(layout.SALES))["Insider sales"][2] == "Micron's share sales could not be read this week."
    assert signals(page())["Insider sales"][2] == "Nothing new."
    assert "Not reachable" not in text(page(layout.SALES))          # said once, where it matters
    assert "Not reachable this week: Google." in text(page(layout.SALES, "Google"))


def test_a_removed_sentence_leaves_the_title_of_its_story():
    report, words = load("2026-12-25")
    story = report.news[0]
    page = layout.page(report, replace(words, lines={"t4_layoffs": Said("", [story.number])}), IMAGES)
    row = page.split("<strong>Layoffs / fab idling</strong>")[1].split("</tr>")[0]
    assert layout.escape(story.title, quote=False) in row and layout.escape(story.url) in row


def test_the_cards_of_section_four():
    report, words = load("2026-12-25")
    fourth = lambda **new: text(section(layout.page(replace(report, **new), words, IMAGES), "4"))
    whole = fourth()
    for part in ("DDR5 16Gb costs $49.17 on the spot market. The weekly average, $49.92, is −17.7% from its 12-week high.",
                 "The contract price was $51.00 in November, +9.7% in three months and +2.0% in the last one.",
                 "New this week: Spot −4.2% to $49.17. Last report: −13.3% from the high.",
                 f"What we look for: {CATALOG[RIVALS].fires}.",
                 "Rivals would cost SK Hynix about 32.5% of its profit (CXMT 22.0, Samsung 10.0, Micron 0.5)."):
        assert part in whole, part
    assert whole.count("What we look for:") == 2 and whole.count("Where we stand:") == whole.count("New this week:") == 3


def test_the_card_of_the_captive_ratio_explains_the_score():
    """The owner's own measure: the score, what it is made of, what would move it, and the research behind it."""
    report, words = load("2026-12-25")
    fourth = lambda **new: text(section(layout.page(
        replace(report, captive=replace(report.captive, **new)), words, IMAGES), "4")).split("HBM captive ratio")[1]
    whole = fourth()
    for part in (f"What we look for: {CATALOG[CAPTIVE].fires}.",
                 "52 of 100 : HBM-GDDR / hybrid, partial moat for SK Hynix.",
                 "DeepSeek V4 Flash, needs 4.6 GB of memory for 1M tokens, and an average request has 49K tokens: field R3/C2.",
                 "The market buys one row above that need: R4/C2.",
                 "run at $121B a year, +231% (figures of the first quarter of 2026).",
                 "What would move it: Requests of 200K tokens on average would lift the score to 65; a model that needs less "
                 "than 4 GB would take it to 40.",
                 "1 of 2 signs backs the pull to HBM. Yes: chips that work without it have almost no share of AI computing",
                 "No: DRAM prices of the last 90 days are falling."):
        assert part in whole, part
    assert "The market buys the same: R3/C2." in fourth(cell=(3, 2))
    assert "AI sales of the large" not in fourth(sales=0.0) and "(figures of" not in fourth(quarter="")
    assert "Cross-check" not in fourth(trend="")
    assert "2 of 2 signs back the pull to HBM." in fourth(trend="rising")
    assert "0 of 2 signs back the pull" in fourth(others=[("Chip A", "4%")])


def test_the_research_behind_the_captive_ratio_is_shown_every_week():
    report, words = load("2026-12-25")
    show = lambda r: text(section(layout.page(replace(report, captive=replace(report.captive, research=r)), words, IMAGES), "4"))
    research, whole = report.captive.research, show(report.captive.research)
    for part in ("Half-yearly research of 1 Oct 2026 , the next one on 1 Apr 2027.",
                 "Memory for 1M tokens: 4.6 GB (DeepSeek V4 Flash), was 6.6 GB (DeepSeek V4-Pro).",
                 "Consumer chat 20% (was 32%) 8.5K (was 11K)", "Company agents 50% (was 51%) 65K Developers",
                 "Average request 49K (was 48K)",
                 "4 of the 5 lengths stand at a set minimum, because the research found shorter requests. With the lengths "
                 "as found, the average would be about 19K tokens and the score 42."):
        assert part in whole, part
    free = replace(research, uses=[replace(u, found=None) for u in research.uses])
    assert "set minimum" not in show(free) and "Half-yearly research" not in show(None)
    assert "New this week: Nothing new. Half-yearly" in whole
    new = show(replace(research, day=D("2026-12-22")))
    assert "New this week: The half-yearly research is new. Half-yearly research of 22 Dec 2026" in new


def test_the_analyst_section_says_who_has_turned_on_what(finished):
    """The status of the section is that of the signal, and each stock has its own by the same rule."""
    report, words = finished
    part = section(layout.page(report, words, IMAGES), "5b")
    signal = report.signal(ESTIMATES)
    assert report.crowds[0].status == signal.status and text(part).startswith(f"5b. Analyst sentiment {signal.status} since ")
    rows = re.findall(r"<tr><td><strong>([^<]+)</strong><br/><span class='status-badge \w+'>([^<]+)</span></td>"
                      r"<td class='n'>([^<]+)</td><td class='tx'>(.*?)</td><td class='tx'>(.*?)</td></tr>", part)
    assert [(stock, status, count) for stock, status, count, *_ in rows] == [
        (c.stock, c.status, f"{len(c.turned)} of {c.known}") for c in report.crowds[1:]]
    assert [stock for stock, *_ in rows] == ["SK Hynix", "Micron", "Samsung"]
    for (*_, morgan, goldman), crowd in zip(rows, report.crowds[1:]):
        assert [text(morgan).strip(), text(goldman).strip()] == [why or "not turned" for why in crowd.leaders.values()]


def test_the_steps_of_the_week_stand_there_with_the_day_and_the_rest_as_a_count():
    report, words = load("2026-07-31")
    whole = text(section(layout.page(report, words, IMAGES), "5b"))
    assert "Mirae Asset cut its SK Hynix target from ₩4.2M to ₩2.8M (−33%), Wed 29 Jul." in whole
    assert len(re.findall(r"\((?:−|\+)\d+%\), \w+ \d+ \w+\.", whole)) == layout.HOUSES < len(report.steps)
    assert f"All steps of the week: {report.steps_count}." in whole
    calm = text(section(layout.page(replace(report, steps=[], steps_count=""), words, IMAGES), "5b"))
    assert "No house changed its view this week, as far as our sources show." in calm and "All steps" not in calm
    one = text(section(layout.page(*load("2026-12-25"), IMAGES), "5b"))
    assert "Argus cut its Micron target from $1,500 to $1,200 (−20%), Mon 21 Dec." in one and "All steps" not in one


def test_the_warning_has_a_box_until_the_boom_ends():
    report, words = load("2026-07-31")
    top = lambda **new: text(section(layout.page(replace(report, **new), words, IMAGES), "0"))
    assert "⚠️ PEAK WARNING The cycle is ripe, and since 29 Jun analyst houses have begun to turn. 10 of 59 analyst" in top()
    assert "PEAK WARNING" not in top(warned=None) and "PEAK WARNING" not in top(phase=5, phase_before=5)
    begins = top(phase=5, phase_since=D("2026-07-31"))
    assert "GET OUT" in begins and "PEAK WARNING" not in begins


def test_the_page_tells_when_the_rules_called_the_end_of_the_boom():
    cycle = text(section(layout.page(*load("2026-12-25"), IMAGES), "2"))
    assert "The warning came on 29 Jun (10% below it), the call to get out on 3 Jul (17% below it). Phase 5 ends when" in cycle
    tiers = text(section(layout.page(*load("2026-12-25"), IMAGES), "3"))
    assert "4 of the 6 signals of Tier 1 and 5 of the 7 of Tier 2 were fired, and none of Tier 3 or 4" in tiers
    assert "Tier 3 — Confirms the decline" in tiers and "Concurrent" not in tiers


def test_sources_are_counted_and_only_failures_named():
    report, words = load("2026-12-25")
    found = [Source("TrendForce", "trendforce", "ok", 12, 800), Source("Naver", "korean_press", "quiet", 0, 300),
             Source("SEDaily", "korean_press", "warn", 0, 5200, "0 items"), Source("Finnhub", "finance", "fail", 0, 90, "HTTP 503")]
    last = lambda **new: text(section(layout.page(replace(report, health=[], down=[], **new), words, IMAGES), "7"))
    shown = last(sources=found, cost_usd=0.47, cost_month=1.9)
    assert "OK 1 WARN 1 FAIL 1 QUIET 1 Failed: Finnhub." in shown and "SEDaily" not in shown and "HTTP 503" not in shown
    assert "WARN: answered, but had nothing new. QUIET: the same, and normal for that source." in shown
    assert "AI cost: this report $0.47, weekly reports of the last 30 days $1.90." in shown
    many = [replace(found[-1], name=f"Source {n}") for n in range(1, 9)]
    assert "Source 5 and 3 more." in last(sources=many) and "Source 6" not in last(sources=many)
    assert "All sources answered." in last(sources=[]) and "WARN:" not in last(sources=[])


def test_a_source_that_is_silent_for_long_is_named():
    """The daily email says each day only that a source failed. So nobody noticed one that failed since August."""
    report, words = load("2026-12-25")
    source = lambda name, health, weeks: Source(name, "rss", health, since=weeks and report.period.end - timedelta(weeks=weeks))
    found = [source("Broken", "fail", 2), source("New trouble", "fail", None), source("Empty", "warn", 3),
             source("Short gap", "warn", 2), source("Quiet by nature", "quiet", None)]
    shown = text(section(layout.page(replace(report, health=[], sources=found), words, IMAGES), "7"))
    assert "Failed: Broken (since 11 Dec); New trouble." in shown
    assert "Nothing new for four weeks or more, please check: Empty." in shown
    assert "Short gap" not in shown and "Quiet by nature" not in shown


# -------------------------------------------------------------------- charts

@pytest.mark.parametrize("name", list(CHARTS))
def test_charts_are_pictures(finished, name):
    picture = CHARTS[name](finished[0])
    assert picture.startswith(b"\x89PNG") and 10_000 < len(picture) < 200_000


def test_all_graphs_come_every_week(finished):
    """The owner built them by hand and does not want to lose them, least of all in a week in which nothing moved."""
    report, words = finished
    assert list(drawn(report)) == list(CHARTS)
    page = layout.page(report, words, IMAGES)
    shown = lambda part: re.findall(r"<img src='cid:(\w+)'", part)
    fourth = section(page, "4")
    assert shown(section(page, "2")) == ["cycle"] and shown(fourth) == ["matrix", "spot", "captive", "spectrum"]
    assert shown(section(page, "5b")) == ["analysts"]
    assert shown(fourth.split(f"<h3>{LABEL[CAPTIVE]}")[0]) == ["matrix", "spot"]
    assert list(drawn(replace(report, captive=None))) == ["cycle", "matrix", "spot", "analysts"]
    assert list(drawn(replace(report, dram_days=[], crowd_days=[]))) == ["cycle", "matrix", "captive", "spectrum"]


@pytest.fixture
def places(monkeypatch):
    """The words of a picture and the space they take, in pixels."""
    figures, words, real = [], [], Text.draw
    monkeypatch.setattr(charts.plt, "close", figures.append)
    monkeypatch.setattr(Text, "draw", lambda self, *args, **more: (words.append(self), real(self, *args, **more)))

    def draw(name, report):
        CHARTS[name](report)
        fig = figures.pop()
        renderer = fig.canvas.get_renderer()
        shown = [t for t in words if t.get_visible() and t.get_text().strip()]
        return fig, {t: Text.get_window_extent(t, renderer).padded(-2) for t in shown}
    return draw


@pytest.mark.parametrize("name", list(CHARTS))
def test_no_word_of_a_picture_is_cut_off_or_covered(finished, places, name):
    fig, found = places(name, finished[0])
    assert len(found) > 8
    for text_, box in found.items():
        assert box.x0 >= 0 and box.y0 >= 0 and box.x1 <= fig.bbox.x1 and box.y1 <= fig.bbox.y1, text_.get_text()
    for a, b in combinations(found, 2):
        assert not found[a].overlaps(found[b]), (a.get_text(), b.get_text())


@pytest.mark.parametrize("score", [0, 4, 29, 30, 48, 52, 66, 79, 97, 100])
def test_the_mark_of_the_bar_stands_at_the_exact_score(places, score):
    report, _ = load("2026-12-25")
    fig, found = places("spectrum", replace(report, captive=replace(report.captive, score=score)))
    ax, = fig.axes
    mark, = ax.lines
    assert list(mark.get_ydata()) == [score] and ax.get_ylim() == (0, 100) and not ax.yaxis_inverted()
    assert [p.get_y() for p in ax.patches] == [80, 65, 50, 30, 0]
    for a, b in combinations(found, 2):
        assert not found[a].overlaps(found[b]), (a.get_text(), b.get_text())
    assert all(box.y0 >= 0 and box.y1 <= fig.bbox.y1 for box in found.values())


def test_the_peak_stands_exactly_where_phase_four_ends(places):
    """As the owner asked: the high, then phase 5. The mark, the border and the price are one point."""
    report, _ = load("2026-12-25")
    fig, found = places("cycle", report)
    ax, = fig.axes
    borders = [p.get_x() for p in ax.patches[:5]]
    to_number = charts.mdates.date2num
    assert borders[4] == pytest.approx(to_number(report.high_day)) and phase_dates(report)[4] == report.high_day == D("2026-06-22")
    marks = {(to_number(line.get_xdata()[0]), line.get_ydata()[0]) for line in ax.lines if len(line.get_xdata()) == 1}
    assert (to_number(report.high_day), report.high) in marks
    assert max(value for _, value in report.main_closes) == report.high         # no point of the line is higher
    words = [t.get_text() for t in found]
    assert "Peak 22 Jun 2026\n₩2,862,938" in words and "2 Jul: SELL alarm" in words and "₩1,178,000\nnow, 24 Dec" in words


def test_contract_growth_has_a_point_for_every_month(places):
    """As the owner asked. January 2026, with +228%, would flatten the rest."""
    report, _ = load("2026-12-25")
    fig, found = places("spot", report)
    price, growth = fig.axes
    line, = growth.lines
    assert [round(v, 1) for v in line.get_ydata()] == [53.8, 49.0, 22.8, 25.0, 29.0, 28.6, 24.0, 20.0, 11.1, 9.7]
    assert [d.month for d in line.get_xdata()] == list(range(2, 12)) and line.get_marker() == "o"
    assert "Nov +9.7%" in [t.get_text() for t in found]
    dashed = price.lines[1]
    assert list(dashed.get_ydata())[-2:] == [51.0, 51.0] and dashed.get_xdata()[-1] == D("2026-12-24")


@pytest.mark.parametrize("growths, label", [
    ([9.7, 4.0, -3.5, -12.0], "Mar −12.0%"), ([-12.0, -30.0, -48.5], "Feb −48.5%"), ([30.0, 80.0, 150.0], "Feb +150.0%"),
    ([0.0], "Dec ±0.0%")])
def test_the_growth_stays_readable_in_a_fall_and_in_a_boom(places, growths, label):
    report, _ = load("2026-12-25")
    ends = [D("2026-12-31"), D("2027-01-31"), D("2027-02-28"), D("2027-03-31")]
    months, price = list(zip(ends, growths)), 51.0
    contracts = [(end, price := price * (1 + v / 100)) for end, v in months]
    later = [(day + timedelta(days=100), v) for day, v in report.dram_days]
    fig, found = places("spot", replace(report, dram_days=later, growths=months, contracts=[*report.contracts, *contracts]))
    assert label in [t.get_text() for t in found]
    assert fig.axes[0].get_ylim()[1] > max(v for _, v in contracts)
    low, high = fig.axes[1].get_ylim()
    assert low <= growths[-1] <= high
    for a, b in combinations(found, 2):
        assert not found[a].overlaps(found[b]), (a.get_text(), b.get_text())


def test_the_phases_lie_in_order_and_the_present_one_contains_the_day(finished):
    report, _ = finished
    days = phase_dates(report)
    assert len(days) == 6 and days == sorted(days) and len(set(days)) == 6
    assert days[report.phase - 1] <= report.high_day <= report.period.end < days[report.phase]


# ------------------------------------------------------------------- numbers

@pytest.mark.parametrize("value, shown", [(-0.04, "±0.0%"), (3.26, "+3.3%"), (-1234.5, "−1,234.5%"), (None, "—")])
def test_changes_have_a_sign(value, shown):
    assert layout.signed(value) == shown


def test_amounts():
    assert [layout.money(v) for v in (1_178_000, 0.5, None)] == ["₩1,178,000", "₩0.50", "—"]
    assert [layout.short_money(v) for v in (4_200_000, 550_000, 2_850_000)] == ["₩4.2M", "₩550K", "₩2.85M"]
    assert [layout.short_money(v, "$") for v in (1700, 950, 237.5)] == ["$1,700", "$950", "$237.50"]
