"""The analyst houses: a memory that forgets nothing, and one signal from ratings, targets, profit estimates and advice."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from src.weekly import analysts
from src.weekly.analysts import AVERAGE, BUYS, DOWNGRADED, PROFIT, RATING, SELL, UPGRADED
from src.weekly.changes import moves
from src.weekly.collect import Log
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL
from weekly_world import D, act

REPO = Path(__file__).resolve().parent.parent
DAY = D("2027-01-08")
MORGAN, GOLDMAN = "Morgan Stanley", "Goldman Sachs"


def rating(day, house, after, before="", **more):
    return act(day, house, after, before, what=RATING, **more)


@pytest.fixture
def memory(tmp_path, monkeypatch):
    """An empty memory. `memory(*steps)` adds them one after the other, as weekly reports do, and returns what it wrote."""
    monkeypatch.setattr(analysts, "FILE", tmp_path / "analysts.tsv")
    return lambda *steps: [new for step in steps for new in analysts.add([step], Log())]


# --------------------------------------------------------------------- memory

def test_what_a_house_said_before_is_never_forgotten(memory):
    """Autumn 2026: eleven cuts came without the old target, because the daily list forgets it after two months."""
    new = memory(act("2026-07-02", "Korea Investment", "₩4,700,000"), act("2026-11-11", "Korea Investment", "₩3,200,000"))
    assert [(a.before, a.after) for a in new] == [("", "₩4,700,000"), ("₩4,700,000", "₩3,200,000")]
    assert round(new[-1].percent) == -32 and analysts.read() == new


def test_the_same_step_is_written_down_once(memory):
    table = act("2027-01-04", "Mirae Asset", "₩2,800,000", "₩4,200,000")
    note = act("2027-01-06", "Mirae Asset", "₩2,800,000", "₩4,200,000", said="Weaker prices", source="Mirae Asset note")
    assert len(memory(act("2026-12-01", "Mirae Asset", "₩4,200,000"), table, table, note)) == 2
    assert memory(act("2026-12-30", "Mirae Asset", "₩3,900,000")) == []            # older than what is known
    assert memory(act("2027-01-07", "Mirae Asset", "₩2,850,000")) == []            # 2% are no step
    assert len(memory(act("2027-01-07", "Mirae Asset", "$25", stock="SK Hynix"))) == 1      # the US share has its own


def test_a_view_that_stays_is_confirmed_after_half_a_year(memory):
    """Or a house that only repeats itself would count as silent after a year and drop out."""
    first = act("2026-02-02", "UBS", "₩2,000,000")
    assert len(memory(first, act("2026-07-30", "UBS", "₩2,000,000"))) == 1
    late, = memory(act("2026-09-01", "UBS", "₩2,000,000"))
    assert (late.before, late.after) == ("₩2,000,000", "₩2,000,000") and late.percent == 0
    assert analysts.changes(analysts.read(), D("2026-08-28"), D("2026-09-04")) == []


def test_a_cut_in_percent_becomes_an_amount(memory):
    cut = act("2026-11-23", GOLDMAN, "-43%", said="Goldman cuts SK Hynix target by 43%")
    new = memory(act("2026-10-01", GOLDMAN, "₩3,500,000"), cut, cut)
    assert (new[-1].before, new[-1].after) == ("₩3,500,000", "₩1,995,000") and len(new) == 2
    assert memory(act("2027-01-20", GOLDMAN, "-43%", said="After Goldman's cut of 43%")) == []        # told again
    first, = memory(act("2027-01-04", "HSBC", "-25%", said="HSBC cuts by 25%"))
    assert (first.before, first.after) == ("100%", "75%") and round(first.percent) == -25


def test_an_old_target_told_again_is_no_new_step(memory):
    steps = [act("2026-10-01", "Citi", "$1,500", stock="Micron"), act("2026-12-04", "Citi", "$1,250", stock="Micron")]
    assert len(memory(*steps)) == 2
    assert memory(act("2026-12-20", "Citi", "$1,500", stock="Micron", said="Citi, which sees $1,500, says …")) == []
    back, = memory(act("2026-12-20", "Citi", "$1,500", "$1,250", stock="Micron", said="Citi raises to $1,500 from $1,250"))
    assert back.better


def test_a_step_nobody_saw_leaves_a_gap(memory):
    """“Raises to $1,100”, but $1,550 is on file: it must not be written down as a cut."""
    new = memory(act("2026-10-01", "Bank of America", "$1,550", stock="Micron"),
                 act("2026-12-28", "Bank of America", "$1,100", analysts.UNSEEN, stock="Micron", said="BofA raises"))
    assert (new[-1].before, new[-1].after, new[-1].percent) == ("", "$1,100", None)
    why = analysts.turned(analysts.read(), "Micron", DAY)
    assert round(why["target"]) == -29                                             # below its best of the year all the same


def test_a_share_split_is_not_taken_for_a_cut(memory):
    log = Log()
    memory(act("2026-10-01", "UBS", "₩2,000,000"))
    assert analysts.add([act("2026-12-01", "UBS", "₩400,000")], log) == [] and len(analysts.read()) == 1
    assert "share split or a misprint: a price target of UBS, SK Hynix, from ₩2,000,000 to ₩400,000. Please check." in log.health[0]


def test_a_target_of_more_than_a_year_ago_is_no_measure(memory):
    """CLSA on Micron: $155 in August 2025, $1,700 in October 2026. That was no share split."""
    log = Log()
    analysts.add([act("2025-08-27", "CLSA", "$155", stock="Micron")], log)
    got, = analysts.add([act("2026-10-02", "CLSA", "$1,700", stock="Micron")], log)
    assert (got.before, got.after) == ("", "$1,700") and not log.health
    assert analysts.add([act("2026-10-28", "CLSA", "$155", stock="Micron")], log) == [] and "misprint" in log.health[0]


def test_ratings_and_warnings_are_kept_as_well(memory):
    new = memory(rating("2026-04-28", "BNK", "Buy"), rating("2026-09-14", "BNK", "Hold"), rating("2026-09-21", "BNK", "Hold"),
                 rating("2026-10-01", "BNK", "Strange word"))
    assert [(a.before, a.after) for a in new] == [("", "Buy"), ("Buy", "Hold")]
    word = lambda day, after=SELL: act(day, MORGAN, after, stock="Memory", what="advice")
    assert len(memory(word("2026-06-29"), word("2026-07-06"), word("2026-07-13"), word("2026-08-03"))) == 2     # each two weeks
    first, = memory(rating("2026-12-07", "Bernstein", DOWNGRADED, stock="Micron"))
    assert memory(rating("2026-12-08", "Bernstein", "Market Perform", stock="Micron")) == []        # the same, with its words
    assert first.after == DOWNGRADED


def test_a_downgrade_is_one_step_with_and_without_its_words(memory, tmp_path):
    """December 2026: four days after the cut to Market Perform a paper only wrote of “Bernstein's downgrade”."""
    memory(rating("2026-12-01", "Bernstein", "Outperform", stock="Micron"))
    step, = analysts.add([rating("2026-12-07", "Bernstein", DOWNGRADED, stock="Micron"),
                          rating("2026-12-07", "Bernstein", "Market Perform", stock="Micron"),
                          rating("2026-12-11", "Bernstein", DOWNGRADED, stock="Micron")], Log())
    assert (step.before, step.after) == ("Outperform", "Market Perform")
    later, = memory(rating("2027-04-11", "Bernstein", DOWNGRADED, stock="Micron"))
    assert (later.before, later.after) == ("Market Perform", DOWNGRADED)            # months later it is a second one


