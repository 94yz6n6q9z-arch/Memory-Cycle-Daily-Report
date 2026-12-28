"""The page: every fact printed by code, short enough for a phone, and nothing a daily report would say."""
import re
from dataclasses import replace
from html.parser import HTMLParser
from pathlib import Path

import pytest

import weekly_world as world
from src.weekly import layout, store
from src.weekly.charts import dram_chart, price_chart
from src.weekly.model import (FIRED, NOT_FIRED, PARTIAL, Move, allowed_chances, scenarios, settle_chances, window_start)
from src.weekly.words import Said
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"
IMAGES = {"price": "cid:price", "dram": "cid:dram"}
PARTS = ["The week in brief", "Scoreboard", "Signals that moved", "Prices", "DRAM spot and contract", "Signals in detail",
         "News by theme", "Analyst moves", "What to watch next", "Data and cost"]


def load(name):
    return store.load(SAMPLES / f"{name}.json")[:2]


def text(page):
    page = re.sub(r"<style.*?</style>|<title>.*?</title>", "", page, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)).replace("&amp;", "&").replace("&nbsp;", " ")


class Balance(HTMLParser):
    """Every opened tag is closed, in order."""
    def __init__(self):
        super().__init__()
        self.open = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("meta", "img", "br"):
            self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open.pop() == tag


@pytest.fixture(params=["2026-12-25", "2026-07-31", "made up"])
def finished(request, tmp_path, monkeypatch):
    return world.finished(tmp_path, monkeypatch) if request.param == "made up" else load(request.param)


def test_a_complete_page_in_the_agreed_order(finished):
    report, words = finished
    page = layout.page(report, words, IMAGES)
    checked = Balance()
    checked.feed(page)
    assert not checked.open
    assert re.findall(r"<h2[^>]*>([^<]+)</h2>", page) == PARTS
    assert len(page.encode()) < 90_000 and all(layout.escape(s.name) in page for s in report.signals)
    # Without the links: "Korea JoongAng Daily" is the name of a paper.
    shown = text(re.sub(r"<a .*?</a>", "", layout.page(replace(report, sample="", health=[]), words, IMAGES)))
    assert not re.search(r"\b(nan|today|yesterday|daily|overnight)\b", shown, re.I)
    assert not re.search(r"\bNone\b(?! of| has|\. )", shown)


def test_every_link_is_a_dated_source(finished):
    report, words = finished
    page = layout.page(report, words, IMAGES)
    links = re.findall(r"<a href='([^']+)'[^>]*>([^<]+)</a>", page)
    assert links and all(url.startswith("http") and re.search(r", \d{1,2} [A-Z][a-z]{2}$", shown) for url, shown in links)


def test_text_from_outside_cannot_break_the_page():
    report, words = load("2026-12-25")
    report.news[0] = replace(report.news[0], source="<b>A&B</b>", url="https://x.example/?a='><script>")
    words = replace(words, headline="<script>alert(1)</script>", changed=[Said("5 < 6", [report.news[0].number])])
    page = layout.page(report, words, IMAGES)
    assert "<script>" not in page and "&lt;b&gt;A&amp;B&lt;/b&gt;" in page and "5 &lt; 6" in page


def test_the_subject_says_what_changed():
    report, _ = load("2026-12-25")
    assert layout.title(report) == "Memory Cycle Weekly, 25 Dec: no signal changed"
    move = Move("t1_spot_decline", PARTIAL, FIRED, D("2026-12-23"))
    assert layout.title(replace(report, moves=[move], phase_before=4)).endswith("1 signal changed, phase 5 begins")
    assert layout.title(replace(report, moves=[replace(move, undone=True)])).endswith("no signal changed")
    assert layout.title(load("2026-07-31")[0]).endswith("3 signals changed, tape alarm now 3 · SELL")
    assert layout.headline(replace(report, moves=[move])) == "1 signal changed: DRAM price."


def test_what_came_and_went_and_what_was_missed_is_shown():
    report, words = load("2026-12-25")
    there = Move("t1_spot_decline", PARTIAL, FIRED, D("2026-12-22"), "Spot fell below the line", undone=True)
    back = Move("t1_spot_decline", FIRED, PARTIAL, D("2026-12-24"), "Spot recovered", undone=True)
    late = replace(report, moves=[there, back], period=type(report.period)(D("2026-12-11"), D("2026-12-25")), down=["Google"])
    shown = text(layout.page(late, words, IMAGES))
    assert "Tue 22 Dec Partially fired → Fired; Thu 24 Dec Fired → Partially fired. Spot recovered" in shown
    assert "covers 2 weeks" in shown and "Not reachable this week: Google." in shown


def test_a_step_back_shows_its_reason():
    report, words = load("2026-12-25")
    move = Move("t2_ltas_signed", FIRED, NOT_FIRED, D("2026-12-23"), "Contract ended", "The five-year contract was cancelled")
    page = text(layout.page(replace(report, moves=[move]), words, IMAGES))
    assert "Stepped back because: The five-year contract was cancelled" in page


def test_charts_are_pictures(finished):
    for picture in (price_chart(finished[0]), dram_chart(finished[0])):
        assert picture.startswith(b"\x89PNG") and 10_000 < len(picture) < 120_000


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
