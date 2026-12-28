"""The page: every fact printed by code, small enough for Gmail, and nothing only a daily report would say."""
import re
from dataclasses import replace
from datetime import timedelta
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import pytest
from matplotlib.text import Text

import weekly_world as world
from src.weekly import charts, layout, store
from src.weekly.catalog import CATALOG, DEEP, RIVALS
from src.weekly.charts import CHARTS, phase_dates
from src.weekly.model import (FIRED, NOT_FIRED, PARTIAL, Move, Source, allowed_chances, scenarios, settle_chances,
                              window_start)
from src.weekly.words import Said
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"
IMAGES = {name: f"cid:{name}" for name in CHARTS}


def load(name):
    return store.load(SAMPLES / f"{name}.json")[:2]


def text(page):
    page = re.sub(r"<style.*?</style>|<title>.*?</title>", "", page, flags=re.S)
    page = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("&nbsp;", " ")
    return page.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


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
    assert all(layout.escape(layout.TITLE[s.id]) in page and layout.escape(CATALOG[s.id].name) in page
               for s in report.signals)
    assert {name for name in IMAGES if f"src='cid:{name}'" in page} == set(IMAGES)
    # Without the links: "Korea JoongAng Daily" is the name of a paper.
    shown = text(re.sub(r"<a .*?</a>", "", layout.page(replace(report, sample="", health=[]), words, IMAGES)))
    assert not re.search(r"\b(nan|today|yesterday|daily|overnight|last 24 hours)\b", shown, re.I)
    assert not re.search(r"\bNone\b(?! of| has|\. )", shown)


def test_every_link_is_a_dated_source_or_a_section(finished):
    report, words = finished
    page = layout.page(report, words, IMAGES)
    links = re.findall(r"<a href='([^']+)'[^>]*>([^<]+)</a>", page)
    outside = [(url, shown) for url, shown in links if not url.startswith("#")]
    assert outside and all(url.startswith("http") and re.search(r", \d{1,2} [A-Z][a-z]{2}\)?$", shown)
                           for url, shown in outside)
    for url, shown in links:
        assert not url.startswith("#") or f"id='{url[1:]}'" in page, url
        assert not shown.startswith("§") or url == f"#section-{shown[1:]}"


def test_a_page_with_long_addresses_still_fits(monkeypatch):
    """Google News links have up to 900 letters. The page then drops links and empty sources, never text."""
    report, words = load("2026-12-25")
    full = layout.page(report, words, IMAGES)
    empty = [Source(f"Search {n}", "trendforce", "warn", 0, 900, "0 items") for n in range(28)]
    broken = Source("Finnhub", "finance", "fail", 0, 900, "HTTP 503")
    news = [replace(n, url=f"https://news.google.com/rss/articles/{'x' * 420}{n.number}") for n in report.news]
    long = replace(report, news=news, sources=[*empty, broken])
    page = layout.page(long, words, IMAGES)
    assert len(page.encode()) < layout.LARGEST and "Finnhub" in page
    for card in words.cards.values():
        assert layout.escape(card.stand.text) in page and layout.escape(card.week.text) in page
    assert page.count("<h2") == full.count("<h2") and page.count("<tr") >= full.count("<tr")
    fits = layout.page(replace(report, sources=[*empty, broken]), words, IMAGES)
    assert "Search 27" in fits and "or came back empty" in fits
    monkeypatch.setattr(layout, "LARGEST", 1000)                # nothing fits: the shortest one goes out
    shortest = layout.page(long, words, IMAGES)
    assert "Search 27" not in shortest and "Finnhub" in shortest and "Only sources that failed are listed." in shortest


def test_text_from_outside_cannot_break_the_page():
    report, words = load("2026-12-25")
    report.news[0] = replace(report.news[0], source="<b>A&B</b>", url="https://x.example/?a='><script>")
    words = replace(words, headline="<script>alert(1)</script>", changed=[Said("5 < 6", [report.news[0].number])])
    page = layout.page(report, words, IMAGES)
    assert "<script>" not in page and "&lt;b&gt;A&amp;B&lt;/b&gt;" in page and "5 &lt; 6" in page


