"""The writer: gets finished facts, gives short sentences, and cannot move a status or a date."""
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

import weekly_world as world
from src.weekly import before, check, layout, store, writer
from src.weekly.catalog import BY_CODE, CATALOG, DEEP, EARNINGS, FIRST_FALL, RIVALS, SPREAD
from src.weekly.model import FIRED, PARTIAL, Move
from src.weekly.stories import Story
from src.weekly.words import Said, Words
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.fixture
def december():
    return store.load(SAMPLES / "2026-12-25.json")[0]


@pytest.fixture
def july():
    return store.load(SAMPLES / "2026-07-31.json")[0]


def test_the_material_holds_everything_that_is_settled(july):
    note = writer.Note("Cuts pile up.", "Four brokers.", file="Daily report of Fri 24 Jul: Two cuts.")
    given = writer.material(replace(july, results=["Micron: earned 39.93 per share."]), {"t2_eps_revisions": note}, "Calm.")
    for line in ("PERIOD: Fri 24 Jul (last report) to Fri 31 Jul 2026.", "Tape alarm: 3 · SELL, last report 0 · Clear",
                 "Why the alarm changed: ", "The cycle is ripe. Phase 5 begins when", "- t2_eps_revisions | Analyst sentiment |",
                 "Cuts pile up. | Four brokers. | Daily report of Fri 24 Jul: Two cuts. | Morgan Stanley and Goldman Sachs turn "
                 "(downgrade, 10% cut, sell call), or one",
                 "\n\nLAST RESULTS (each in the currency of the company)\n- Micron: earned 39.93 per share.\n\nNEWS (",
                 "Days of 4% or more:", "ANALYST HOUSES\nAll three stocks together: 10 of 59 analyst houses have turned, among them "
                 "Morgan Stanley (warned investors).\nSK Hynix: Fired. 9 of 34 ",
                 "- Wed 29 Jul | Mirae Asset | Mirae Asset cut its SK Hynix target from ₩4.2M to ₩2.8M (−33%)",
                 "As a count: SK Hynix: 9 targets cut, 4 raised; Samsung: 4 targets cut, 1 raised", "COMING EVENTS",
                 "THE LAST REPORT SAID (known to the reader, not news)\nCalm."):
        assert line in given, line
    rows = given.split("ALL SIGNALS (")[1].split("\n\n")[0].splitlines()[1:]
    assert [row.split(" | ")[0] for row in rows] == [f"- {s.id}" for s in july.signals] and len(rows) == 25
    assert all(CATALOG[s.id].fires in row and CATALOG[s.id].ends in row for s, row in zip(july.signals, rows))
    assert [row.rpartition(" | ")[2] for row in rows] == [
        " + ".join(writer.wanted(july, s)) or "nothing" for s in july.signals]
    pe = next(s for s in july.signals if s.id == "t2_pe_compressed")
    assert f"| {pe.reading}. {pe.fresh} |" in next(row for row in rows if pe.id in row)     # what the reader sees beside it


def test_the_writer_sees_the_text_it_replaces(december):
    """What a signal rests on would be lost after a week, if only the newest assessment came along."""
    asked, calm = "t2_ltas_signed", "t4_layoffs"
    stand = "SK Hynix has booked its HBM through 2029."
    news = [replace(december.news[0], signals=[asked], title="SK Hynix signs $40 billion of contracts")]
    report = replace(december, signals=[replace(s, stand=stand, reading="") if s.id in (asked, calm) else s for s in december.signals],
                     news=news)
    rows = {row.split(" | ")[0][2:]: row for row in writer.material(report, {asked: writer.Note("Longer.", file="Of 18 Dec: Long.")}
                                                                    ).splitlines() if " | " in row and row.startswith("- t")}
    assert f"| — | Longer. | — | Of 18 Dec: Long. In the last report: {stand} |" in rows[asked] and rows[asked].endswith("| stand + line")
    assert f"| {stand.rstrip('.')} | — | — | — |" in rows[calm] and rows[calm].endswith("| nothing")


