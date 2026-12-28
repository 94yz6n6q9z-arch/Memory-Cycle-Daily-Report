"""The weekly page looks like the daily email: same rules, colours, headings and order."""
import ast
import html
import re
from dataclasses import replace
from pathlib import Path

import pytest

from src.config import INDICATORS, SECTION_4_ONLY_INDICATORS, TOP_5_INDICATORS
from src.email_module import template
from src.weekly import layout, look, store
from src.weekly.catalog import CAPTIVE, DEEP, LISTING, RIVALS
from src.weekly.charts import CHARTS
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Move, Source

SAMPLES = Path(__file__).parent / "weekly_samples"
DAILY = Path(template.__file__).read_text(encoding="utf-8")
IMAGES = {name: f"cid:{name}" for name in CHARTS}
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def rules(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [(" ".join(names.split()), " ".join(body.split())) for names, body in RULE.findall(css)]


@pytest.fixture(params=["2026-12-25", "2026-07-31"])
def page(request):
    return layout.page(*store.load(SAMPLES / f"{request.param}.json")[:2], IMAGES)


def test_the_style_rules_are_those_of_the_daily_email(page):
    daily, ours = rules(re.search(r"<style>(.*?)</style>", DAILY, re.S)[1]), rules(look.SHARED)
    names = {name for name, _ in ours}
    assert ours == [rule for rule in daily if rule[0] in names] and len(ours) > 45
    used = {kind for kinds in re.findall(r"class='([^']+)'", page) for kind in kinds.split()}
    left_out = {kind for name, _ in daily if name not in names for kind in re.findall(r"\.([\w-]+)", name)}
    assert not used & left_out          # nothing on the page waits for a rule that is not there


def test_a_change_of_the_daily_headings_is_noticed(page):
    """Same sections in the same order. Only "daily status" became "weekly status"."""
    daily = re.findall(r"<h2[^>]*>(\d[^<]*)</h2>", DAILY)
    names = [h.replace("daily status", "weekly status").replace("t2_eps_revisions ", "").replace("&", "&amp;") for h in daily]
    assert len(names) == 8
    assert re.findall(r"<h2[^>]*>([^<]+)</h2>", page) == ["Executive summary", *names]


def test_the_notes_under_the_headings_are_kept():
    """The daily email explains some sections in a small grey line right below the heading."""
    assert ".nt { font-size: 12px; color: #5F5E5A; margin-top: 0; }" in look.STYLE
    report, words = store.load(SAMPLES / "2026-07-31.json")[:2]
    ours = layout.page(replace(report, sources=[Source("A", "api", "warn")]), words, IMAGES)
    for section in ("2", "6", "7"):
        daily = DAILY.split(f"<h2 id='section-{section}'>")[1][:200]
        assert "<p style='font-size:12px;color:#5F5E5A;margin-top:0'>" in daily
    for section in ("2", "5b", "6", "7"):
        assert ours.split(f"<h2 id='section-{section}'>")[1].split("</h2>")[1].startswith("<p class='nt'>")


def test_gmail_keeps_the_style_block(page):
    """Gmail drops a block of more than 8,192 letters, and rules it does not know."""
    block, = re.findall(r"<style>(.*?)</style>", page, re.S)
    assert len(block) < 8192
    assert not re.search(r"::|\[|:not|@import|@font-face|var\(", block) and block.count("@") == 1
    assert "position:" not in page and "<script" not in page and "<svg" not in page and "display:flex" not in page


def test_status_badges_keep_their_colours():
    """White text on "Partially fired" too, as the owner of the report decided."""
    assert (look.BADGE[FIRED], look.BADGE[PARTIAL], look.BADGE[NOT_FIRED]) == ("fi", "pa", "no")
    for status, text in ((FIRED, "#fff"), (PARTIAL, "#fff"), (NOT_FIRED, "#1a1a1a")):
        rule = f".{look.BADGE[status]} {{ background: {template.STATUS_COLORS[status]}; color: {text}; }}"
        assert rule in look.STYLE
        assert look.badge(status) == f"<span class='status-badge {look.BADGE[status]}'>{status}</span>"
    assert "background:#ccc" in look.badge("No figure")


def test_the_boxes_on_top_use_the_words_of_the_daily_email():
    """If the daily text of such a box is changed, the weekly one has to follow."""
    daily = html.unescape(re.sub(r'"\s*\n\s*f?"', "", DAILY))
    ours = layout.Page(*store.load(SAMPLES / "2026-07-31.json")[:2], IMAGES)
    move = lambda signal_id, before, after: Move(signal_id, before, after, ours.r.period.end)
    own = [ours._own_box(move("t3_relative_strength", NOT_FIRED, FIRED)), ours._own_box(move("t2_eps_revisions", NOT_FIRED, FIRED)),
           ours._own_box(move("t2_eps_revisions", NOT_FIRED, PARTIAL))]
    for colors, heading, words, *_ in own:
        assert heading in daily and html.unescape(words).replace("−", "-") in daily, heading
        assert colors[0] == "#FCEBEB" and colors[1] == colors[2] and colors[1] in daily
    stage = ours._changed(move("t2_capex_parabolic", FIRED, PARTIAL))
    assert "STAGE PROGRESSION" not in stage                                # nobody had levelled off in July
    heading = "⏭ STAGE PROGRESSION — CapEx boom signal superseded by plateau"
    assert heading in daily and all(color in daily for color in look.STAGE)


def test_the_deep_dives_are_those_of_the_daily_email(page):
    """In its order too: signal_reasoner.py sorts by id, and the three that are only watched come last."""
    assert DEEP == [*sorted(TOP_5_INDICATORS), CAPTIVE, RIVALS, LISTING]
    assert set(DEEP[5:]) == set(SECTION_4_ONLY_INDICATORS)
    fourth = page.split("id='section-4'")[1].split("id='section-5'")[0]
    assert re.findall(r"<h3>(.+?) &nbsp;", fourth) == [layout.escape(layout.TITLE[i]) for i in DEEP]
    for part in ("What we're looking for:", "Where we stand:", "Latest developments:"):
        assert fourth.count(f"<strong>{part}</strong>") == 8


def test_the_signals_have_the_full_names_and_the_order_of_the_daily_email(page):
    """With the remark behind the name of the two that count most."""
    third = page.split("id='section-3'")[1].split("id='section-4'")[0]
    names = [i.name for i in sorted(INDICATORS, key=lambda i: (i.tier, i.id)) if i.id not in SECTION_4_ONLY_INDICATORS]
    assert re.findall(r"<td[^>]*><strong>(.+?)</strong><br/>", third) == [layout.escape(name) for name in names]
    assert sum(" — " in name for name in names) == 2


def test_the_sources_stand_in_the_order_of_the_daily_email():
    assert list(layout.KINDS) == ast.literal_eval(re.search(r"type_order = (\[.+?\])", DAILY)[1])
    pills = re.findall(r"validation-(\w+)'>[A-Z]+ \{\w+_count\}", DAILY)
    assert list(layout.HEALTH) == pills
    report, words = store.load(SAMPLES / "2026-12-25.json")[:2]
    found = [Source(name, kind, health) for name, kind, health in (
        ("Repair", "internal", "warn"), ("Prices", "yfinance", "warn"), ("Atom", "edgar", "warn"),
        ("Form 4", "edgar", "fail"), ("Calls", "transcript", "fail"), ("Blog", "rss", "warn"))]
    last = layout.page(replace(report, sources=found), words, IMAGES).split("id='section-7'")[1]
    assert re.findall(r"<td class='in'><strong>(.+?)</strong>", last) == [
        "Form 4", "Atom", "Blog", "Prices", "Repair", "Calls"]


def test_the_listing_card_says_when_the_peak_decides():
    """In the words of the daily email, and only while no part of the signal is fired itself."""
    line = "<strong>⚠️ PEAK-COINCIDENCE ESCALATION ACTIVE</strong>"
    report, words = store.load(SAMPLES / "2026-12-25.json")[:2]
    assert line in DAILY and line in layout.page(report, words, IMAGES)
    weak = [replace(p, status=FIRED) if p.key == "8B" else p for p in report.listing]
    assert line not in layout.page(replace(report, listing=weak), words, IMAGES)
    calm = [replace(s, status=PARTIAL) if s.id == LISTING else s for s in report.signals]
    assert line not in layout.page(replace(report, signals=calm), words, IMAGES)


def test_the_parts_of_a_signal_stand_in_its_text(page):
    """No cards or badges of their own, as the owner decided: one badge, in the heading."""
    fourth = page.split("id='section-4'")[1].split("id='section-5'")[0]
    for card, parts in (("Competitor dynamics", ("7A", "7B", "7C", "7D")), ("US ADR / SPO", ("8A", "8B", "8C", "8D"))):
        whole = fourth.split(f"<h3>{card}")[1].split("<h3>")[0]
        assert whole.count("status-badge") == 1 and "<table" not in whole
        stand = whole.split("Where we stand:")[1].split("Latest developments:")[0]
        assert re.findall(r"<br/><strong>(\d[A-D]) [^<]+</strong> — (?:Fired|Partially fired|Not fired|No figure)", stand) \
            == list(parts)


def test_the_bar_of_the_captive_ratio_has_the_parts_of_the_owners_sketch():
    daily = DAILY.split("def _build_dhcr_spectrum_bar")[1].split("\ndef ")[0]
    ranges = [(int(low), int(high)) for low, high in re.findall(r'"score_range": \((\d+), (\d+)\)', daily)]
    texts = [re.findall(rf'"{key}": "([^"]+)"', daily)
             for key in ("color", "memory_type", "memory_detail", "moat", "moat_detail")]
    assert [zone[0] for zone in layout.SPECTRUM] == [low for low, _ in ranges] and len(ranges) == 5
    assert [tuple(t.replace("\u00a0", " ") for t in zone[1:]) for zone in layout.SPECTRUM] == list(zip(*texts))


def test_figures_and_badges_stay_whole(page):
    """The daily rule for cells breaks a long word anywhere, a price as well: "1,178,0 / 00 KRW"."""
    whole = next(names for names, body in rules(look.OWN) if "word-break: normal" in body)
    assert whole == ".n, .tg td, .status-badge, .source-status-badge"
    assert "word-break: break-word" in dict(rules(look.SHARED))["td"] and "(max-width: 760px)" in look.OWN
    assert page.count("<table class='tg'") >= 1


def test_no_table_is_wider_than_a_phone(page):
    """Each table either turns into blocks or has at most seven narrow columns, one of them hidden."""
    for attributes, body in re.findall(r"<table([^>]*)>(.*?)</table>", page, re.S):
        head = re.search(r"<thead><tr>(.*?)</tr>", body, re.S)
        columns = len(re.findall(r"<th(?![^>]*wide)", head[1])) if head else 0
        assert "class='st" in attributes or columns <= 6, attributes


def test_large_changes_do_not_touch_on_a_phone(page):
    first = page.split("id='section-1'")[1].split("id='section-2'")[0]
    cells = re.findall(r"<td class='n nb'>(.*?)</td>", first)
    assert len(cells) == 13 * 5
    for cell in cells:
        phone = re.sub(r"<[^>]+>", "", re.sub(r"<span class='wide'>[^<]*</span>", "", cell))
        assert len(phone) <= 7, phone                   # "+540.1%", while a computer shows "+540.14%"
        assert re.search(r"[−+±]\d{1,3}\.\d\d%|n/a", cell)


def test_every_cell_that_becomes_a_block_is_named(page):
    """On a phone the heads of the tables are gone, so the cells carry their labels."""
    third = page.split("id='section-3'")[1].split("id='section-4'")[0]
    rows = re.findall(r"<tr><td>.*?</tr>", third, re.S)
    assert len(rows) == 23
    for row in rows:
        assert re.findall(r"<span class='lbl g'>([^<]+)</span>", row) == [
            "What we're looking for", "Where we stand", "Latest developments"]