def test_the_subject_says_what_changed():
    report, _ = load("2026-12-25")
    assert layout.title(report) == "Memory Cycle Brief — week to Fri 25 Dec: no signal changed"
    move = Move("t1_spot_decline", PARTIAL, FIRED, D("2026-12-23"))
    assert layout.title(replace(report, moves=[move], phase_before=4)).endswith("1 signal changed, phase 5 begins")
    assert layout.title(replace(report, moves=[replace(move, undone=True)])).endswith("no signal changed")
    assert layout.title(load("2026-07-31")[0]).endswith("3 signals changed, tape alarm now 3 · SELL")
    assert layout.headline(replace(report, moves=[move])) == "1 signal changed: DRAM price."


def test_a_watched_indicator_is_no_signal():
    """The three at the end are not counted in the tiers. If one moves, no signal has fired."""
    report, words = load("2026-12-25")
    move, signal = Move(RIVALS, FIRED, PARTIAL, D("2026-12-23"), "R", "E"), Move("t1_spot_decline", PARTIAL, FIRED, D("2026-12-23"))
    alone, both = replace(report, moves=[move]), replace(report, moves=[move, signal])
    assert layout.title(alone).endswith(": no signal changed, 1 watched indicator moved")
    assert layout.title(both).endswith(": 1 signal changed, 1 watched indicator moved")
    assert layout.headline(alone) == "No signal changed this week. Among the watched indicators moved: Competitors."
    page = text(layout.page(alone, words, IMAGES))
    assert "⚠️ INDICATOR CHANGED STATUS — Competitor dynamics (watched, not counted)" in page
    assert "INDICATOR CHANGED STATUS — WATCH ONLY Competitor dynamics — Fired → Partially fired." in page
    assert "NEW TIER" not in page and "TRIGGER EVENT" not in page and "DOWNGRADE" not in page


# ------------------------------------------------------------------- on top

def test_the_tiers_are_counted_as_in_the_daily_email():
    """Fired and partially fired count, and Tier 3 has six signals."""
    summary = text(layout.page(*load("2026-07-31"), IMAGES)).split("Executive summary")[1]
    assert ("T1: 4/6 fired | T2: 7/7 fired, was 6/7 | T3: 2/6 fired, was 1/6 (1 partial) | T4: 0/4 fired."
            in summary)


def test_each_change_has_a_box_on_top_and_an_entry_in_the_summary():
    report, words = load("2026-07-31")
    page = layout.page(report, words, IMAGES)
    top, summary = page.split("<h2>Executive summary</h2>")
    assert "Moved this week from 0 · Clear to 3 · SELL." in top
    assert re.findall(r"class='label'[^>]*>([^<]+)<", top) == [
        "🛑 TAPE CIRCUIT BREAKER — LEVEL 3: SELL — thesis stopped out", "🚨 RELATIVE STRENGTH RED FIRE",
        "🚨 EPS REVISIONS FIRED", "🚨 NEW TIER 3 TRIGGER — EPS miss or beat narrowing on still-rising guidance"]
    for move in report.last_moves:
        assert f"<strong>{layout.escape(layout.TITLE[move.id])}</strong> — {move.before} → {move.after}." in summary
    many = [Move(i, PARTIAL, FIRED, D("2026-07-30"), "Reason") for i in list(CATALOG)[:6]]
    assert "+2 further trigger event(s)" in layout.page(replace(report, moves=many), words, IMAGES)


def box(report, words, heading):
    """One box above the summary: its text and its colours."""
    top = layout.page(report, words, IMAGES).split("<h2>Executive summary</h2>")[0]
    whole, = [part for part in top.split("<div class='urgent-banner'")[1:] if heading in part]
    return text(f"<div {whole}"), re.findall(r"#[0-9A-F]{6}", whole.split("'>")[0])