def test_the_file_on_record_is_whole():
    lines = (REPO / analysts.FILE).read_text(encoding="utf-8").splitlines()
    assert lines[0].split("\t") == analysts.HEAD and len(lines) > 500
    for line in lines[1:]:
        day, house, stock, what, before, after, *_ = row = line.split("\t")
        assert len(row) == len(analysts.HEAD) and date.fromisoformat(day) and house == house.strip(), line
        assert stock in (*analysts.STOCKS.values(), analysts.ALL) and what in (RATING, "target", PROFIT, "advice"), line
        for value in filter(None, (before, after)):
            assert analysts.grade(value) if what == RATING else what == "advice" or analysts.amount(value), line


# ----------------------------------------------------------------------- rule

def turned(*steps, stock="SK Hynix", day=DAY):
    return analysts.turned(sorted(steps, key=lambda a: a.day), stock, day)


def test_each_of_the_four_reasons_is_enough():
    assert turned(rating("2026-09-14", "BNK", "Hold", "Buy")) == {RATING: "Hold"}
    assert turned(act("2026-11-09", "UBS", "₩1,800,000", "₩2,000,000")) == {"target": -10}
    assert turned(act("2026-07-16", "Mirae Asset", "-12%", what=PROFIT)) == {PROFIT: -12}
    assert turned(act("2026-06-29", MORGAN, SELL, stock="Memory", what="advice")) == {"advice": D("2026-06-29")}
    assert turned(act("2026-11-09", "UBS", "₩1,820,000", "₩2,000,000")) == {}
    assert turned() is None and turned(act("2025-11-09", "UBS", "₩1", "₩2")) is None       # nobody knows its view