def test_a_new_text_on_where_a_signal_stands_is_about_the_same_matter(december):
    """ASML signed a deal, and the text on its bookings was gone."""
    old = "No ASML or Applied Materials bookings down 10% in a quarter; no book-to-bill below 1.0 reported."
    report = replace(december, signals=[replace(s, stand=old, reading="") if s.id == "t3_wfe_orders_crack" else s for s in december.signals])
    stays = lambda text: "t3_wfe_orders_crack" not in writer.settled(report, Words("", [], stands={"t3_wfe_orders_crack": Said(text)})).stands
    assert stays("EUV orders double in 2027 with pricing up 5–10%. ASML and SK Hynix signed a €6.53 billion lithography deal.")
    assert not stays("ASML bookings fell 12% in the fourth quarter.")


def test_a_headline_of_last_december_names_its_year(december):
    """“Q1 Next Year” of 30 December came into a report of January as it was."""
    news = [replace(december.news[0], title="NAND to fall in Q1 Next Year; DRAM to rise", why="DRAM rises next year.")]
    given, proofs = (writer.material(replace(december, news=news), {}, own=own) for own in (False, True))
    assert "in Q1 Next Year (2027); DRAM to rise | DRAM rises next year (2027). |" in given and "(2027)" not in proofs


def test_the_writer_sees_from_which_news_an_assessment_comes(july):
    item, note = july.news[3], "Cuts pile up."
    known = [Story(n.title, n.source, n.url, n.day) for n in (item, july.news[0])]
    gone = Story("Not printed", "S", "u", item.day)
    given = writer.material(july, {"t4_layoffs": writer.Note(note, rests=[known[0], gone, known[1]])}, "Calm.")
    assert f"| {note} (from news {item.number}, {july.news[0].number}) | " in given
    proven = writer.material(july, {}, "Calm.", news=False)
    assert note not in proven and item.title in given and "\nNEWS (" not in proven and "ANALYST HOUSES\n" in proven


def test_the_cases_and_the_listing_are_not_mentioned(december):
    given = writer.material(december, {}) + writer.RULES
    for word in ("SCENARIO", "scenario", "bear case", "bull case", "base case", "chance", "US listing", "ADR"):
        assert word not in given, word


def test_the_writer_is_asked_only_for_what_no_figure_says(december):
    """Where a signal stands: its figure, else the last sentence until there is a newer one."""
    calm = replace(december, signals=[replace(s, stand="" if s.reading else "So it was.") for s in december.signals])
    for s in calm.signals:
        wanted, news = writer.wanted(calm, s), calm.news_on(s)
        assert wanted == (["card"] if s.id in DEEP else ["line"] * (news and s.id not in (EARNINGS, SPREAD))), s.id     # figures
    first = [s for s in december.signals if not s.reading and not s.stand and s.id not in {*BY_CODE, *DEEP}]
    assert first and all("stand" in writer.wanted(december, s) for s in first)        # nothing known yet: always asked


CUTS = "t1_demand_destruction"
IDC = "IDC forecasts PC shipments −13.9% and smartphones −14.0% in 2026. TrendForce cut 2027 AI server growth to 28–29%."


def on_cuts(report, *titles, status=FIRED):
    """The report with these news on “PC/smartphone cuts”, where IDC's forecast is on file."""
    signals = [replace(s, status=status, before=FIRED, stand=IDC if status == FIRED else "", reading="") if s.id == CUTS else s
               for s in report.signals]
    return replace(report, signals=signals, news=[replace(report.news[0], number=n, title=t, signals=[CUTS], own="")
                                                  for n, t in enumerate(titles, 1)])