def test_the_box_of_relative_strength_lists_the_stocks_behind_the_market():
    report, words = load("2026-07-31")
    shown, colors = box(report, words, "RELATIVE STRENGTH RED FIRE")
    assert "SK Hynix vs S&P 500: 5d −31.5pp / 20d −49.3pp" in shown and "Micron vs S&P 500: 5d −12.1pp / 20d −14.7pp" in shown
    assert "Status: Not fired → Fired on Thu 30 Jul; figures of that day." in shown and colors == ["#FCEBEB", "#A32D2D"]
    assert "SK Hynix 5d vs S&P 500: −3.38pp" in text(layout.page(report, words, IMAGES))        # and in section 3 those of Friday
    one, _ = box(replace(report, gaps_fired={"SK Hynix": (-12.0, -10.0), "Micron": (-3.0, -20.0)}), words, "RED FIRE")
    assert "SK Hynix vs" in one and "Micron vs" not in one
    old, _ = box(replace(report, gaps_fired={}), words, "RED FIRE")         # a report saved before this field
    assert "figures of" not in old and "on Thu 30 Jul. Against the S&P 500 over 5 and 20 days: SK Hynix −31.5 and" in old
    partly = replace(report, moves=[Move("t3_relative_strength", NOT_FIRED, PARTIAL, D("2026-07-30"), "R")])
    assert box(partly, words, "NEW TIER 3 TRIGGER (PARTIAL) — Memory pure-plays")[1] == ["#FFF6E0", "#B58A1A"]


def test_the_box_of_the_estimates_lists_the_stocks_above_a_limit():
    report, words = load("2026-07-31")
    shown, colors = box(report, words, "EPS REVISIONS FIRED")
    assert "30d weighted score < −15" in shown and "Micron" not in shown and colors == ["#FCEBEB", "#A32D2D"]
    assert "SK Hynix : 30d bearish=−33.0 / 7d bearish=−28.5" in shown and "Samsung : 30d bearish=−16.5" in shown
    assert "on Wed 29 Jul; figures of Fri 31 Jul. Mirae Asset cut its targets" in shown
    early = replace(report, moves=[Move("t2_eps_revisions", NOT_FIRED, PARTIAL, D("2026-07-29"), "R")],
                    scores={"SK Hynix": (-13.0, 0.0), "Micron": (-9.0, 0.0)}, scores_week={"SK Hynix": (-12.0, 0.0)})
    shown, colors = box(early, words, "EPS REVISIONS EARLY WARNING")
    assert "7d weighted score < −10 — approaching trigger" in shown and colors == ["#FCEBEB", "#B36B00"]
    assert "SK Hynix : 30d bearish=−13.0 / 7d bearish=−12.0" in shown and "Micron" not in shown
    single = replace(early, scores_week={})                                 # partly on for one large cut
    assert "Status: Not fired → Partially fired" in box(single, words, "NEW TIER 2 TRIGGER (PARTIAL) — Forward")[0]
    back = replace(report, moves=[Move("t2_eps_revisions", FIRED, PARTIAL, D("2026-07-29"), "R", "E")])
    assert "Status: Fired → Partially fired" in box(back, words, "SIGNAL DOWNGRADE — Forward")[0]


@pytest.mark.parametrize("after", [PARTIAL, NOT_FIRED])
def test_the_end_of_the_spending_boom_is_a_later_stage_and_no_relief(after):
    """Never green or amber while the large cloud companies hold their plans, as in the daily email."""
    report, words = load("2026-12-25")
    ended = replace(report, moves=[Move("t2_capex_parabolic", FIRED, after, D("2026-12-23"), "Plans are held", "E")])
    assert report.signal("t3_capex_plateau").status == PARTIAL
    shown, colors = box(ended, words, "STAGE PROGRESSION")
    assert "CapEx PLATEAU signal is Partially fired" in shown and "not an improvement" in shown and colors == ["#EEEBF5", "#5B4B8A"]
    assert f"Status: Fired → {after} on Wed 23 Dec. Plans are held." in shown
    page = layout.page(ended, words, IMAGES)
    assert "DOWNGRADE" not in page and "background:#EEEBF5;border-left:4px solid #5B4B8A" in page
    calm = [replace(s, status=NOT_FIRED) if s.id == "t3_capex_plateau" else s for s in report.signals]
    assert "SIGNAL DOWNGRADE — " in box(replace(ended, signals=calm), words, "DOWNGRADE")[0]