def test_small_steps_add_up_and_the_best_of_the_year_counts():
    steps = [act("2026-07-02", "UBS", "₩4,000,000"), act("2026-08-10", "UBS", "₩3,800,000", "₩4,000,000"),
             act("2026-10-10", "UBS", "₩3,500,000", "₩3,800,000")]
    assert turned(*steps[:2]) == {} and turned(*steps) == {"target": -12.5}
    assert turned(*steps, day=D("2027-08-15")) == {}                    # the high of July is more than a year old
    estimates = [act("2026-10-01", "UBS", "-6%", what=PROFIT), act("2026-12-01", "UBS", "-6%", what=PROFIT)]
    assert round(turned(*estimates)[PROFIT], 1) == -11.6


def test_a_raised_target_or_rating_takes_it_back_but_words_do_not():
    """July 2026: Morgan Stanley warned, saw an entry point two weeks later, and warned again after three more days."""
    word = lambda day, after: act(day, MORGAN, after, stock="Memory", what="advice")
    assert turned(word("2026-06-29", SELL), word("2026-07-20", "buy")) == {"advice": D("2026-06-29")}
    assert turned(word("2026-06-29", SELL), act("2026-08-20", MORGAN, "₩3,000,000", "₩2,600,000")) == {}
    assert turned(word("2026-06-29", SELL), act("2026-08-20", MORGAN, "₩2,500,000", "₩2,600,000")) != {}
    assert turned(rating("2026-05-01", "UBS", "Hold", "Buy"), rating("2026-11-01", "UBS", "Buy", "Hold")) == {}
    assert turned(rating("2026-05-01", "UBS", DOWNGRADED), rating("2026-11-01", "UBS", UPGRADED)) == {}
    assert turned(rating("2026-05-01", "UBS", DOWNGRADED)) == {RATING: DOWNGRADED}


def crowd(others, *known, day=DAY, stock=""):
    """The rule with 30 more houses, of which `others` have cut their target."""
    rest = [act("2026-12-01", f"House {n}", "₩1,000,000" if n < others else "₩2,000,000", "₩2,000,000") for n in range(30)]
    return analysts.judge(analysts.stand([*rest, *known], day), stock)