@pytest.mark.parametrize("title, text, stays", [
    # the second trial: the forecast behind the status made way for this
    ("Industry Favors ‘Lower Specs’; NAND Prices to Fall 3–8% in Q1", "OEMs raising device prices to offset memory costs; consumers "
     "rejecting high specs; SK Hynix cutting China demand estimates; Samsung's worst quarter since 2000.", True),
    ("TrendForce Says Soaring Memory Costs Dent Gadget Sales", "TrendForce says memory costs dent gadget sales.", True),
    ("IDC cuts its 2027 PC forecast to −8%", "IDC sees PC shipments down 8% in 2027.", False),
    ("SK Hynix: earnings call", "TrendForce and SK Hynix see fewer phones.", False),
    ("SK Hynix: earnings call", "Buyers wait.", True)])
def test_where_a_signal_stands_changes_only_with_a_newer_figure_of_the_same_source(december, title, text, stays):
    report = on_cuts(december, title)
    words = Words("H.", [], stands={CUTS: Said(text)})
    assert (CUTS in writer.settled(report, words).stands) is not stays
    assert stays is False or "stand" not in writer.wanted(report, report.signal(CUTS)) or "call" in title
    changed = on_cuts(december, title, status=PARTIAL)          # with another status the old text says nothing any more
    assert CUTS in writer.settled(changed, words).stands and "stand" in writer.wanted(changed, changed.signal(CUTS))


def test_an_old_text_comes_back_on_the_page_and_in_the_next_report(december):
    words = Words("H.", [], stands={CUTS: Said("Consumers reject high specs.")})
    report = on_cuts(december, "Too expensive, not buying")
    kept = writer.settled(report, words)
    assert IDC.split(".")[0] in layout.page(report, kept, {})
    assert before.from_weekly(report, kept, world.before().carry).stands[CUTS] == IDC


def test_changes_that_follow_from_figures_are_told_by_the_program(december):
    day = december.period.end
    report = replace(december, moves=[Move(i, FIRED, PARTIAL, day, "R") for i in (SPREAD, FIRST_FALL, "t4_layoffs")])
    assert writer.per_signal(report)["moves"] == ["t4_layoffs"]
    asked = writer.request(report, "x")["messages"][0]["content"]
    assert asked.endswith("so no point may be about one of these:\n- Spot/contract inverted: R\n- Contract first decline: R\n- Layoffs / fab idling: R")
    assert "Printed right above" not in writer.request(replace(december, moves=[]), "x")["messages"][0]["content"]
    told = {i: Said("Spot recovered.") for i in (SPREAD, FIRST_FALL, "t4_layoffs")}
    assert list(writer.settled(report, Words("H.", [], moves=told)).moves) == ["t4_layoffs"]


def test_an_empty_text_where_an_old_one_stands_is_no_fault(december):
    """The writer may leave it empty if the week brought nothing newer. Only a signal without any text needs one."""
    report = on_cuts(december, "IDC cuts its 2027 PC forecast to −8%")
    missing = lambda r: [p.place for p in check.problems(r, Words("", []), "") if p.what == "has no text" and CUTS in p.place]
    assert "stand" in writer.wanted(report, report.signal(CUTS)) and missing(report) == []
    assert missing(on_cuts(december, "IDC cuts its forecast", status=PARTIAL)) == [f"stands/{CUTS}"]


def test_the_writer_is_told_less_than_the_check_allows():
    """A few words too many are not worth a second question."""
    told = {"headline": 20, "points": 28, "next": 30, "moves": 35, "stands": 20, "lines": 16, "cards": 30, "news": 20}
    parts = writer.RULES.split("The parts\n")[1]
    assert set(told) == set(check.LIMITS)
    for place, most in told.items():
        assert f"at most {most} words" in parts and most < check.LIMITS[place] <= most * 1.35, place
    assert "points: 6 entries" in parts and "the first four that hold" in parts and check.POINTS == 4
    assert f"news: at most {check.NEWS} entries" in parts