def test_a_calm_week_shows_only_the_standing_alarm():
    report, words = load("2026-12-25")
    top = layout.page(report, words, IMAGES).split("<h2>Executive summary</h2>")[0]
    assert top.count("urgent-banner'") == 1 and "Moved this week" not in top
    quiet = replace(report, alarm_level=0, alarm_before=0)
    assert "urgent-banner'" not in layout.page(quiet, words, IMAGES)
    cleared = layout.page(replace(report, alarm_level=0, alarm_before=3), words, IMAGES)
    assert "TAPE CIRCUIT BREAKER — CLEARED" in cleared and "stepped down from 3 · SELL" in cleared
    begins = layout.page(replace(report, phase_before=4, phase_reason="Two signals held."), words, IMAGES)
    assert "PHASE CHANGE — PHASE 5 (DECLINE) BEGINS" in begins and "Two signals held." in begins


def test_what_came_and_went_and_what_was_missed_is_shown():
    report, words = load("2026-12-25")
    there = Move("t1_spot_decline", PARTIAL, FIRED, D("2026-12-22"), "Spot fell below the line", undone=True)
    back = Move("t1_spot_decline", FIRED, PARTIAL, D("2026-12-24"), "Spot recovered", undone=True)
    late = replace(report, moves=[there, back], period=type(report.period)(D("2026-12-11"), D("2026-12-25")), down=["Google"])
    shown = text(layout.page(late, words, IMAGES))
    assert ("Changed and changed back: DRAM Price Evolution (spot + contract matrix): Tue 22 Dec Partially fired → Fired; "
            "Thu 24 Dec Fired → Partially fired. Spot recovered.") in shown
    assert "covers 2 weeks" in shown and "Not reachable this week: Google." in shown


def test_a_step_back_shows_its_reason():
    report, words = load("2026-12-25")
    move = Move("t2_ltas_signed", FIRED, NOT_FIRED, D("2026-12-23"), "Contract ended", "The five-year contract was cancelled")
    page = text(layout.page(replace(report, moves=[move]), words, IMAGES))
    assert "Stepped back because: The five-year contract was cancelled." in page
    assert "SIGNAL DOWNGRADE — Multi-year LTAs aggressively signed (Tier 2)" in page


def test_the_months_come_from_the_window_beside_them():
    report, words = load("2026-12-25")
    summary = text(layout.page(report, words, IMAGES)).split("Executive summary")[1]
    base = next(s for s in report.scenarios if s.case == "base")
    assert base.window == ("Q3 2027", "Q4 2027") and "9 months away" in summary and "trough in 9mo" in summary
    begun = replace(base, window=("Q4 2026", "Q1 2027"))
    others = [s for s in report.scenarios if s.case != "base"]
    shown = text(layout.page(replace(report, scenarios=[begun, *others]), words, IMAGES))
    assert "0 months" not in shown and "in 0mo" not in shown


def test_each_sentence_of_the_summary_points_to_its_section():
    report, words = load("2026-12-25")
    page = layout.Page(report, words, IMAGES)
    for sentence, news, place in (
            ("“DRAM price” stays where it was.", [], "4"), ("“Contract prices falling” is off.", [], "3"),
            ("Brokers kept their targets.", [], "5b"), ("The spot price fell further.", [], "4"),
            ("No signal changed.", [], "3"), ("The alarm stays on.", [], "2"), ("SK Hynix gained.", [], "1"),
            ("The law was passed.", [report.news[0].number], "5")):
        assert page._place(Said(sentence, news)) == place, sentence


# ------------------------------------------------------------------ sections