def test_who_leads_and_who_follows():
    morgan, goldman = act("2026-11-09", MORGAN, "₩1,600,000", "₩2,600,000"), act("2026-11-23", GOLDMAN, "₩2,000,000", "₩3,500,000")
    assert crowd(0).status == NOT_FIRED
    assert crowd(0, morgan).status == PARTIAL == crowd(2, morgan).status            # one leader alone is a warning
    assert crowd(3, morgan).status == FIRED == crowd(0, morgan, goldman).status     # and is confirmed by 10%, or by the other
    assert crowd(4).status == PARTIAL and crowd(10).status == FIRED                 # the crowd without them: 10%, a third
    got = crowd(3, morgan)
    assert got.turned[0] == MORGAN and (len(got.turned), got.known) == (4, 31)
    assert got.leaders == {MORGAN: "target −38%", GOLDMAN: ""}


def test_a_share_of_a_handful_says_nothing():
    """If the file is damaged and only three houses are left, one of them must not set off the signal."""
    few = [act("2026-12-01", f"House {n}", "₩1,000,000", "₩2,000,000") for n in range(analysts.FEWEST - 1)]
    assert analysts.judge(analysts.stand(few, DAY)).status == NOT_FIRED
    more = act("2026-12-01", "House 9", "₩1,000,000", "₩2,000,000")
    assert analysts.judge(analysts.stand([*few, more], DAY)).status == FIRED
    word = act("2026-06-29", MORGAN, SELL, stock="Memory", what="advice")
    assert analysts.judge(analysts.stand([word], DAY)).status == PARTIAL            # a leader counts by itself


def test_a_house_counts_once_for_all_stocks_and_for_each_alone():
    both = [act("2026-11-09", "UBS", "₩1,600,000", "₩2,600,000"), act("2026-11-09", "UBS", "$900", "$1,200", stock="Micron")]
    view = analysts.stand([*both, act("2026-11-09", "Citi", "$1,300", "$1,200", stock="Micron")], DAY)
    assert (analysts.judge(view).turned, analysts.judge(view).known) == (["UBS"], 2)
    assert (analysts.judge(view, "SK Hynix").known, analysts.judge(view, "Micron").known) == (1, 2)
    assert analysts.judge(view, "Samsung") == analysts.Crowd("Samsung", NOT_FIRED, [], 0, {MORGAN: "", GOLDMAN: ""})


def test_a_leader_who_warns_of_memory_warns_of_all_three():
    word = act("2026-06-29", MORGAN, SELL, stock="Memory", what="advice")
    assert all(crowd(0, word, stock=stock).leaders[MORGAN] == "warned investors" for stock in analysts.STOCKS.values())
    other = act("2026-06-29", "UBS", SELL, stock="Memory", what="advice")           # who follows no stock is no house on file
    assert crowd(0, other).known == 30


@pytest.mark.parametrize("what, words", [(PROFIT, "profit estimate −15%"), (BUYS, "share of Buy ratings −15 points")])
def test_the_averages_count_like_a_tenth_of_the_houses(what, words):
    """No source names every step of every house. So the averages of all of them are looked at as well."""
    fell, = analysts.from_averages({("SK Hynix", what): -15.0, ("Micron", what): 4.0}, D("2027-01-01"))
    morgan = act("2026-11-09", MORGAN, "₩1,600,000", "₩2,600,000")
    assert (fell.house, crowd(0, fell).status, crowd(0, fell, morgan).status) == (AVERAGE, PARTIAL, FIRED)
    assert crowd(0, fell).average == words and AVERAGE not in crowd(0, fell).turned and crowd(0, fell).known == 30
    assert analysts.reason(crowd(0, fell)) == f"None of 30 analyst houses have turned. The average of all analysts: {words}"


def test_an_average_is_measured_every_week_but_counts_once_in_three_months(memory):
    week = lambda n, move: analysts.from_averages({("Micron", PROFIT): move}, D("2027-01-01") + timedelta(days=7 * n))[0]
    assert len(memory(*(week(n, -11.0 - n) for n in range(12)))) == 1
    assert len(memory(week(13, -12.0))) == 1 and len(memory(week(14, 12.0))) == 1