def test_the_writer_sees_which_changes_are_only_watched(december):
    move = lambda signal_id: Move(signal_id, FIRED, PARTIAL, december.period.end, "R", "E")
    given = writer.material(replace(december, moves=[move(RIVALS), move("t2_ltas_signed")]), {})
    changed = given.split("SIGNALS THAT CHANGED\n")[1].split("\n\n")[0].splitlines()
    assert ["(watched, not counted) |" in line for line in changed] == [True, False]
    assert "Of a signal that is \"watched, not counted\" say that the indicator changed" in writer.RULES


def test_a_calm_week_has_no_changes(december):
    assert "SIGNALS THAT CHANGED\nNone.\n\n" in writer.material(replace(december, moves=[]), {})


def answer(**changes):
    raw = {"headline": "H.", "points": [{"text": "Spot: A.", "news": [2, 2, 1]}], "next": {"text": "N.", "news": []},
           "moves": [{"signal": "t1_spot_decline", "text": "M.", "news": []}],
           "stands": [{"signal": "t4_layoffs", "text": "No job cuts."}],
           "lines": [{"signal": "t1_spot_decline", "text": "S.", "news": [3]}, {"signal": "t4_layoffs", "text": "", "news": []}],
           "news": [{"text": "I.", "news": [1]}, {"text": " ", "news": []}]}
    return json.dumps({**raw, **changes})


def test_the_answer_becomes_words():
    got = writer.read(answer())
    assert got.points[0].news == [2, 1] and got.moves["t1_spot_decline"].text == "M." and got.next.text == "N."
    assert got.lines["t1_spot_decline"].news == [3] and got.lines["t4_layoffs"].text == "" and [s.text for s in got.news] == ["I."]
    assert got.stands["t4_layoffs"] == Said("No job cuts.")
    cut = writer.read(answer()[:-60])                    # cut off at the end: the rest is still used
    assert cut.headline == "H." and cut.points
    for nonsense in ("Sorry, no.", "[]", '{"headline": ""}'):
        with pytest.raises(ValueError):
            writer.read(nonsense)


def test_the_question_names_every_text_the_page_needs(december, july):
    """The form lets only these signals through. The check finds one that was forgotten."""
    read = [Move(i, FIRED, PARTIAL, D("2026-12-23"), "R") for i in ("t4_layoffs", SPREAD)]
    for report in (replace(december, moves=read), replace(july, moves=read)):
        question = writer.request(report, "x")
        form, asked = question["output_config"]["format"]["schema"], question["messages"][0]["content"]
        assert form == writer.schema(report) and form["required"] == list(json.loads(answer()))
        for part, ids in (("moves", ["t4_layoffs"]),
                          ("stands", [s.id for s in report.signals if "stand" in writer.wanted(report, s)]),
                          ("lines", [s.id for s in report.signals if {"line", "card"} & set(writer.wanted(report, s))])):
            assert ids and form["properties"][part]["items"]["properties"]["signal"]["enum"] == ids
            assert f"\n- {part}: {', '.join(ids)}" in asked
    calm = replace(december, moves=[])
    assert "moves" not in writer.schema(calm)["properties"] and writer.read('{"headline": "H."}').moves == {}
    assert "\n- moves: none\n" in writer.request(calm, "x")["messages"][0]["content"]


def test_the_form_of_the_answer_does_not_grow_with_the_news(december):
    """The third preview failed on this: the service refuses a form it finds too large."""
    parts = lambda form: json.dumps(form).count('"type"')
    news = [replace(december.news[0], number=n, signals=[s.id]) for n, s in enumerate(december.signals, 1)]
    busy = replace(december, news=news, moves=[Move(s.id, FIRED, PARTIAL, december.period.end, "R", "E")
                                               for s in december.signals])
    assert len(writer.per_signal(busy)["lines"]) == len(december.signals) - 2 > len(writer.per_signal(december)["lines"])
    few = replace(december, moves=[Move("t4_layoffs", FIRED, PARTIAL, december.period.end, "R", "E")])
    assert parts(writer.schema(busy)) == parts(writer.schema(few)) == 32