def test_the_same_facts_stand_in_section_three_and_four():
    report, words = load("2026-07-31")
    page = layout.page(report, words, IMAGES)
    third, fourth = page.split("id='section-3'")[1].split("id='section-4'")
    assert third.count("More in §4") == len([i for i in DEEP if layout.TIER[i] and report.signal(i).counted])
    gaps = re.findall(r"(SK Hynix|Micron) (\d+)d vs S&amp;P 500: ([−+][\d.]+pp)", third)
    assert [(a, b) for a, b, _ in gaps] == [("SK Hynix", "5"), ("SK Hynix", "20"), ("Micron", "5"), ("Micron", "20")]
    assert "CHANGED:</strong> Not fired → Fired on Thu 30 Jul." in third


def test_the_card_of_the_captive_ratio_says_where_its_figures_come_from():
    report, words = load("2026-12-25")
    card = lambda **new: text(layout.page(replace(report, captive=replace(report.captive, **new)), words, IMAGES)).split(
        "Decode HBM Captive Ratio")[-1].split("Competitor dynamics")[0]
    whole = card()
    for part in ("Position score 52/100 (last report 52), market-deployed cell R4/C2 (HBM/GDDR).",
                 "Anticipation gap +1 Y-band : the market buys ahead of what the AI models in use need, R3/C2 (LPDDR/HBM).",
                 "over the last quarter operative context has moved +2% (48K C2 → 49K C2). At about 200K the cell moves from "
                 "C2 to C3."):
        assert part in whole, part
    assert "over the last 28 days operative" in card(context_since=report.period.end - timedelta(days=28))
    assert "+319% (48K C2 → 200K C3). At about 1M the cell" in card(context=200_000)
    assert "→ 12M C5). Latest" in card(context=12_000_000)
    assert "trend" not in card(context_since=None, context_before=0) and "gap" not in card(needed=(4, 2))
    old = store.build(type(report.captive), {"score": 52, "before": 50, "cell": [4, 2], "context": 48_000, "memory": 4.6})
    page = text(layout.page(replace(report, captive=old), words, IMAGES))       # a report saved before these fields
    assert "Position score 52/100 (last report 50)" in page and "Volume layer" not in page


@pytest.mark.parametrize("trend, share, said", [
    ("falling", "<1%", "1 of 2 signs backs the pull to HBM. Yes: chips that work without it have almost no share of AI "
                       "computing (Example chip <1%, Other <0.5%). No: DRAM prices of the last 90 days are falling."),
    ("rising", "<1%", "2 of 2 signs back the pull to HBM. Yes: "),
    ("flat", "4%", "0 of 2 signs back the pull to HBM. No: chips that work without it have gained a share of AI "
                   "computing (Example chip 4%, Other <0.5%). No: DRAM prices of the last 90 days are flat.")])
def test_the_sanity_check_names_both_signs(trend, share, said):
    report, words = load("2026-12-25")
    known = lambda **new: text(layout.page(replace(report, captive=replace(report.captive, **new)), words, IMAGES))
    shown = known(trend=trend, others=[("Example chip", share), ("Other", "<0.5%")])
    assert f"Latest developments: No news this week. Sanity check: {said}" in shown
    assert "Sanity check" not in known(others=[]) and "Sanity check" not in known(trend="")


def test_missing_figures_are_named_and_not_invented():
    report, words = load("2026-12-25")
    price = replace(report.prices[1], close=None, note="closed", week=None, month=None)
    page = layout.page(replace(report, prices=[report.prices[0], price, *report.prices[2:]], gaps={"SK Hynix": (None, 1.0)},
                               captive=None, rivals=[], listing=[], sources=[], health=[], cost_usd=None), words, IMAGES)
    row = page.split(f"<strong>{price.name}</strong>")[1].split("</tr>")[0]
    assert "closed" in row and row.count("n/a") >= 2 and "SK Hynix 5d vs S&amp;P 500: (not computed)" in page
    assert "COMPUTED METRICS" not in page and "AI cost" not in page


