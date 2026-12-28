"""The page: every fact printed by code, short, each story once, and nothing only a daily report would say."""
import re
from collections import Counter
from dataclasses import replace
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import pytest
from matplotlib.text import Text

import weekly_world as world
from src.weekly import charts, layout, store
from src.weekly.catalog import BOOM, CAPTIVE, DRAM, INSIDERS, LABEL, PLATEAU, RIVALS
from src.weekly.charts import cycle_chart, drawn, matrix_chart, phase_dates, spectrum_chart
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Move, Source
from src.weekly.words import Said
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"
CHARTS = {"cycle": cycle_chart, "matrix": matrix_chart, "spectrum": spectrum_chart}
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


@pytest.fixture(params=["2026-12-25", "2026-07-31", "made up"])
def finished(request, tmp_path, monkeypatch):
    return world.finished(tmp_path, monkeypatch) if request.param == "made up" else load(request.param)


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
    """The daily email has about 11,000 words, the first weekly draft had 6,700."""
    page = layout.page(*finished, IMAGES)
    assert len(text(page).split()) < 1800 and len(page.encode()) < 40_000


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


def test_text_from_outside_cannot_break_the_page():
    report, words = load("2026-12-25")
    report.news[0] = replace(report.news[0], source="<b>A&B</b>", url="https://x.example/?a='><script>")
    words = replace(words, headline="<script>alert(1)</script>", points=[Said("5 < 6", [report.news[0].number])])
    page = layout.page(report, words, IMAGES)
    assert "<script>" not in page and "&lt;b&gt;A&amp;B&lt;/b&gt;" in page and "5 &lt; 6" in page


def test_the_subject_says_what_changed():
    report, _ = load("2026-12-25")
    assert layout.title(report) == "Memory Cycle Brief — week to Fri 25 Dec: no signal changed"
    move = Move(DRAM, PARTIAL, FIRED, D("2026-12-23"))
    assert layout.title(replace(report, moves=[move], phase_before=4)).endswith("1 signal changed, phase 5 begins")
    assert layout.title(replace(report, moves=[replace(move, undone=True)])).endswith("no signal changed")
    assert layout.title(load("2026-07-31")[0]).endswith("3 signals changed, tape alarm now 3 · SELL")
    assert layout.headline(replace(report, moves=[move])) == "1 signal changed: DRAM Price Evolution."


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
    assert "T1: 4/6 fired | T2: 7/7 fired, was 6/7 | T3: 2/6 fired, was 1/6 (1 partial) | T4: 0/4 fired" in summary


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
    assert "SK Hynix is 58.9% below its peak of 22 Jun. Level held since 31 Jul. Steps down after" in text(calm)
    assert "urgent-banner'" not in top(alarm_level=0, alarm_before=0)
    cleared = top(alarm_level=0, alarm_before=3)
    assert "TAPE CIRCUIT BREAKER — CLEARED" in cleared and "Stepped down from 3 · SELL" in cleared
    begins = top(phase_before=4, phase_reason="Two signals held.")
    assert "PHASE CHANGE — PHASE 5 (DECLINE) BEGINS" in begins and "Two signals held." in begins
    report, words = load("2026-07-31")
    assert "Moved from 0 · Clear on Fri 31 Jul. SK Hynix is 41.1% below its high" in text(layout.page(report, words, IMAGES))


def test_a_calm_week_names_the_last_change():
    report, words = load("2026-12-25")
    assert not report.moves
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

def test_the_price_table_shows_the_last_day_and_two_indices():
    report, words = load("2026-12-25")
    table = section(layout.page(report, words, IMAGES), "1")
    assert re.findall(r"<th[^>]*>([^<]+)</th>", table) == ["Ticker", "Last", "1D", "1W", "1M", "3M", "6M", "1Y"]
    stocks, indices = table.split("Indices</td>")
    name = r"<tr><td><strong>([^<]+)</strong>"
    assert len(re.findall(name, stocks)) == 11 and re.findall(name, indices) == ["SOX", "Nasdaq 100"]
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
    assert "Phase 5 ends when SK Hynix closes at a new 90-day high" in page
    before = text(section(layout.page(*load("2026-07-31"), IMAGES), "2"))
    assert "Phase 5 begins when 2 Tier 3 signals are fully fired (now 2)" in before and "began" not in before


def test_a_signal_without_news_stands_in_one_line_with_its_status(finished):
    report, words = finished
    third = section(layout.page(report, words, IMAGES), "3")
    rows = re.findall(r"<tr><td><strong>([^<]+)</strong>", third)
    calm = [name for line in re.findall(r"Nothing new:</span>(.*?)</td>", third)
            for name in re.findall(r"<span class='nb'>(.+?) <span", line)]
    assert sorted(rows + calm) == sorted(layout.escape(s.name) for s in report.signals if s.counted)
    for s in report.signals:
        if s.counted and (s.moved or s.reading or (words.lines.get(s.id) or Said("")).text):
            assert layout.escape(s.name) in rows, s.id
    assert len(calm) + len(rows) == 23 and third.count("status-badge") == 2 * len(rows) + len(calm)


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


