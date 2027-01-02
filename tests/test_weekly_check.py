"""The check before sending: a sentence that does not fit the report never reaches the reader."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from src.weekly import store
from src.weekly.catalog import DRAM, FIRST_FALL, INSIDERS, LABEL, RIVALS, SPREAD
from src.weekly.check import LIMITS, POINTS, Problem, pared, problems, tidy, without
from src.weekly.figures import amounts, counts, figures, measured, unknown
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Contract, Move, News
from src.weekly.words import Said, Words, sentences
from src.weekly.writer import RULES, material
from weekly_world import D

SAMPLES = Path(__file__).parent / "weekly_samples"


@pytest.fixture
def december():
    report, words, _ = store.load(SAMPLES / "2026-12-25.json")
    return report, words


@pytest.fixture
def july():
    report, words, _ = store.load(SAMPLES / "2026-07-31.json")
    return report, words


STOCKS = "PRICES: SK Hynix, Samsung, Micron. "        # they stand in every material


def found(report, **changes):
    """Problems of a text that consists of these parts only."""
    given = STOCKS + changes.pop("given", "")
    words = Words(**{"headline": "", "points": [], **changes})
    return [p.what for p in problems(report, words, given) if p.drop]


def one(report, text, place="points", news=(), given=""):
    return found(report, given=given, **{place: [Said(text, list(news))]})


@pytest.mark.parametrize("text, what", [
    ("Prices fell again today.", "names a day"), ("Spot slipped overnight.", "names a day"),
    ("The daily average is lower.", "names a day"), ("In the past 24 hours nothing happened.", "names a day"),
    ("The composite is calm.", "internal wording"), ("t2_ltas_signed stays on.", "internal wording"),
    ("The cell is R1 x C4.", "internal wording"), ("See https://example.org/x.", "contains a link"),
    ("As reported by example.com, prices fell.", "contains a link"),
    ("The cycle is in phase 4.", "wrong phase"), ("The tape alarm is at level 1.", "wrong tape alarm"),
    ("The alarm went to 2, de-risk.", "wrong tape alarm"),
    ("Spot fell by 23.7%.", "figure that was not in the material: 23.7"),
    ("Spending reaches $812 billion.", "figure that was not in the material: 812billion")])
def test_sentences_that_do_not_fit(december, text, what):
    assert any(what in w for w in one(december[0], text)), one(december[0], text)


@pytest.mark.parametrize("text", [
    "The cycle stays in phase 5.", "The tape alarm stays at 3, SELL.", "The tape alarm stays at 3.",
    "The alarm steps down on 2 January at the earliest.", "The alarm needs 2 sessions more.", "Three of the four hold their plans.",
    "SK Hynix shows its results on 28 January 2027.", "Samsung expects a shortage until 2028.",
    "Data centres need more memory.", "The holiday kept trading thin.", "A week without news on prices."])
def test_ordinary_sentences_pass(december, text):
    assert one(december[0], text) == []


def test_news_numbers_must_exist(december):
    assert one(december[0], "Buyers wait.", news=[1]) == []
    assert one(december[0], "Buyers wait.", news=[99]) == ["news number 99 does not exist"]


def test_figures_may_be_rounded_but_not_invented(december):
    given = "Spot at $49.17, −17.68% from its high. Capex of $145B, target ₩4,200,000."
    for text in ("Spot is almost 18% lower.", "Spot costs $49.2.", "The plan is 145 billion dollars.", "The target is ₩4.2 million."):
        assert one(december[0], text, given=given) == [], text
    for text in ("Spot is 19% lower.", "The plan is 154 billion dollars.", "The target is ₩4.4 million."):
        assert one(december[0], text, given=given), text


def test_a_line_that_only_repeats_where_the_signal_stands_is_a_fault(december):
    stand = Said("Samsung and SK Hynix extended contracts to 7 years, locking volume through 2033.")

    def faults(line):
        words = Words("", [], stands={"t2_ltas_signed": stand}, lines={"t2_ltas_signed": Said(line, [1])})
        return [(p.what, p.drop) for p in problems(december[0], words, line + stand.text) if p.place == "lines/t2_ltas_signed"]
    assert faults("SK Hynix extended its contracts to 7 years.") == [("tells the same as the text under “stands”", False)]
    assert faults("Three large cloud companies ask SK Hynix for lower prices.") == faults("") == []
    # The page leaves the sentence out of the other column, so nothing has to go.
    assert faults("Samsung and SK Hynix extended contracts to 7 years, locking volume through 2033.") != []
    stand.text += " HBM is sold out."
    assert faults("Samsung and SK Hynix extended contracts to 7 years, locking volume through 2033.") == []


def test_new_this_week_needs_a_news_item(december):
    """Sixth preview: “Micron maintained its outlook” stood there as news, although it named no source."""
    said = lambda signal_id, *news: found(december[0], lines={signal_id: Said("Buyers wait.", list(news))})
    assert said("t4_guidance_cuts") == ["rests on no news item"] and said("t4_guidance_cuts", 1) == []
    assert said(DRAM) == []             # may rest on the figure the program prints
    lines = {"t4_guidance_cuts": Said("Micron keeps its outlook."), "t4_layoffs": Said("Jobs go.", [1])}
    words = Words("", [], lines=lines)
    assert without(words, problems(december[0], words, "")).lines == {**lines, "t4_guidance_cuts": Said("")}


def test_a_story_is_told_under_one_signal(december):
    """Sixth preview: the $1.7 trillion of Morgan Stanley stood under “CapEx parabolic” and again under “CapEx/OCF strain”."""
    first = "Morgan Stanley put 2027 hyperscaler spend at ~$1.7T. SK Hynix approved a $10B fund."
    def faults(text, news=(1,)):
        lines = {"t2_hyperscaler_capex_revenue": Said(text, list(news)), "t2_capex_parabolic": Said(first, [1])}
        words = Words("", [], lines=lines)
        wrong = [p for p in problems(december[0], words, first + text) if "again" in p.what]
        return [(p.place, p.what) for p in wrong], without(words, wrong).lines["t2_hyperscaler_capex_revenue"]
    again = [("lines/t2_hyperscaler_capex_revenue", "tells again what stands under “CapEx parabolic”")]
    assert faults("Morgan Stanley put 2027 hyperscaler spend at ~$1.7T; TIKR expects $1.3T.") == (again, Said(""))
    assert faults("Morgan Stanley put 2027 hyperscaler spend at ~$1.7T.") == (again, Said(""))
    assert faults("Free cash flow of the four turned negative.")[0] == []


def test_the_summary_does_not_repeat_the_change_above_it(december):
    moves = {"t2_spot_contract_spread": Said("DDR5 spot fell to $50.83 on Mon 21 Dec, below the November contract price of $51.00.")}
    given = "$50.83 $51.00 3.6% HBM4E"
    tell = lambda text: found(december[0], points=[Said(text)], moves=moves, given=given)
    assert tell("Spot/contract: DDR5 spot crossed below the November contract price on Mon 21 Dec. The gap is 3.6%.") == [
        "tells again what stands right above it, among the signals that changed"]
    assert tell("SK Hynix: starts to make HBM4E early.") == []


def test_the_summary_does_not_repeat_what_the_program_says_about_a_change(december):
    """Second trial: three of the four points told the three changes again and were cut, so one was left."""
    move = Move(FIRST_FALL, NOT_FIRED, FIRED, D("2026-12-24"),
                "DDR5 contract price of December: $46.00, −9.8% in a month, −4.2% in three")
    report = replace(december[0], moves=[move])
    again = "Contract price: DDR5 contract price of December $46, −9.8% in a month."
    assert one(report, again, given="$46 9.8%") == ["tells again what stands right above it, among the signals that changed"]
    assert "No point tells one of those stories again" in RULES and "the first four that hold" in RULES and POINTS == 4


def test_figures_are_read_with_their_unit():
    assert figures("$1.5bn, ₩4,200,000 and 3%") == [1.5, 1.5e9, 4_200_000, 3]
    assert unknown("On 2026-12-28, 28 Dec and Dec 27 it was 31.5%, in 2027 the 12 will see 77.", []) == ["31.5", "77"]
    assert figures("Up to 1,178,000 won, 28, 29 or 3,5") == [1_178_000, 28, 29, 3, 5]


@pytest.mark.parametrize("text, left", [
    ("TrendForce (Dec 18–28, 2026)", []), ("Dec 22, 26, 28", []), ("22 and 26 Dec", []), ("18-28 December", []),
    ("On Dec 18, 28% more", ["28"]), ("On Dec 28, 70,000 units", ["70,000"]), ("Sep 30 million", ["30million"]),
    ("In May 45 plants", ["45"])])
def test_days_and_spans_of_days_are_no_figures(text, left):
    """Fifth preview: a reason fell out of an assessment, because “28,” in “Dec 18–28, 2026” stood in no source."""
    assert unknown(text, []) == left


def test_a_figure_of_this_week_comes_from_its_news_and_not_from_an_assessment(december):
    """Fourth preview: $1.7 trillion stood in an assessment and beside the numbers of three articles on something else."""
    report = replace(december[0], news=[replace(n, title="Plans rise to $1.7 trillion" if n.number == 2 else "A fund of $10B",
                                                why="") for n in december[0].news])
    given, proven = "Assessment: plans rise to $1.7 trillion. Spot −4.2%.", "Spot −4.2%."
    wrong = lambda **parts: [(p.place, p.what) for p in problems(report, Words(**{"headline": "", "points": [], **parts}), given, proven)
                             if p.drop]
    text = lambda *news: Said("Plans rise to $1.7 trillion, spot fell 4.2%.", list(news))
    what = "figure that none of its news gives: 1.7trillion"
    assert wrong(lines={"t4_layoffs": text(2)}) == wrong(stands={"t4_layoffs": text()}) == wrong(headline=text().text) == []
    for news in ((1,), (1, 3), ()):
        assert ("lines/t4_layoffs", what) in wrong(lines={"t4_layoffs": text(*news)})
        assert wrong(points=[text(*news)]) == [("points", what)]


@pytest.mark.parametrize("text, call", [
    ("Two sell-side downgrades on 28 Dec cited the narrow beat.", "sell-side"),
    ("Two analysts downgraded Micron to Sell; Bank of America raised its target.", "Two analysts"),
    ("Several brokers cut their targets.", "Several brokers"), ("Micron: analysts warn of a peak.", "analysts warn"),
    ("Two analysts downgraded Samsung.", "Two analysts"),
    ("Bernstein downgraded Micron on 7 Dec.", ""), ("Samsung Securities: its analysts cut the target.", ""),
    ("Micron earned 1.1% more than analysts expected.", ""), ("Analyst comments are no guidance.", ""),
    ("Counterpoint analysts say Samsung will lead.", "")])
def test_a_call_of_an_analyst_names_the_firm(december, text, call):
    """Fourth preview: the two sell-side analysts were one private author and an article about him."""
    given = f"{STOCKS} 1.1 7 28 Bernstein, Counterpoint, Samsung Securities, Bank of America"
    day = december[0].period.end
    report = replace(december[0], steps=[("Bernstein", day, "downgraded Micron"), ("Samsung Securities", day, "cut its Samsung target by 9%"),
                                         ("Bank of America", day, "raised its Micron target by 5%")])
    faults = [w for w in one(report, text, given=given) if "on file" not in w]
    assert faults == ([f"does not name the firm: “{call}”"] if call else [])
    words = Words("", [], lines={"t2_eps_revisions": Said(text, [2])})
    left = without(words, problems(report, words, given)).lines["t2_eps_revisions"]
    assert left == (Said("") if call else Said(text, [2]))              # nor does the title of the story stand in


def test_a_name_comes_from_the_news_the_sentence_rests_on(december):
    """Seventh preview: orders “shifted to CXMT” in the news of the week. That stood in a note of the daily report, and the
    program names CXMT in the row of the rivals. A director of Micron had become an “officer”."""
    news = [replace(n, title={1: "Alibaba and Tencent Reportedly Seek Cuts", 2: "M. Wright sold Micron shares"}.get(n.number, ""),
                    why="", source="Digitimes") for n in december[0].news]
    report = replace(december[0], news=news)
    proven = f"{STOCKS}\nALL SIGNALS (id)\n- t4_layoffs | Row of its own: Oracle\n- {RIVALS} | CXMT 22.0, Samsung 10.0\n\nCOMING EVENTS"
    given = f"{proven}\nAssessment: orders go to CXMT, an officer sells."
    def lost(text, *numbers, place="t4_layoffs", **parts):
        words = Words(**{"headline": "", "points": [], **(parts or {"lines": {place: Said(text, list(numbers))}})})
        return [p.what for p in problems(report, words, given, proven) if "name" in p.what]
    what = "name that none of its news gives: "
    assert lost("Alibaba moves orders to CXMT.", 1) == [what + "CXMT"] and lost("Alibaba moves orders.", 1) == []
    assert lost("Wright (Micron officer) sold shares.", 2) == [what + "officer"]
    assert lost("Orders go to CXMT.", 1, place=RIVALS) == []                    # its own row says it
    assert lost("Rents fall at Oracle, says Digitimes, as “Layoffs / fab idling” shows.", 1) == []
    assert lost("", points=[Said("Orders go to CXMT.", [1])]) == [what + "CXMT"]
    assert lost("", headline="Orders go to CXMT") == [] and lost("", headline="Orders go to YMTC") == [
        "name that was not in the material: YMTC"]


def cut(report, **parts):
    words = Words(**{"headline": "", "points": [], **parts})
    return pared(report, words, STOCKS + " ".join(n.title for n in report.news))


def test_a_fault_takes_only_its_part_of_a_text(december):
    news = [replace(n, title={1: "TrendForce cuts 2027 AI server growth to 28-29%", 2: "Tencent seeks contract cuts",
                              3: "Bank of America raises Micron target to $1,100", 4: "Micron downgraded to Sell"}.get(n.number, ""),
                    why="") for n in december[0].news]
    report = replace(december[0], news=news)
    say = lambda text, *numbers: cut(report, points=[Said(text, list(numbers))]).points[0]
    assert say("Demand split: TrendForce cut 2027 AI server growth to 28–29%, while Tencent moves orders to CXMT.", 1, 2) == Said(
        "TrendForce cut 2027 AI server growth to 28–29%.", [1])
    assert say("Analyst divide: Bank of America raised its Micron target to $1,100; one analyst downgraded Micron.", 3, 4) == Said(
        "Bank of America raised its Micron target to $1,100.", [3])
    assert say("One analyst downgraded Micron; Bank of America raised its Micron target to $1,100.", 4, 3) == Said(
        "Bank of America raised its Micron target to $1,100.", [3])
    line = lambda text, *numbers: cut(report, lines={INSIDERS: Said(text, list(numbers))}).lines[INSIDERS]
    assert line("Wright (Micron officer) sold her shares.", 4) == Said("Wright sold her shares.", [4])
    assert line("Tencent seeks lower contract prices. Orders go to CXMT now.", 2) == Said("Tencent seeks lower contract prices.", [2])


def test_the_subject_in_front_of_a_point_stays(december):
    news = [replace(n, title="SK Hynix starts HBM4E, stock falls", why="") for n in december[0].news]
    say = lambda text: cut(replace(december[0], news=news), points=[Said(text, [1])]).points[0].text
    assert say("SK Hynix: started HBM4E, while orders go to CXMT.") == "SK Hynix: started HBM4E."
    assert say("DRAM spot: The stock falls, while orders go to CXMT.") == "DRAM spot: The stock falls."


def test_what_is_wrong_as_a_whole_stays_for_the_next_step(december):
    for text in ("Orders go to CXMT.", "Orders go to CXMT and prices fall.", "Prices fall 23.7% at CXMT; rents rise 24.6% at YMTC."):
        said = Said(text, [1])
        words = cut(december[0], lines={"t4_layoffs": said})
        assert words.lines["t4_layoffs"] == said
        assert without(words, problems(december[0], words, STOCKS)).lines["t4_layoffs"].text == ""
    fine = dict(headline="Prices fall.", points=[Said("Spot: down.", [1])], next=Said("Results come."), news=[Said("Law: valid.", [2])],
                stands={"t4_layoffs": Said("No cuts.")}, moves={"t4_layoffs": Said("Jobs go, says Micron.", [2])})
    assert cut(december[0], **fine) == Words(**fine)


def test_a_share_falls_on_the_news_only_if_a_source_says_so(december):
    """Fifth and seventh preview: “fell on the news”, where the source had “despite” and “amid a slide”."""
    text = "The stock fell on the news amid a broad slide."
    for title, left in (("SK Hynix falls despite HBM4E", "The stock fell amid a broad slide."), ("Stock falls on the news", text)):
        report = replace(december[0], news=[replace(n, title=title if n.number == 1 else "", why="") for n in december[0].news])
        said = Said(text, [1])
        got = tidy(report, Words(text, [said], moves={DRAM: said}, lines={DRAM: said}, stands={DRAM: Said(text)}, news=[said]))
        assert {got.headline, *(s.text for _, s in got.sentences())} == {left}


def test_status_words_must_fit(december, july):
    report = december[0]
    assert found(report, lines={DRAM: Said("It stays fully fired.")}) == []
    assert found(report, lines={DRAM: Said("It is partially fired.")}) == ["status “partially fired” does not fit"]
    assert one(report, f"“{LABEL['t2_eps_revisions']}” is not fired.")          # named, and wrong
    assert one(report, "Contracts: this one is not fired.")                     # of whom? better left out
    move, = [m for m in july[0].last_moves if m.id == "t2_eps_revisions"]
    said = Said(f"It moved from {move.before.lower()} to {move.after.lower()}.")
    assert found(july[0], moves={move.id: said}) == []


def test_no_signal_changed_only_if_that_is_true(december, july):
    assert one(replace(december[0], moves=[]), "No signal changed.") == []
    for report in (december[0], july[0]):
        assert one(report, "No signal changed.") == ["says that no signal changed"]
    undone = replace(december[0], moves=[Move("t1_spot_decline", PARTIAL, FIRED, december[0].period.end, undone=True)])
    assert one(undone, "No signal changed for good.") == []
    watched = replace(december[0], moves=[Move(RIVALS, FIRED, PARTIAL, december[0].period.end)])
    assert one(watched, "No signal changed, but the rivals look weaker.") == []       # an indicator, not a signal


def test_a_status_word_fits_if_its_news_changed_that_signal(december):
    """The writer does not always repeat the name of the signal."""
    report = december[0]
    moved = replace(report, moves=[Move("t2_ltas_signed", PARTIAL, FIRED, report.period.end, news=[2])])
    text = "Contracts: the signal went from partially fired to fired."
    assert one(moved, text, news=[2]) == [] and len(one(moved, text, news=[1])) == 2


def test_the_first_time_is_claimed_only_if_a_source_says_so(december):
    report = december[0]
    told = replace(report, news=[replace(n, title="Spot under contract, a first since 2023" if n.number == 2 else "Spot falls",
                                         why="") for n in report.news])
    text = "Spot: it fell below contracts for the first time."
    assert one(told, text, news=[2]) == []
    assert one(told, text, news=[1]) == one(told, text) == ["says “for the first time”, but none of its news does"]


def test_other_news_rest_on_a_story(december):
    assert one(december[0], "Law: it becomes valid.", "news", [1]) == []
    assert one(december[0], "Law: it becomes valid.", "news") == ["rests on no news item"]


def test_words_of_the_signal_step_are_pointed_out_but_stay(december):
    report, words = december
    wrong, = [p for p in problems(report, replace(words, points=[Said("Micron: this met the reversal condition.")]), "")
              if p.place == "points"]
    assert "reversal condition" in wrong.what and not wrong.drop


def test_a_change_and_the_state_of_a_signal_must_have_a_text(december):
    """A change that follows from figures is told by the program."""
    report, words = december
    read, counted = (Move(i, NOT_FIRED, FIRED, D("2026-12-23"), "Jobs go.") for i in ("t4_layoffs", SPREAD))
    changed = replace(report, moves=[read, counted]), replace(words, moves={read.id: Said("Jobs go.")})
    for part, (report, words) in (("stands", december), ("moves", changed)):
        texts = getattr(words, part)
        missing = lambda left: [(p.place, p.what, p.drop) for p in problems(report, replace(words, **{part: left}), "")
                                if not p.text]
        first = next(iter(texts))
        assert missing(texts) == []
        for left in ({i: s for i, s in texts.items() if i != first}, {**texts, first: Said("")}):
            assert missing(left) == [(f"{part}/{first}", "has no text", False)]


def test_sentences_are_told_apart():
    text = "Spot fell 4.2% on Dec. 24. “Prices turn.” ₩3M is the target of J. Kim, vs. 4. No. 2 follows."
    assert sentences(text) == ["Spot fell 4.2% on Dec. 24.", "“Prices turn.”", "₩3M is the target of J. Kim, vs. 4.", "No. 2 follows."]
    assert sentences("") == []


def new_this_week(report, signal_id, text, *news):
    said = tidy(report, Words("", [], lines={signal_id: Said(text, list(news))})).lines[signal_id]
    return said.text, said.news


def test_new_this_week_does_not_say_that_nothing_happened(december):
    report = december[0]
    assert new_this_week(report, "t4_layoffs", "No new reports of job cuts.", 1) == ("", [])
    assert new_this_week(report, "t4_layoffs", "There were no job cuts. Samsung hires in Texas.", 1, 2) == ("Samsung hires in Texas.", [2])
    assert new_this_week(report, "t4_layoffs", "Nothing moved.", 1)[0] == ""
    assert new_this_week(report, "t4_layoffs", "Notable: Samsung hires.", 1) == ("Notable: Samsung hires.", [1])


def test_new_this_week_repeats_no_figure_that_stands_beside_it(december):
    report = replace(december[0], signals=[
        replace(s, reading="Spot is 3.6% lower, 124 days in a row", fresh="") if s.id in (SPREAD, INSIDERS) else s
        for s in december[0].signals])
    text = "Spot is 3.6% below contracts. Buyers in China wait for 2027."
    assert new_this_week(report, SPREAD, text, 1) == ("Buyers in China wait for 2027.", [1])
    assert new_this_week(report, SPREAD, "It has lasted 124 days.")[0] == ""
    assert new_this_week(report, SPREAD, "Two of 3 makers sell 6% less.")[0] == "Two of 3 makers sell 6% less."
    assert new_this_week(report, INSIDERS, text, 1) == (text, [1])          # there the sale itself is the news


def test_texts_are_cut_to_their_length_from_the_end(december):
    report, long = december[0], "One maker after the other now signs contracts over seven years with its largest buyers."
    text, news = new_this_week(report, "t2_ltas_signed", f"{long} Samsung goes first. SK Hynix follows a week later.", 5, 6, 7)
    assert text == f"{long} Samsung goes first." and news == [5, 6]
    assert new_this_week(report, "t2_ltas_signed", f"{long[:-1]} and with many of the smaller ones as well, it says.")[0]
    stand = tidy(report, Words("", [], stands={"t2_ltas_signed": Said(f"{long} {long}")})).stands["t2_ltas_signed"]
    assert stand.text == long


@pytest.mark.parametrize("text, left", [
    ("Four makers confirmed their plans this week.", "Four makers confirmed their plans."),
    ("This week, Samsung hired.", "Samsung hired."), ("Prices fell last week, and orders too.", "Prices fell and orders too."),
    ("This week's fall was small.", "This week's fall was small.")])
def test_where_we_stand_names_no_week(december, text, left):
    assert tidy(december[0], Words("", [], stands={"t4_layoffs": Said(text)})).stands["t4_layoffs"].text == left


def test_length_is_no_reason_to_drop(december):
    report, _ = december
    text = lambda place, more=0: Said("word " * (LIMITS[place] + more))
    of = lambda more: Words(
        headline=text("headline", more).text, points=[text("points", more)], next=text("next", more), news=[text("news", more)],
        moves={"t4_layoffs": text("moves", more)}, stands={"t4_layoffs": text("stands", more)},
        lines={"t4_layoffs": text("lines", more), DRAM: text("cards", more)})
    long = lambda more: [(p.place, p.what, p.drop) for p in problems(report, of(more), "") if "longer" in p.what]
    assert long(0) == [] and long(1) == [
        ("headline", "longer than 25 words", False), ("next", "longer than 38 words", False),
        ("points", "longer than 35 words", False), ("news", "longer than 26 words", False),
        ("moves/t4_layoffs", "longer than 44 words", False), ("stands/t4_layoffs", "longer than 26 words", False),
        ("lines/t4_layoffs", "longer than 21 words", False),
        (f"lines/{DRAM}", "longer than 38 words", False)]


@pytest.mark.parametrize("text, fits", [
    ("Buyers still wait.", True), ("Buyers came back this week.", False), ("Nothing moved in the past week.", False),
    ("Stock covers 2 to 3 weeks.", True), ("The last weekly count was low.", True)])
def test_a_sentence_that_later_reports_repeat_names_no_week(december, text, fits):
    wrong = found(december[0], stands={"t4_layoffs": Said(text)}, given="2 3")
    assert wrong == ([] if fits else ["later reports print this sentence again, so it cannot say “this week”"])
    assert found(december[0], lines={"t4_layoffs": Said(text, [1])}, given="2 3") == []


def test_only_the_bad_sentences_are_removed(december):
    report, words = december
    bad = replace(words, points=[*words.points, Said("Prices fell 77% today.")], headline="Nothing new overnight.",
                  news=[*words.news, Said("Spot fell overnight.")], next=Said("Results come today."),
                  lines={**words.lines, "t9_unknown": Said("x"), "t4_layoffs": Said("Nothing overnight.", [1])})
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    kept = without(bad, problems(report, bad, given))
    assert kept.points == words.points and kept.headline == "" == kept.next.text and kept.news == words.news
    assert kept.lines == {**words.lines, "t4_layoffs": Said("", [1])}       # the page then shows the title of the story


@pytest.mark.parametrize("name", ["2026-12-25", "2026-07-31"])
def test_both_samples_pass(name):
    report, words, _ = store.load(SAMPLES / f"{name}.json")
    given = material(report, {}) + " ".join(s.text for _, s in words.sentences())
    assert problems(report, words, given) == []


# ------------------------------------------------- what the second trial showed

NEW_YEAR = Contract(46.0, D("2026-12-31"), D("2027-01-01"), growth=-4.2, in_a_month=-9.8, before_fall=51.0)


@pytest.fixture
def fell(december):
    """1 January 2027: the spot price fell from $49.17 to $47.73, the contract price from $51 to $46."""
    report, _ = december
    return replace(report, dram=replace(report.dram, spot_before=49.17, spot=47.73, contract=NEW_YEAR))


@pytest.mark.parametrize("text, kind", [
    ("Spot recovered above contract on Thursday, ending the inversion.", "spot"),
    ("Spot price: DDR5 spot recovered above the December contract price, ending the inversion that had held since 21 Dec.", "spot"),
    ("The spot price climbed, and contracts fell 9.8%.", "spot"), ("DRAM contract prices rose in December.", "contract")])
def test_a_price_that_fell_did_not_recover(fell, text, kind):
    assert [w for w in one(fell, text, given="9.8%") if w.startswith(f"the {kind} price of DDR5 went from $")]


@pytest.mark.parametrize("text", [
    "DDR5 spot is down 2.9%.", "DDR5 spot fell below the contract price.", "Contract prices fell below spot.",
    "TrendForce expects contract prices to rise.", "DDR4 spot prices rose.", "NAND spot prices recovered.",
    "Spot prices rose in the first quarter.", "Memory stocks rose as spot prices fell.", "Makers climb over each other for orders."])
def test_what_is_right_or_about_something_else_stays(fell, text):
    assert not [w for w in one(fell, text, given="2.9%") if "price of DDR5 went" in w]


def test_without_a_new_contract_price_only_the_spot_price_is_known(december):
    report, _ = december
    assert report.dram.contract.month == report.dram.contract_before.month
    assert not [w for w in one(report, "Contract prices rose.") if "went from" in w]


def test_the_headline_may_say_for_the_first_time_if_one_of_the_news_does(december):
    """A headline names no news, so this check could never pass, and the biggest news of the cycle had no headline."""
    report, _ = december
    told = lambda title: replace(report, news=[replace(report.news[0], title=title, own="", why="first")])
    text = "DDR5 contract price falls for the first time in 21 months"
    assert found(told("DDR5 Contract Price Drops, The First Drop In Months"), headline=text, given="21 months DDR5") == []
    assert found(told("DDR5 contract price drops"), headline=text, given="21 months DDR5") == [
        "says “for the first time”, but none of its news does"]


def test_for_the_first_time_without_since_when_is_taken_out(december):
    report, _ = december
    said = lambda text: tidy(report, Words(text, [])).headline
    assert said("DDR5 contract price falls for the first time ever as memory stocks end a rough year") == (
        "DDR5 contract price falls as memory stocks end a rough year")
    assert said("The first-ever decline of contracts") == "The first decline of contracts"
    for text in ("Prices fall for the first time in 21 months", "Prices fall for the first time since 2025"):
        assert said(text) == text


def test_a_note_of_the_first_steps_is_no_source(december):
    """“Samsung, SK Hynix lose government grants” stood only in the note. The title speaks of a town."""
    report, _ = december
    town = News(1, "Samsung and SK hynix Filled the Coffers; Now This Place Will Lose Government Grants", "Maeil Business",
                "https://a.example/1", D("2026-12-23"), why="Icheon loses ₩410 billion of grants.")
    def wrong(text, item):
        words = Words("", [], news=[Said(text, [1])])
        return [p.what for p in problems(replace(report, news=[item]), words, f"{item.title} {item.why}", proven="") if p.text]
    assert town.says == town.title and replace(town, own="A town in Gyeonggi.").says.endswith(" A town in Gyeonggi.")
    assert wrong("A town loses ₩410 billion.", town) == ["figure that none of its news gives: 410billion"]
    assert wrong("Grants for Icheon end.", town) == ["name that none of its news gives: Icheon"]
    assert wrong("Grants for Icheon end.", replace(town, own="Icheon takes in more taxes.")) == []
    korean = replace(town, title="마이크론, 히로시마 공장 가동 중단", why="Micron halts a plant in Hiroshima.")
    assert wrong("A plant in Hiroshima stands still.", korean) == []


def test_percentages_and_amounts_count_however_small():
    assert measured("IDC cuts its forecast to −8%, after 3–5 percent") == {8, 3, 5}
    assert measured("$6.9 billion, 2 to 3 weeks and ₩1,124,000") == {6.9, 2, 3, 1124000}
    assert measured("Worst quarter since 2000; 1Q27; 41 of 64 houses") == set()


# ------------------------------------------------ what the eleventh preview showed

@pytest.mark.parametrize("text, found", [
    ("the first monthly drop after nine consecutive rises", {9}), ("over 5 and 20 days", {5, 20}), ("in two months", {2}),
    ("Falls for Eighth Straight Session", {8}), ("PC DRAM Ends 8-Month Rally", {8}), ("PC용 D램값 9개월 만에", {9}),
    ("three of the four companies hold", set()), ("the fourth quarter of 2026", set()), ("sold out through 2027 and 2028", set())])
def test_months_and_rises_in_a_row_are_counted(text, found):
    assert set(counts(text)) == found


def test_a_count_that_nobody_gives_goes(december):
    """“The first monthly drop after nine consecutive rises”: no source had counted them."""
    report = replace(december[0], news=[replace(december[0].news[0], number=1, own="",
                                                title="DDR5 Contract Price Drops, The First-Ever Drop In Months; Micron Falls for Eighth Session in a Row")])
    left = lambda text: pared(report, Words("", [], news=[Said(text, [1])]), "DDR5 Micron", proven="").news[0].text
    assert left("The DDR5 contract price drops, the first drop after nine consecutive rises.") == "The DDR5 contract price drops."
    assert left("The DDR5 contract price drops, for the first time in nine months.") == "The DDR5 contract price drops."
    assert left("Stocks cover two to three weeks, and orders nine months.") == "Stocks cover two to three weeks, and orders nine months."
    told = replace(report, news=[replace(report.news[0], title="Micron Falls for Eighth Straight Session")])
    assert [p for p in problems(told, Words("", [], news=[Said("Micron fell for eight straight sessions.", [1])]), "", proven="") if p.text] == []


def test_a_point_about_a_change_is_recognised_in_other_words(december):
    fall = Move(FIRST_FALL, NOT_FIRED, FIRED, D("2026-12-24"), "DDR5 contract price of December: $46.00, −9.8% in a month, −4.2% in three, "
                "the first fall after at least 13 monthly rises")
    lag = Move("t3_relative_strength", NOT_FIRED, PARTIAL, D("2026-12-24"),
               "Against the S&P 500 over 5 and 20 days: SK Hynix −7.8 and −7.1, Micron −11.5 and +2.5 points")
    report = replace(december[0], moves=[fall, lag])
    again = lambda text: any("right above it" in w for w in one(report, text, given="9.8% 21 0 5 3 8 6.9 15 months rises days"))
    for text in ("Contract price: TrendForce's December table shows the DDR5 contract price fell 9.8% in a month, firing a new signal.",
                 "Contract price: DDR5 fell 9.8% in December, the first monthly drop after 21 months of rises.",
                 "Relative strength: SK Hynix and Micron each lagged, partially firing the “Pure-plays vs S&P 500” signal."):
        assert again(text), text
    for text in ("CXMT delisted: The Pentagon removed CXMT from its military blacklist.", "ASML order: SK Hynix orders $6.9B of machines.",
                 "Forecasts: TrendForce expects DRAM contract prices to rise 0–5% in the first quarter and NAND to fall 3–8%."):
        assert not again(text), text


def test_no_status_word_hides_as_firing(december):
    left = lambda text: pared(december[0], Words("", [Said(text)]), "contract").points[0].text
    assert left("Contracts: prices fall at last, firing a new signal.") == "Contracts: prices fall at last."
    assert "a status word" in one(december[0], "This fires nothing.") and one(december[0], "Makers stop hiring.") == []


def test_one_paper_is_not_several(december):
    """Two articles of Maeil Business had become “multiple Korean outlets”."""
    news = [replace(december[0].news[0], number=n, source=s) for n, s in enumerate(("Maeil Business", "Maeil Business", "Yonhap", "Reuters"), 1)]
    report = replace(december[0], news=news)
    says = lambda *numbers: [p.what for p in problems(report, Words("", [Said("Multiple Korean outlets say that buyers wait.", list(numbers))]), "")
                             if "several report it" in p.what]
    assert says(1, 2) and says(1, 2, 3) and not says(1, 3, 4)


# ------------------------------------------------ what the twelfth preview showed

MICRON = "Wall Street Fears The Memory Cycle, But Micron Just Locked In $172 Billion"
BOOK = "micron s 172 billion order book cuts both ways as wall street splits on the memory cycle"


@pytest.mark.parametrize("text, found", [
    ("Micron locked in $172 billion", {"172 billion"}), ("an order of $6.9–7 billion", {"7 billion"}), ("another 6 9 billion of asml", {"6 9 billion", "9 billion"}),
    ("$1,250.5M", {"1 250 5 million"}), ("₩3M and 2.2T", {"3 million", "2 2 trillion"}), ("₩3,000 billion", {"3000 billion"}), ("21% of 64 houses in 2027", set())])
def test_amounts_are_the_same_with_and_without_signs(text, found):
    assert amounts(text) == found


def test_what_an_amount_is_for_needs_a_source(december):
    """Customers had ordered memory for $172 billion. In a note of the sorting step that had become Micron's own spending."""
    report = replace(december[0], news=[replace(december[0].news[0], number=1, title=MICRON, why="Micron locked in $172 billion capex commitment.", own="")])
    wrong = lambda text, *older: [p.what for p in problems(report, Words("", [], news=[Said(text, [1])]), "", proven="", headlines=older)
                                  if "no source says that the" in p.what]
    assert wrong("Micron locked in $172 billion in capex commitments.") == ["no source says that the 172 billion are “capex”"]
    assert BOOK in wrong("Micron locked in $172 billion in capex commitments.", BOOK)[0]
    for text in ("Micron locked in $172 billion.", "Micron has orders of $172 billion.", "Micron will sell memory for $172 billion."):
        assert wrong(text, BOOK) == [], text
    asml = "sk hynix orders another 7 billion of asml machines"
    assert wrong("SK Hynix invests another $7 billion in machines.", asml) == [] == wrong("SK Hynix spends $8 billion on machines.", asml)
    assert pared(report, Words("", [], news=[Said("Micron's shares fell again; it locked in $172 billion of capex.", [1])]), "", proven="",
                 headlines=[BOOK]).news[0].text == "Micron's shares fell again."