def test_a_late_report_says_until_when_its_news_go(december):
    news = [replace(december.news[0], day=D("2026-12-28"))]
    assert "The news go on until Mon 28 Dec. All of them belong" in writer.material(replace(december, news=news), {})
    news = [replace(december.news[0], day=D("2026-12-24"))]
    assert "The news go on" not in writer.material(replace(december, news=news), {})


# -------------------------------------------------------- the second reading

def writing(monkeypatch, tmp_path, *answers, second=None):
    """Has the made-up week written; the writer gives these answers one after the other."""
    left = list(answers)

    def told(text):
        change = left.pop(0)
        return change if isinstance(change, str) else {**world.written(text), **change}
    ai = world.AI(report=told, second=second)
    page, words = world.finished(tmp_path, monkeypatch, ai)
    assert not left
    return page, words, {kind: [t for k, t in ai.asked if k == kind] for kind in ("report", "second")}


BAD_NEXT = {"next": {"text": "Targets fell overnight.", "news": []}}


def corrects(place, text, verdict="changed", news=()):
    return {"texts": [{"place": place, "unproven": "x", "verdict": verdict, "text": text, "news": list(news)}]}


def test_every_text_is_read_a_second_time(monkeypatch, tmp_path):
    page, words, asked = writing(monkeypatch, tmp_path, {})
    assert len(asked["report"]) == len(asked["second"]) == 1 and "<faults>\nnone\n</faults>" in asked["second"][0]
    assert words.headline == "Memory prices fell a little further." and not any("Text check" in line for line in page.health)


def test_a_wrong_sentence_is_corrected(monkeypatch, tmp_path):
    page, words, asked = writing(monkeypatch, tmp_path, {"headline": "SK Hynix fell 77% today."},
                                 second=corrects("headline", "SK Hynix fell."))
    assert words.headline == "SK Hynix fell." and "figure that was not in the material: 77 in: SK Hynix" in asked["second"][0]
    assert not any("Text check" in line for line in page.health)


def test_what_is_still_wrong_is_left_out_and_said(monkeypatch, tmp_path):
    page, words, _ = writing(monkeypatch, tmp_path, {"headline": "SK Hynix fell 77%.", **BAD_NEXT},
                             second=corrects("headline", "SK Hynix fell 78%."))
    assert words.headline == "No signal changed this week." and words.next.text == ""
    assert "Text check: 2 sentences left out, because no source said so or because they told something twice." in page.health


def test_a_text_that_nothing_proves_is_dropped(monkeypatch, tmp_path):
    page, words, _ = writing(monkeypatch, tmp_path, {}, second=corrects("next", "", "drop"))
    assert words.next.text == "" and words.headline and not any("Text check" in line for line in page.health)


def test_a_forgotten_text_is_added(monkeypatch, tmp_path):
    """The form has no place of its own for each of them."""
    left_out = []

    def told(text):
        plain = world.written(text)
        left_out.append(plain["stands"].pop(0)["signal"])
        return plain
    ai = world.AI(report=told, second=lambda text: corrects(f"stands/{left_out[0]}", "Stocks are low."))
    _, words = world.finished(tmp_path, monkeypatch, ai)
    asked = [t for kind, t in ai.asked if kind == "second"]
    assert len(asked) == 1 and f"\nstands/{left_out[0]}: has no text\n" in asked[0]
    assert words.stands[left_out[0]].text == "Stocks are low."


def test_without_a_second_reading_the_check_by_code_still_holds(monkeypatch, tmp_path):
    page, words, _ = writing(monkeypatch, tmp_path, BAD_NEXT, second="I cannot do that.")
    assert words.headline == "Memory prices fell a little further." and not words.next.text
    assert "The second reading of the texts brought no usable answer." in page.health
    assert "Text check: 1 sentence left out, because no source said so or because it told something twice." in page.health


