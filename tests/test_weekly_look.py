"""The short weekly page is still the owner's own email: same rules, colours, boxes and order of sections."""
import html
import re
from dataclasses import replace
from pathlib import Path

import pytest

from src.config import INDICATORS, SECTION_4_ONLY_INDICATORS
from src.email_module import template
from src.weekly import layout, look, store
from src.weekly.catalog import ESTIMATES, ORDER
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Source

SAMPLES = Path(__file__).parent / "weekly_samples"
DAILY = Path(template.__file__).read_text(encoding="utf-8")
IMAGES = {name: f"cid:{name}" for name in ("cycle", "matrix", "spot", "captive", "spectrum")}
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
    assert ours == [rule for rule in daily if rule[0] in names] and len(ours) > 30
    used = {kind for kinds in re.findall(r"class='([^']+)'", page) for kind in kinds.split()}
    left_out = {kind for name, _ in daily if name not in names for kind in re.findall(r"\.([\w-]+)(?=,|$)", name)}
    assert not used & left_out          # nothing on the page waits for a rule that is not there


def test_no_style_rule_is_carried_along_for_nothing():
    """Everything a week can bring together: both samples, a phase change, all pictures, every answer of a source."""
    pages = []
    for name in ("2026-12-25", "2026-07-31"):
        report, words = store.load(SAMPLES / f"{name}.json")[:2]
        found = [Source(kind, "rss", kind) for kind in layout.HEALTH]
        pages.append(layout.page(replace(report, phase_before=4, sources=found), words, IMAGES))
    used = {kind for kinds in re.findall(r"class='([^']+)'", " ".join(pages)) for kind in kinds.split()}
    known = {kind for name, _ in rules(look.STYLE) for kind in re.findall(r"\.([a-z][\w-]*)", name)}
    assert known - used == set(), "rules without use"
    assert used - known == set(), "names without a rule"


def test_the_sections_stand_where_the_daily_email_has_them(page):
    """The same numbers in the same order, so the owner finds everything at its place."""
    daily = re.findall(r"<h2[^>]*>(\d\w?)\. ", DAILY)
    assert daily == ["1", "2", "3", "4", "5", "5b", "6", "7"]
    assert re.findall(r"<h2[^>]*>(\d\w?)\. ", page) == daily and page.index("<h2>Executive summary") < page.index("<h2>1. ")
    for heading in ("1. Performance overview", "2. Where we stand in the cycle"):
        assert f">{heading}" in DAILY and f"<h2>{heading}</h2>" in page
    assert ">5b. EPS Revisions Watch" in DAILY and "<h2>5b. Analyst sentiment</h2>" in page       # it looks at more now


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


def test_a_change_has_the_colours_and_headings_of_the_daily_email():
    code = DAILY.split("# Pick colors by destination")[1].split("# Unknown destination")[0]
    for status, colors in look.CHANGE.items():
        part = code.split(f'to_status == "{status}"')[1].split("elif")[0]
        assert re.findall(r'(?:bg|border|text)_color = "(#\w+)"', part) == list(colors), status
    assert set(look.CHANGE) == {FIRED, PARTIAL, NOT_FIRED}
    ours = Path(layout.__file__).read_text(encoding="utf-8")
    for heading in ("NEW TRIGGER EVENT — ", "SIGNAL DOWNGRADE — ", "⏭ STAGE PROGRESSION — "):
        assert heading in DAILY and heading in ours, heading
    stage = DAILY.split("def _build_progression_banner")[1].split("\ndef ")[0]
    assert all(color in stage for color in look.STAGE)


def test_the_box_of_the_alarm_is_that_of_the_daily_email():
    box = DAILY.split('if level >= 3:\n        box_bg')[1].split("comp_bits")[0]
    found = [tuple(re.findall(r"#\w+", line)) for line in box.splitlines() if "#" in line]
    assert found == [look.ALARM[level][1] for level in (3, 2, 1)] and all(look.ALARM[n][0] in box for n in (1, 2, 3))
    report, words = store.load(SAMPLES / "2026-12-25.json")[:2]
    daily = html.unescape(re.search(r'head = f"\{icon\} (TAPE CIRCUIT BREAKER — LEVEL) ', DAILY)[1])
    assert f"🛑 {daily} 3: " in html.unescape(layout.page(report, words, IMAGES))