def test_missing_filings_are_not_no_news():
    report, words = load("2026-12-25")
    quiet = replace(words, lines={i: s for i, s in words.lines.items() if i != INSIDERS})
    shown = lambda down: text(section(layout.page(replace(report, down=down), quiet, IMAGES), "3"))
    assert "The US filings could not be read this week." in shown([layout.SEC]) and "US filings" not in shown([])
    whole = lambda down: text(layout.page(replace(report, down=down), quiet, IMAGES))
    assert "Not reachable" not in whole([layout.SEC])       # said once, where it matters
    assert "Not reachable this week: Google." in whole([layout.SEC, "Google"])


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
    for part in ("DDR5 16Gb spot $49.17 , −4.2% since the last report", "from its 12-week high (last report −13.3%).",
                 "Contract prices +58% a quarter, from a TrendForce forecast of 31 March, 269 days old.",
                 "52 of 100 , unchanged: HBM-GDDR / hybrid, partial moat for SK Hynix.",
                 "Rivals would cost SK Hynix about 32.5% of its profit (CXMT 22.0, Samsung 10.0, Micron 0.5); fires above 20%."):
        assert part in whole, part
    assert "last report 48:" in fourth(captive=replace(report.captive, before=48))
    moved = fourth(dram=replace(report.dram, cell=(1, 5)))
    assert "The field of the matrix moved from R1/C4 to R1/C5." in moved and "The field" not in whole


def test_the_estimates_table_follows_the_rule_of_its_signal(finished):
    """One rule for both: the signal has the highest status of the three stocks."""
    report, words = finished
    table = section(layout.page(report, words, IMAGES), "5b")
    shown = dict(re.findall(r"<tr><td><strong>([^<]+)</strong></td><td style='background:#\w+'>([^<]+)</td>", table))
    assert shown == report.cut_status and list(shown) == ["SK Hynix", "Micron", "Samsung"]


def test_target_changes_stand_once_and_the_smaller_ones_are_only_counted():
    whole = text(section(layout.page(*load("2026-07-31"), IMAGES), "5b"))
    table, below = whole.split("Korea Investment , Thu 30 Jul: SK Hynix ₩3.8M → ₩4.7M (+24%)")
    assert "Mirae Asset, 29 Jul: ₩4.2M → ₩2.8M (−33%)" in table and "Mirae Asset, 29 Jul: ₩550K → ₩370K (−33%)" in table
    assert "Mirae" not in below and len(re.findall(r"\((?:−|\+)\d+%\)", below)) == layout.TARGETS - 1
    assert "All targets changed this week: SK Hynix 8 cut, 2 raised; Samsung 2 cut." in below
    assert "No broker changed a price target this week." in text(layout.page(*load("2026-12-25"), IMAGES))


def test_a_week_with_one_target_change_shows_it_in_the_table_only():
    report, words = load("2026-07-31")
    only = [a for a in report.analysts if a.broker == "Mirae Asset" and a.stock == "SK Hynix"]
    whole = text(section(layout.page(replace(report, analysts=only), words, IMAGES), "5b"))
    assert whole.count("₩4.2M → ₩2.8M") == 1 and "All targets" not in whole and "No broker" not in whole


def test_sources_are_counted_and_only_failures_named():
    report, words = load("2026-12-25")
    found = [Source("TrendForce", "trendforce", "ok", 12, 800), Source("Naver", "korean_press", "quiet", 0, 300),
             Source("SEDaily", "korean_press", "warn", 0, 5200, "0 items"), Source("Finnhub", "finance", "fail", 0, 90, "HTTP 503")]
    last = lambda **new: text(section(layout.page(replace(report, health=[], down=[], **new), words, IMAGES), "7"))
    shown = last(sources=found, cost_usd=0.47, cost_month=1.9)
    assert "OK 1 WARN 1 FAIL 1 QUIET 1 Failed: Finnhub." in shown and "SEDaily" not in shown and "HTTP 503" not in shown
    assert "AI cost: this report $0.47, weekly reports of the last 30 days $1.90." in shown
    many = [replace(found[-1], name=f"Source {n}") for n in range(1, 9)]
    assert "Source 5 and 3 more." in last(sources=many) and "Source 6" not in last(sources=many)
    assert "All sources answered." in last(sources=[])


# -------------------------------------------------------------------- charts

@pytest.mark.parametrize("name", list(CHARTS))
def test_charts_are_pictures(finished, name):
    picture = CHARTS[name](finished[0])
    assert picture.startswith(b"\x89PNG") and 10_000 < len(picture) < 200_000


def test_a_picture_of_section_four_comes_only_with_something_new():
    report, words = load("2026-12-25")
    assert list(drawn(report)) == ["cycle"]
    assert list(drawn(replace(report, dram=replace(report.dram, cell_before=(1, 3))))) == ["cycle", "matrix"]
    assert list(drawn(replace(report, captive=replace(report.captive, before=48)))) == ["cycle", "spectrum"]
    assert list(drawn(replace(report, captive=None))) == ["cycle"]
    page = layout.page(report, words, {"cycle": "cid:cycle"})
    assert re.findall(r"<img src='([^']+)'", page) == ["cid:cycle"]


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
    assert "Peak 22 Jun 2026\n₩2,862,938" in words and "31 Jul: SELL alarm" in words and "₩1,178,000\nnow, 24 Dec" in words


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
    assert layout.short_money(1700, "$") == "$1,700"