def test_the_price_of_a_module_is_not_that_of_a_chip(december):
    """“Citi expects DDR5 to fall to $1,700” stood beside a chip at $46."""
    wrong = lambda text: [p.what for p in problems(december[0], Words("", [Said(text)]), text) if "larger product" in p.what]
    assert "$1,700" in wrong("Citi expects DDR5 to fall to $1,700 early in 2027.")[0] and wrong("Citi sees DRAM prices at $1,700.")
    for text in ("Citi expects DDR5 modules to fall to $1,700.", "DDR5 spot fell to $47.73.", "Micron closed at $680.03.", "Memory prices lift Micron to sales of $64 billion.",
                 "Memory prices fell. Bank of America cut its target to $225."):
        assert wrong(text) == [], text


def test_a_year_has_its_number_in_the_first_report_of_a_year(december):
    january = replace(december[0], period=replace(december[0].period, end=date(2027, 1, 1)), news=[replace(december[0].news[0], number=1)])
    asks = lambda report: [(p.what, p.drop) for p in problems(report, Words("", [Said("Prices fall next year.", [1])]), "") if "which year" in p.what]
    assert asks(january) == [("say which year: “next year” comes from a headline of 2026", False)] and asks(december[0]) == []


def test_what_a_private_person_guesses_is_no_news_of_a_signal(december):
    news = [replace(december[0].news[0], number=1, title="Micron's Next Downturn Could Be Its Biggest Valuation Catalyst", source="Seeking Alpha")]
    report = replace(december[0], news=news)
    words = Words("", [], lines={"t4_guidance_cuts": Said("A Seeking Alpha author speculated on Micron's next downturn.", [1])})
    assert without(words, problems(report, words, "", proven="")).lines == {"t4_guidance_cuts": Said("", [])}


@pytest.mark.parametrize("text, hidden", [
    ("Bank of America calls this memory stock's earnings sustainable.", True), ("This AI (artificial intelligence) stock beats Micron.", True),
    ("Now this town loses its grants.", True), ("SK Hynix stays sold out this year.", False), ("This week stocks fell.", False),
    ("This could lift memory stocks.", False), ("This hits chipmakers.", False), ("This company earns less.", True), ("These stocks fell.", True)])
def test_the_reader_learns_who_it_is(december, text, hidden):
    assert any("who it is" in p.what for p in problems(december[0], Words("", [Said(text)]), text)) == hidden


def test_the_second_reader_hears_of_a_line_that_says_more_of_the_same(december):
    lines = {"t1_demand_destruction": Said("TrendForce flagged January 2027 demand risks; makers say prices are too high.", [1]),
             "t1_price_cuts_no_demand": Said("TrendForce reported soaring memory costs denting gadget sales and flagged January 2027 demand risks.", [1])}
    found = [(p.place, p.drop) for p in problems(december[0], Words("", [], lines=lines), "January 2027") if "tells more of" in p.what]
    assert found == [("lines/t1_price_cuts_no_demand", False)]