def test_the_rows_stand_in_the_order_of_the_daily_email(page):
    """By tier and id. The captive ratio and the competitors stand in section 4 only, as the owner decided."""
    ids = [i.id for i in sorted(INDICATORS, key=lambda i: (i.tier, i.id)) if i.id in ORDER]
    names = {i.id: layout.escape(i.short_label) for i in INDICATORS} | {ESTIMATES: "Analyst sentiment"}
    third, fourth = page.split("<h2>3. ")[1].split("<h2>4. ")[0], page.split("<h2>4. ")[1].split("<h2>5. ")[0]
    rows = [r for r in re.findall(r"<tr><td><strong>([^<]+)</strong>", third)]
    assert rows == [names[i] for i in ids if i not in SECTION_4_ONLY_INDICATORS] and len(rows) == 23
    for signal_id in SECTION_4_ONLY_INDICATORS & set(ORDER):
        assert names[signal_id] in fourth and names[signal_id] not in third


def test_the_sources_are_counted_as_in_the_daily_email():
    pills = re.findall(r"validation-(\w+)'>[A-Z]+ \{\w+_count\}", DAILY)
    assert list(layout.HEALTH) == pills


def test_the_bar_of_the_captive_ratio_has_the_parts_of_the_owners_sketch():
    daily = DAILY.split("def _build_dhcr_spectrum_bar")[1].split("\ndef ")[0]
    ranges = [(int(low), int(high)) for low, high in re.findall(r'"score_range": \((\d+), (\d+)\)', daily)]
    texts = [re.findall(rf'"{key}": "([^"]+)"', daily)
             for key in ("color", "memory_type", "memory_detail", "moat", "moat_detail")]
    assert [zone[0] for zone in layout.SPECTRUM] == [low for low, _ in ranges] and len(ranges) == 5
    assert [tuple(t.replace("\u00a0", " ") for t in zone[1:]) for zone in layout.SPECTRUM] == list(zip(*texts))


# ----------------------------------------------------------------- on a phone

def test_figures_and_badges_stay_whole(page):
    """The daily rule for cells breaks a long word anywhere, a price as well: "1,178,0 / 00 KRW"."""
    whole = next(names for names, body in rules(look.OWN) if "word-break: normal" in body)
    assert whole == ".n, .tg td, .status-badge"
    assert "word-break: break-word" in dict(rules(look.SHARED))["td"] and "(max-width: 760px)" in look.OWN
    assert page.count("<table class='tg'") == 4         # prices, research, analysts, calendar


def test_no_table_is_wider_than_a_phone(page):
    """Each table either turns into blocks or has at most seven narrow columns on a phone."""
    assert page.count("<table><tbody><tr><td class='pic'") == 2         # two pairs of pictures: blocks on a phone
    for attributes, body in re.findall(r"<table( [^>]*)>(.*?)</table>", page, re.S):
        head = re.search(r"<thead><tr>(.*?)</tr>", body, re.S)
        columns = len(re.findall(r"<th(?![^>]*wide)", head[1]))
        assert "class='st'" in attributes or columns <= 7, attributes


def test_large_changes_do_not_touch_on_a_phone(page):
    first = page.split("<h2>1. ")[1].split("<h2>2. ")[0]
    cells = re.findall(r"<td class='n nb'>(.*?)</td>", first)
    assert len(cells) == 14 * 6
    for cell in cells:
        assert re.fullmatch(r"[−+±]\d{1,3}(\.\d{1,2})?%|n/a", re.sub(r"<[^>]+>", "", cell)) and len(cell) < 45, cell


def test_each_text_of_a_signal_has_its_name_on_a_phone(page):
    """Where the table turns into blocks its heads are gone, so each cell names itself."""
    third = page.split("<h2>3. ")[1].split("<h2>4. ")[0]
    assert set(re.findall(r"<th[^>]*>([^<]+)</th>", third)) == {
        "Indicator", "What we look for", "Where we stand", "New this week"}
    rows = re.findall(r"<tr><td><strong>.*?</tr>", third, re.S)
    for row in rows:
        name, *texts = re.findall(r"<td.*?</td>", row, re.S)
        assert name.count("status-badge") == 1
        assert [re.search(r"<span class='lb'>([^<]+):</span> \S", t)[1] for t in texts] == ["Look for", "Now", "New"], name
    wide, narrow = look.OWN.split("@media")
    assert ".lb { display: none; }" in wide and ".lb { display: inline !important;" in narrow and len(rows) == 23