def test_the_signal_steps_back_only_if_a_house_comes_back():
    """New houses on file make the others a smaller share. That is no reversal."""
    cuts = [act("2026-12-01", f"House {n}", "₩1,000,000" if n < 4 else "₩2,000,000", "₩2,000,000") for n in range(38)]
    had = {f"House {n}" for n in range(4)}
    more = [act("2027-01-05", f"New {n}", "₩2,000,000") for n in range(5)]
    assert analysts.judge(analysts.stand([*cuts, *more], DAY)).status == NOT_FIRED
    steps = analysts.steps([*cuts, *more], PARTIAL, had, D("2027-01-01"), DAY)
    assert {s.status for s in steps} == {PARTIAL} and moves("x", PARTIAL, steps) == []
    raised = act("2027-01-06", "House 1", "₩2,000,000", "₩1,000,000")
    move, = moves("x", PARTIAL, analysts.steps([*cuts, *more, raised], PARTIAL, had, D("2027-01-01"), DAY))
    assert (move.day, move.after) == (D("2027-01-06"), NOT_FIRED)
    assert move.reversal == "House 1 raised its SK Hynix target from ₩1M to ₩2M (+100%)"


def test_a_turn_is_forgotten_after_a_year_and_the_report_says_so():
    old = act("2026-01-05", MORGAN, SELL, stock="Memory", what="advice")
    move, = moves("x", PARTIAL, analysts.steps([old], PARTIAL, {MORGAN}, D("2027-01-01"), DAY))
    assert (move.day, move.after) == (D("2027-01-06"), NOT_FIRED)
    assert move.reversal == "the last cut of Morgan Stanley is more than twelve months old"


# ----------------------------------------------------- the memory on record

@pytest.fixture(scope="module")
def record():
    whole = Path.cwd() / REPO / analysts.FILE
    rows = [line.split("\t") for line in whole.read_text(encoding="utf-8").splitlines()[1:]]
    return sorted((analysts.Act(D(row[0]), *row[1:]) for row in rows), key=lambda a: a.day)


def test_2026_played_back(record):
    """Warning a week after the record close of 22 June, fully fired on 30 July and on ever since."""
    begin, end = D("2026-05-17"), D("2026-12-28")
    steps = analysts.steps(record, NOT_FIRED, set(), begin, end)
    assert [(m.day.isoformat(), m.after) for m in moves("x", NOT_FIRED, [s for s in steps if s.day < D("2026-07-30")])] == [
        ("2026-06-29", PARTIAL)]
    assert {s.status for s in steps if s.day >= D("2026-07-30")} == {FIRED}
    now = analysts.judge(analysts.stand(record, end))
    assert now.leaders == {MORGAN: "warned investors, target −38%", GOLDMAN: "target −43%"}
    assert len(now.turned) >= 38 and now.known >= 61          # the memory may still learn of a step of 2026
    rows, since = analysts.history(record, end)
    assert since == {MORGAN: D("2026-06-29"), GOLDMAN: D("2026-11-23")}
    assert rows[0][0] == end - analysts.YEAR and rows[-1] == (end, len(now.turned), now.known)
    for day, count, known in rows[1:-1:7]:
        there = analysts.judge(analysts.stand(record, day))
        assert (len(there.turned), there.known) == (count, known)


# ---------------------------------------------------------------------- words

def test_steps_in_words():
    said = lambda *args, **more: analysts.told(act("2027-01-05", "UBS", *args, **more))
    assert said("₩1,600,000", "₩2,600,000") == "cut its SK Hynix target from ₩2.6M to ₩1.6M (−38%)"
    assert said("$1,100", "$1,000", stock="Micron") == "raised its Micron target from $1,000 to $1,100 (+10%)"
    assert said("₩1,600,000") == "set its SK Hynix target at ₩1.6M" and said("75%", "100%") == "cut its SK Hynix target by 25%"
    assert said("Hold", "Buy", what=RATING) == "downgraded SK Hynix from Buy to Hold"
    assert said(DOWNGRADED, "Buy", what=RATING) == "downgraded SK Hynix" and said(UPGRADED, what=RATING) == "upgraded SK Hynix"
    assert said("-12%", what=PROFIT) == "cut its SK Hynix profit estimate by 12%"
    assert said(SELL, what="advice", stock="Memory") == "warned investors against memory stocks"