def test_a_kept_target_with_a_lower_estimate_says_why_it_counts():
    report, words = load("2026-07-31")
    known = next(a for a in report.largest if a.before == a.after and a.points)
    page = text(layout.page(report, words, IMAGES))
    assert f"score={layout.signed(known.points, 1, '')} ₩4.2M, FY27 EPS −12%" in page


def test_sources_are_counted_and_only_problems_listed():
    report, words = load("2026-12-25")
    found = [Source("TrendForce", "trendforce", "ok", 12, 800), Source("Naver", "korean_press", "quiet", 0, 300),
             Source("SEDaily", "korean_press", "warn", 0, 5200, "0 items"), Source("Finnhub", "finance", "fail", 0, 90, "HTTP 503")]
    last = text(layout.page(replace(report, sources=found, health=[], cost_usd=0.47, cost_month=1.9), words, IMAGES)
                .split("id='section-7'")[1])
    assert "4 sources queried for this report · OK 1 WARN 1 FAIL 1 QUIET 1" in last
    assert "Finnhub" in last and "HTTP 503" in last and "SEDaily" in last and "TrendForce FAIL" not in last
    assert "Naver OK" not in last and "Naver QUIET" not in last
    assert "AI cost: this report $0.47 · weekly reports of the last 30 days $1.90." in last
    assert "QUIET = reached, and nothing is normal here." in last and "SKIPPED" not in last
    more = layout.page(replace(report, sources=[*found, Source("FMP", "api", "skipped")]), words, IMAGES)
    assert "SKIPPED = not asked, for example without a key." in text(more)


# -------------------------------------------------------------------- charts

@pytest.mark.parametrize("name", list(CHARTS))
def test_charts_are_pictures(finished, name):
    picture = CHARTS[name](finished[0])
    assert picture.startswith(b"\x89PNG") and 10_000 < len(picture) < 200_000


@pytest.fixture
def drawn(monkeypatch):
    """The words of a picture and the space they take, in pixels."""
    figures, words, real = [], [], Text.draw
    monkeypatch.setattr(charts.plt, "close", figures.append)
    monkeypatch.setattr(Text, "draw", lambda self, *args, **more: (words.append(self), real(self, *args, **more)))

    def places(name, report):
        CHARTS[name](report)
        fig = figures.pop()
        renderer = fig.canvas.get_renderer()
        shown = [t for t in words if t.get_visible() and t.get_text().strip()]
        return fig, {t: Text.get_window_extent(t, renderer).padded(-2) for t in shown}
    return places


@pytest.mark.parametrize("name", list(CHARTS))
def test_no_word_of_a_picture_is_cut_off_or_covered(finished, drawn, name):
    fig, places = drawn(name, finished[0])
    assert len(places) > 8
    for text_, box in places.items():
        assert box.x0 >= 0 and box.y0 >= 0 and box.x1 <= fig.bbox.x1 and box.y1 <= fig.bbox.y1, text_.get_text()
    for a, b in combinations(places, 2):
        assert not places[a].overlaps(places[b]), (a.get_text(), b.get_text())


@pytest.mark.parametrize("score", [0, 4, 29, 30, 48, 52, 66, 79, 97, 100])
def test_the_mark_of_the_bar_stands_at_the_exact_score(drawn, score):
    report, _ = load("2026-12-25")
    fig, places = drawn("spectrum", replace(report, captive=replace(report.captive, score=score)))
    ax, = fig.axes
    mark, = ax.lines
    assert list(mark.get_ydata()) == [score] and ax.get_ylim() == (0, 100) and not ax.yaxis_inverted()
    assert [p.get_y() for p in ax.patches] == [80, 65, 50, 30, 0]
    for a, b in combinations(places, 2):
        assert not places[a].overlaps(places[b]), (a.get_text(), b.get_text())
    assert all(box.y0 >= 0 and box.y1 <= fig.bbox.y1 for box in places.values())