def test_an_answer_that_is_no_report_is_asked_again(monkeypatch, tmp_path):
    _, words, asked = writing(monkeypatch, tmp_path, "I cannot do that.", {})
    assert words.headline and "Answer with the complete JSON" in asked["report"][1] and len(asked["second"]) == 1
    with pytest.raises(RuntimeError, match="no usable text"):
        writing(monkeypatch, tmp_path / "again", "No.", "No.")


def test_an_answer_that_was_cut_off_is_asked_again(monkeypatch, tmp_path):
    ai = world.AI()
    create = ai._create
    ai._create = lambda **q: SimpleNamespace(**{**vars(create(**q)), **(
        {"stop_reason": "max_tokens"} if q.get("system") == writer.RULES and ai.kinds().count("report") == 1 else {})})
    _, words = world.finished(tmp_path, monkeypatch, ai)
    assert words.headline and ai.kinds().count("report") == 2 and ai.kinds().count("second") == 1


def test_without_a_summary_there_is_no_report(monkeypatch, tmp_path):
    bad = {"points": [{"text": "Prices fell 77%.", "news": []}]}
    with pytest.raises(RuntimeError, match="nothing is left"):
        writing(monkeypatch, tmp_path, bad, bad)


def test_a_story_is_told_once_and_too_many_entries_are_cut(monkeypatch, tmp_path):
    say = lambda text, *news: {"text": text, "news": list(news)}
    points = ["Rents: rise again.", "Buyers: wait.", "Taxes: stay low.", "Makers: build new plants.", "Costs: fall."]
    wordy = {"points": [say(p, 1) for p in (points[0], "Rents: still rise.", *points[1:])],
             "news": [say("Again: x.", 1), say("New: y.", 2), say("Same: z.", 2)]}
    _, words, _ = writing(monkeypatch, tmp_path, wordy)
    assert [s.text for s in words.points] == points[:4]
    assert [s.text for s in words.news] == ["New: y."]


def test_the_writer_cannot_change_a_status(monkeypatch, tmp_path):
    """It answers with a status of its own: neither the report nor the page takes it over."""
    def told(text):
        plain = world.written(text)
        plain["lines"][0]["text"] = "It has fired."
        plain["moves"] = [{"signal": "t1_lead_times", "text": "It is fully fired.", "news": []}]
        return plain
    page, words = world.finished(tmp_path, monkeypatch, world.AI(report=told))
    assert page.signal("t1_lead_times").status == "Not fired" and not page.last_moves
    assert "t1_lead_times" not in words.moves


def test_a_change_is_told_with_its_reason(monkeypatch, tmp_path):
    ai = world.AI(topics={"supply contract": ["t4_capex_slashed"]}, opinions={"t4_capex_slashed": {
        "fired_status": FIRED, "deciding": 1, "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    page, words = world.finished(tmp_path, monkeypatch, ai)
    move, = page.last_moves
    assert (move.id, move.before, move.after, move.day) == ("t4_capex_slashed", PARTIAL, FIRED, D("2027-01-07"))
    given = [t for kind, t in ai.asked if kind == "report"][0]
    assert f"Micron stops a second plant. | decided by news {move.news[0]}" in given
    assert words.moves["t4_capex_slashed"].text == "The news of the week decided this."


def test_a_wrong_note_of_the_first_steps_reaches_the_writer_but_not_the_second_reader(monkeypatch, tmp_path):
    _, _, asked = writing(monkeypatch, tmp_path, {})
    assert "Says: SK Hynix raises HBM output" in asked["report"][0] and "SK Hynix raises HBM output" in asked["second"][0]
    assert "Says: " not in asked["second"][0] and "Assessment of t" not in asked["second"][0]