def test_the_steps_of_a_week_begin_with_the_leaders():
    week = [act("2027-01-04", "UBS", "₩1,000,000", "₩2,000,000"), act("2027-01-06", MORGAN, "₩1,900,000", "₩2,000,000"),
            act("2027-01-05", "Citi", "₩2,100,000", "₩2,000,000"), act("2027-01-05", "KB Securities", "₩2,020,000", "₩2,000,000"),
            act("2027-01-01", "Hana", "₩1,000,000", "₩2,000,000"), act("2026-12-30", "Nomura", "₩1,500,000", "₩2,000,000"),
            rating("2027-01-05", "BNK", "Hold", "Buy", stock="Samsung"), rating("2027-01-05", "Daol", "Buy", "Buy")]
    found = analysts.changes(week, D("2027-01-01"), DAY)
    assert [a.house for a in found] == [MORGAN, "BNK", "UBS", "Citi"]               # 1% is no step, nor is the same rating
    late = analysts.changes(week, D("2027-01-01"), DAY, late=[week[5]])             # it only came to light now
    assert [a.house for a in late] == [MORGAN, "BNK", "UBS", "Nomura", "Citi"]
    assert analysts.counted(late) == "SK Hynix: 3 targets cut, 1 raised; Samsung: 1 rating cut"
    assert analysts.counted([week[2]]) == "SK Hynix: 1 target raised" and analysts.counted([]) == ""


# -------------------------------------------------------------------- sources

@pytest.mark.parametrize("raw, name", [
    ("미래에셋", "Mirae Asset"), ("미래에셋증권", "Mirae Asset"), ("Mirae Asset Securities", "Mirae Asset"),
    ("한국투자", "Korea Investment"), ("NH투자증권", "NH Investment"), ("신한투자", "Shinhan"),
    ("삼성", "Samsung Securities"), ("KB증권", "KB Securities"), ("DB", "DB Securities"), ("UBS", "UBS")])
def test_every_broker_has_one_name(raw, name):
    assert analysts.short_name(raw) == name


def test_the_table_of_the_korean_brokers():
    row = dict(broker_korean="BNK투자증권", published_date_iso="2026-09-14", rating="보유", rating_english="Hold",
               prior_rating="Buy", target_price_krw=270_000, prior_target_krw=300_000)
    kept = {**row, "rating": "유지", "prior_target_krw": 270_000}
    found = analysts.from_table({"Samsung Electronics": {"actions": [row]}, "SK Hynix": {"actions": [kept]}, "SK Square": {}})
    assert [(a.stock, a.what, a.before, a.after) for a in found] == [
        ("SK Hynix", "target", "", "₩270,000"), ("Samsung", "target", "₩300,000", "₩270,000"),
        ("Samsung", RATING, "Buy", "Hold")]
    assert {a.house for a in found} == {"BNK"}


def test_a_note_of_a_broker():
    note = {"title": "SK Hynix: weaker prices", "published_date_iso": "2026-07-16", "source_id": "Mirae Asset Securities / 1",
            "target_price_action": {"broker": "Mirae Asset Securities", "ticker": "000660.KS", "new_pt": 4_200_000, "prior_pt": 4_200_000},
            "key_metrics": {"fy27_eps_revision_pct": -12.4}}
    assert [(a.house, a.stock, a.what, a.before, a.after) for a in analysts.from_note(note)] == [
        ("Mirae Asset", "SK Hynix", "target", "", "₩4,200,000"), ("Mirae Asset", "SK Hynix", PROFIT, "", "-12%")]
    assert analysts.from_note({**note, "title": "Steel", "target_price_action": None}) == []