def test_the_note_above_the_chart_says_where_the_last_phase_begins():
    """At the high once that is behind us, before that where the base case expects the peak."""
    note = lambda r: text(layout.page(r, words, IMAGES).split("id='section-2'")[1].split("<img")[0])
    report, words = load("2026-12-25")
    assert "to the highest close, where Phase 5 begins" in note(report) and "to go, and when." in note(report)
    assert phase_dates(report)[4] == report.high_day
    report, words = load("2026-07-31")             # still phase 4, but the base case has placed the peak in June
    assert "to the highest close, where Phase 5 begins" in note(report) and "to go. The boxes" in note(report)
    ahead = replace(report, scenarios=[replace(s, window=("Q1 2027", "Q2 2027")) for s in report.scenarios])
    assert "to the peak the base case expects, where Phase 5 begins" in note(ahead)
    assert ahead.peak_ahead == phase_dates(ahead)[4] == D("2027-01-01") and report.peak_ahead is None


def test_the_phases_lie_in_order_and_the_present_one_contains_the_day(finished):
    report, _ = finished
    days = phase_dates(report)
    assert len(days) == 6 and days == sorted(days) and len(set(days)) == 6
    assert days[report.phase - 1] < report.period.end < days[report.phase]
    if report.phase == 5:
        assert days[4] <= report.high_day               # the decline begins at the real high, never later


# ------------------------------------------------------------------- numbers

@pytest.mark.parametrize("value, shown", [(-0.04, "±0.0%"), (3.26, "+3.3%"), (-1234.5, "−1,234.5%"), (None, "—")])
def test_changes_have_a_sign(value, shown):
    assert layout.signed(value) == shown


def test_amounts():
    assert [layout.money(v) for v in (1_178_000, 0.5, None)] == ["₩1,178,000", "₩0.50", "—"]
    assert [layout.short_money(v) for v in (4_200_000, 550_000, 2_850_000)] == ["₩4.2M", "₩550K", "₩2.85M"]
    assert layout.short_money(1700, "$") == "$1,700"


# ------------------------------------------------------ scenarios and chances

BEFORE = {"base": 50, "bull": 21, "bear": 29}
WINDOWS = {c: ("Q3 2027", "Q4 2027") for c in BEFORE}


def test_lows_hang_on_the_high_and_only_the_distance_moves():
    first, later = (scenarios(BEFORE, WINDOWS, 2_800_000, close) for close in (1_300_000, 1_178_000))
    assert [s.level for s in first] == [s.level for s in later] == pytest.approx([1_190_000, 1_400_000, 980_000])
    assert [round(s.from_here, 1) for s in later] == [1.0, 18.8, -16.8]
    base, bull, bear = later
    assert bull.level > base.level > bear.level and bull.from_here > base.from_here > bear.from_here


def moved(signal_id, before, after):
    return Move(signal_id, before, after, D("2027-01-05"))


def test_chances_move_only_as_far_as_the_signals_allow():
    assert allowed_chances(BEFORE, []) == {"bear": (29, 29), "bull": (21, 21)}
    up = [moved("t4_capex_slashed", PARTIAL, FIRED)]
    assert allowed_chances(BEFORE, up) == {"bear": (29, 37), "bull": (16, 21)}
    assert allowed_chances(BEFORE, [moved("t1_us_adr_event", FIRED, PARTIAL)]) == allowed_chances(BEFORE, [])
    assert allowed_chances(BEFORE, [], alarm_change=-1) == {"bear": (21, 29), "bull": (21, 26)}
    settled, notes = settle_chances({"base": 20, "bull": 10, "bear": 70}, BEFORE, up)
    assert settled == {"base": 47, "bull": 16, "bear": 37} and len(notes) == 2


def test_the_base_case_stays_the_most_likely_one():
    settled, _ = settle_chances({"bear": 48, "bull": 20}, {"base": 40, "bull": 20, "bear": 40},
                                [moved("t4_capex_slashed", PARTIAL, FIRED)])
    assert settled["base"] > settled["bear"] and sum(settled.values()) == 100


def test_a_window_starts_with_its_first_day():
    assert window_start("Q3 2027") == D("2027-07-01") and window_start("September 2026") == D("2026-09-01")
    assert window_start("soon") is None
