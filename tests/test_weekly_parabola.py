"""Weekly report: one circuit breaker, two modes (v3.51.0).

Normally the tape alarm decides. From the day SK Hynix is branded a parabola candidate until that run is over, the
Parabola Circuit Breaker decides instead. The prices here are the real closes of SK Hynix and the S&P 500 of 2023 to
2026 (tests/fixtures), and the same prices moved 52 weeks on, so that the run of 2026 happens in 2027: runs branded
before 1 January 2027 are history and stay with the tape alarm.
"""
import json
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

import weekly_world as world
from src.analysis import parabola_circuit_breaker as P
from src.analysis import tape_circuit_breaker as tape
from src.email_module import template
from src.weekly import collect, handover, layout, look, readings, replay, signals, store, writer
from src.weekly.model import Carry, Parabola
from test_weekly_page import IMAGES, load, section, text
from weekly_world import D, NOW

FIX = Path(__file__).parent / "fixtures"
YEAR = pd.Timedelta(weeks=52)           # the same weekdays one year on
START = {"level": 0, "level_since": "2027-01-04", "through": "2027-02-12"}
BRAND, SHAKE, DOUBLED, PEAK, EXIT, OVER = (D(d) for d in (
    "2027-02-25", "2027-03-30", "2027-05-26", "2027-06-21", "2027-06-30", "2027-07-28"))


def real(name, moved=YEAR):
    prices = pd.read_csv(FIX / f"pcb_{name}_close.csv", index_col=0, parse_dates=True)["close"].astype(float)
    return prices.set_axis(prices.index + moved)


@pytest.fixture(scope="module")
def closes():
    return real("hynix")


@pytest.fixture(scope="module")
def benchmark():
    return real("sp500")


@pytest.fixture(scope="module")
def candles(closes):
    return world.candles(closes)


@pytest.fixture(scope="module")
def played(candles, benchmark, closes):
    """The whole run of 2027 in one go: every session from mid-February to early August."""
    return replay.tape_alarm(candles, benchmark, START, D("2027-08-06"), closes=closes)


def of(days, day):
    return next(d for d in days if d["day"] == day)


# ------------------------------------------------------- who decides, day by day

def test_the_parabola_mode_begins_with_the_brand_and_ends_when_the_run_is_over(played):
    days, state = played
    mode = {d["day"]: d.get("governed_by") == "pcb" for d in days}
    assert [day for day, on in mode.items() if on] == [d["day"] for d in days if BRAND <= d["day"] < OVER]

    brand = of(days, BRAND)
    assert (brand["level"], brand["action"], brand["level_since"]) == (0, P.ACTION_LIVE, BRAND.isoformat())
    assert all(d["level"] == 0 for d in days if BRAND <= d["day"] < EXIT)           # no alarm while the stop holds
    out = of(days, EXIT)
    assert (out["level"], out["action"], out["level_since"]) == (3, P.ACTION_EXITED, EXIT.isoformat())
    assert out["pcb"]["episode"]["exit_price"] == 2_560_000
    assert all(d["level"] == 3 and d["level_since"] == EXIT.isoformat() for d in days if EXIT <= d["day"] < OVER)

    after = of(days, OVER)                  # the run is over: the tape alarm decides again, with its own level and date
    assert "pcb" not in after and after["action"] == tape.ACTION_LABELS[after["level"]]
    assert set(state) == {"level", "level_since", "through"}


def test_it_holds_through_the_shake_out_that_set_the_tape_alarm_off(played):
    """March: the tape alarm alone stood at DE-RISK or worse, and the share then more than tripled."""
    days, _ = played
    shaken = [d for d in days if BRAND <= d["day"] < EXIT and d["tcb_shadow"]["level"] >= 2]
    assert shaken and all(d["level"] == 0 for d in shaken)
    assert of(days, SHAKE)["pcb"]["episode"]["excused"] == [SHAKE.isoformat()]      # a close below the stop, not counted
    assert signals._levels(days, 0)(SHAKE) == 0 and signals._levels(days, 0)(EXIT) == 3     # what the phase rule sees


def test_the_state_keeps_the_tape_alarm_apart(candles, benchmark, closes):
    days, state = replay.tape_alarm(candles, benchmark, START, PEAK, closes=closes)
    last = days[-1]
    assert (state["level"], state["level_since"]) == (0, BRAND.isoformat())
    assert state["own"] == {"level": last["tcb_shadow"]["level"], "level_since": last["tcb_shadow"]["level_since"]}
    run = state["parabola"]
    assert (run["state"], run["brand"], run["entry"], run["doubled"]) == ("live", BRAND.isoformat(), 1_099_000, DOUBLED.isoformat())
    assert (run["high"], run["high_day"], run["close"]) == (2_919_000, PEAK.isoformat(), 2_919_000)
    assert run["stop"] == pytest.approx(2_318_423, abs=1) and run["excused"] == [SHAKE.isoformat()]
    json.dumps(state)                       # plain values: it goes into the file of the report
    _, state = replay.tape_alarm(candles, benchmark, state, EXIT, closes=closes)
    assert (state["level"], state["parabola"]["state"], state["parabola"]["exit_price"]) == (3, "exited", 2_560_000)
    assert state["parabola"]["stop"] == pytest.approx(2_599_829, abs=1)             # the stop the close fell below


def test_week_by_week_gives_the_same_as_one_go(played, candles, benchmark, closes):
    whole, end = played
    state, weekly = dict(START), []
    for friday in pd.date_range("2027-02-19", "2027-08-06", freq="W-FRI"):
        days, state = replay.tape_alarm(candles, benchmark, state, friday.date(), closes=closes)
        weekly += days
    same = lambda days: [(d["day"], d["level"], d["level_since"], d["action"], d.get("governed_by")) for d in days]     # noqa: E731
    assert same(weekly) == same(whole) and state == end


def test_a_week_without_a_session_changes_nothing(candles, benchmark, closes):
    _, state = replay.tape_alarm(candles, benchmark, START, PEAK, closes=closes)
    days, again = replay.tape_alarm(candles, benchmark, state, PEAK, closes=closes)
    assert days == [] and again == state and "own" in again and "parabola" in again


def test_both_reports_say_the_same_about_every_session(played, candles, benchmark, closes, tmp_path, monkeypatch):
    """The daily report works the parabola mode out anew on every run. Session by session it must say what the
    weekly replay says."""
    monkeypatch.setattr(tape, "TCB_STATE_FILE", tmp_path / "tcb.json")
    (tmp_path / "tcb.json").write_text(json.dumps(START))
    daily = []
    for d in played[0]:
        cut = pd.Timestamp(d["day"])
        alone = tape.run_tape_circuit_breaker(df=candles.loc[:cut], today_iso=d["day"].isoformat(),
                                              sp_close=benchmark.loc[:cut], phase_late=True)
        shown = P.arbitrate(alone, P.evaluate(closes.loc[:cut], benchmark.loc[:cut]))
        daily.append((d["day"], shown["level"], shown["level_since"], shown["action"]))
    assert daily == [(d["day"], d["level"], d["level_since"], d["action"]) for d in played[0]]
    assert {level for _, level, _, _ in daily} >= {0, 3}


# ------------------------------------------------------------ what stays as it was

def test_the_runs_of_2025_and_2026_are_history(monkeypatch):
    """The rule was chosen on 1 January 2027 with those runs in view. Played back, they show the tape alarm."""
    price, sp = real("hynix", pd.Timedelta(0)), real("sp500", pd.Timedelta(0))
    start = {"level": 0, "level_since": "2026-01-05", "through": "2026-02-13"}
    days, state = replay.tape_alarm(world.candles(price), sp, start, D("2026-08-06"), closes=price)
    assert not any("pcb" in d or "parabola_failed" in d for d in days) and set(state) == {"level", "level_since", "through"}
    assert P.evaluate(price.loc[:"2026-06-22"], sp)["regime"] == "live"             # the rule itself would have held it
    monkeypatch.setattr(replay, "parabola_possible", lambda *a: False)              # the report without the new mode
    assert replay.tape_alarm(world.candles(price), sp, start, D("2026-08-06"), closes=price) == (days, state)


def test_without_a_brand_nothing_of_it_is_computed(candles, benchmark, closes, monkeypatch):
    asked = []
    monkeypatch.setattr(replay.parabola, "evaluate", lambda *a, **k: asked.append(a) or {"regime": "none"})
    replay.tape_alarm(candles, benchmark, {**START, "through": "2027-01-04"}, D("2027-02-24"), closes=closes)
    assert asked == []                      # the day before the brand: no session was asked
    replay.tape_alarm(candles, benchmark, {**START, "through": "2027-02-19"}, BRAND, closes=closes)
    assert len(asked) == 4                  # with the brand in sight, every session is


def test_if_it_cannot_be_computed_the_tape_alarm_decides_and_the_report_says_so(candles, benchmark, closes, monkeypatch):
    def broken(*a, **k):
        raise ValueError("no prices")
    monkeypatch.setattr(replay.parabola, "evaluate", broken)
    days, state = replay.tape_alarm(candles, benchmark, START, D("2027-03-05"), closes=closes)
    assert days and all(d["parabola_failed"] == "ValueError" and "pcb" not in d for d in days if d["day"] >= D("2027-02-15"))
    assert set(state) == {"level", "level_since", "through"}
    monkeypatch.setattr(replay.parabola, "brand_days", broken)                      # not even the first look works
    assert replay.parabola_possible(closes, D("2027-03-05")) is True               # then every session is asked


def test_the_file_for_the_daily_report_gets_the_tape_alarm_itself(tmp_path, monkeypatch, played, candles, benchmark, closes):
    """state/tcb_state.json is the memory of the tape alarm alone. A level of the parabola mode in it would reset
    its count."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "state").mkdir()
    day = next(d["day"] for d in played[0] if BRAND <= d["day"] < EXIT and d["tcb_shadow"]["level"] >= 2)
    cut = pd.Timestamp(day)
    _, state = replay.tape_alarm(candles, benchmark, START, day, closes=closes)
    assert state["level"] == 0 and state["own"]["level"] >= 2           # the report shows no alarm, the tape alarm has one
    harvest = world.harvest(tape=candles.loc[:cut], benchmark=benchmark.loc[:cut])
    handover._alarm(Carry(NOW, state, {}), harvest)
    saved = json.loads(Path("state/tcb_state.json").read_text())
    assert (saved["level"], saved["level_since"]) == (state["own"]["level"], state["own"]["level_since"])
    assert saved["last_verdict"]["last_date"] == day.isoformat() and saved["last_verdict"]["level"] == state["own"]["level"]


def test_five_years_of_closes_are_asked_from_the_source_of_the_tape_alarm(monkeypatch, closes):
    asked = []
    frame = pd.DataFrame({"close": closes, "volume": 1.0})
    monkeypatch.setattr(collect.tape_circuit_breaker, "fetch_tcb_ohlcv", lambda period: asked.append(period) or frame)
    got = collect.long_closes(PEAK)
    assert asked == ["5y"] and got.index[-1].date() == PEAK and got.iloc[-1] == 2_919_000
    monkeypatch.setattr(collect.tape_circuit_breaker, "fetch_tcb_ohlcv", lambda period: None)
    assert collect.long_closes(PEAK) is None
    prices = world.closes()
    assert signals._long(world.harvest(closes=prices)).equals(prices.loc[:pd.Timestamp(world.WEEK.end), "SK Hynix"].dropna())
    assert signals._long(world.harvest(long=closes)) is closes


# --------------------------------------------------------------- what the page shows

def run_of(state, own=None):
    return readings.parabola_built(state["parabola"], own or state["own"])


@pytest.fixture(scope="module")
def live(candles, benchmark, closes):
    return run_of(replay.tape_alarm(candles, benchmark, START, PEAK, closes=closes)[1])


@pytest.fixture(scope="module")
def sold(candles, benchmark, closes):
    return run_of(replay.tape_alarm(candles, benchmark, START, D("2027-07-02"), closes=closes)[1])


def top(report, words, **new):
    return section(layout.page(replace(report, **new), words, IMAGES), "0")


def test_the_box_while_the_stop_holds(live):
    report, words = load("2026-12-25")
    page = top(report, words, parabola=live, alarm_level=0, alarm_before=0)
    assert page.count("urgent-banner'") == 1 and layout.PARABOLA_LIVE in page and "TAPE CIRCUIT BREAKER" not in page
    said = text(page)
    for part in ("Parabola mode since 25 Feb 2027, when SK Hynix closed at ₩1,099,000: at least 4 times its close of six "
                 "months before and within 5% of its 3-year high.", "Highest close since: ₩2,919,000 on 21 Jun.",
                 "Stop for the next session: ₩2,318,423 , 20.6% below the last close of ₩2,919,000.",
                 "The highest close had doubled the brand close by 26 May. Since then the stop closes 10% of its gap",
                 "Closes below the stop that did not count, on market-wide shock days: 30 Mar.",
                 "A close below the stop is the exit. The stop moves every session and this report comes once a week: the "
                 "daily report follows it day by day.", "The tape alarm itself reads"):
        assert part in said, part
    early = top(report, words, parabola=replace(live, doubled=None, excused=[]), alarm_level=0, alarm_before=0)
    assert "The first stop was ₩769,300, 30% below the brand close." in text(early) and "did not count" not in text(early)


def test_the_box_once_the_stop_is_hit(sold):
    report, words = load("2026-12-25")
    said = text(top(report, words, parabola=sold, alarm_level=3, alarm_before=0))
    assert layout.PARABOLA_SELL in said and "TAPE CIRCUIT BREAKER" not in said
    for part in ("SK Hynix closed at ₩2,560,000 on Wed 30 Jun, below the stop of ₩2,599,829.",
                 "That is 88% of the highest close of the run, ₩2,919,000 on 21 Jun, and 2.33 times the close of the brand "
                 "day, ₩1,099,000 on 25 Feb.",
                 "The SELL stands until the run is over: a close at or below ₩1,459,500, 50% below its highest close, or 126 "
                 "sessions (about 6 months) without a new high. Then the tape alarm decides again. By itself the tape alarm "
                 "reads 3 · SELL."):
        assert part in said, part
    again = text(top(report, words, parabola=replace(sold, new_high=True), alarm_level=3, alarm_before=3))
    assert "The price has made a new high since; the rule does not go back in." in again


def test_without_the_mode_the_page_is_the_one_of_before():
    report, words = load("2026-12-25")
    assert report.parabola is None and "PARABOLA" not in layout.page(report, words, IMAGES)
    assert "TAPE CIRCUIT BREAKER — LEVEL 3" in top(report, words)


def test_the_headings_and_colours_are_those_of_the_daily_email():
    daily = Path(template.__file__).read_text(encoding="utf-8")
    box = daily.split("def _build_pcb_banner")[1].split("\ndef ")[0]
    assert layout.PARABOLA_LIVE in box and layout.PARABOLA_SELL in box
    assert all(colour in box for colour in (*look.RUN, *look.SELL))


def test_the_subject_names_the_week_it_begins_and_the_week_it_is_stopped_out(live, sold):
    report = replace(load("2026-12-25")[0], signals=load("2026-12-25")[0].signals)
    week = lambda end: replace(report.period, after=end - timedelta(days=7), end=end)      # noqa: E731
    begins = replace(report, period=week(D("2027-02-26")), parabola=live, alarm_level=0, alarm_before=0)
    assert layout.title(begins).endswith(", parabola mode begins")
    later = replace(begins, period=week(D("2027-03-05")))
    assert "parabola" not in layout.title(later) and "alarm" not in layout.title(later)
    out = replace(report, period=week(D("2027-07-02")), parabola=sold, alarm_level=3, alarm_before=0)
    assert layout.title(out).endswith(", parabola stop hit: SELL") and "tape alarm" not in layout.title(out)
    assert layout.title(replace(report, alarm_level=2, alarm_before=3)).endswith(", tape alarm now 2 · De-risk")


def test_the_writer_is_told_who_decides(live, sold):
    report = load("2026-12-25")[0]
    usual = writer.material(report, {})
    assert "Tape alarm: 3 · SELL, last report 3 · SELL" in usual and "parabola" not in usual.lower()
    given = writer.material(replace(report, parabola=live, alarm_level=0, alarm_before=0, alarm_until=layout.parabola_until(live)), {})
    assert "Circuit breaker, in parabola mode: 0 · Clear, last report 0 · Clear" in given and "\nTape alarm:" not in given
    assert ("Parabola mode: SK Hynix was branded a parabola candidate on Thu 25 Feb 2027 at ₩1,099,000 and the run is live. "
            "Highest close ₩2,919,000 on Mon 21 Jun. A close below ₩2,318,423 on the next session is the exit.") in given
    stopped = replace(report, parabola=sold, alarm_level=3, alarm_before=0, alarm_reason=readings.parabola_reason(sold))
    given = writer.material(stopped, {})
    assert "Why the alarm changed: SK Hynix closed at ₩2,560,000 on 30 Jun, below the stop of ₩2,599,829." in given
    assert "Parabola mode: the run that began on Thu 25 Feb 2027 at ₩1,099,000 was stopped out." in given


def test_the_report_and_what_the_next_run_needs_go_through_the_file(tmp_path, live, candles, benchmark, closes):
    report, words = load("2026-12-25")
    _, state = replay.tape_alarm(candles, benchmark, START, PEAK, closes=closes)
    carry = Carry(NOW, state, {"current_phase": 4, "through": PEAK.isoformat()})
    path = store.save(replace(report, parabola=live, alarm_level=0), words, carry, tmp_path)
    back, _, kept = store.load(path)
    assert back.parabola == live and isinstance(back.parabola.brand, date) and back.parabola.excused == [SHAKE]
    assert kept.alarm == state
    assert replay.tape_alarm(candles, benchmark, kept.alarm, EXIT, closes=closes)[1]["level"] == 3     # and the next report goes on


# ------------------------------------------------------------ a whole report, made up

def rise(*then):
    """SK Hynix five times up in half a year, branded in the middle of December 2026."""
    return world.closes(**{"SK Hynix": world.path(("2024-06-03", 200e3), ("2026-07-01", 300e3), ("2027-01-05", 1420e3),
                                                 *then)})


@pytest.fixture
def from_summer(monkeypatch):
    monkeypatch.setattr(replay, "PARABOLA_FROM", date(2026, 6, 1))


def test_a_whole_report_in_parabola_mode(tmp_path, monkeypatch, from_summer):
    page, words = world.finished(tmp_path, monkeypatch, closes=rise(("2027-01-12", 1500e3)))
    run = page.parabola
    assert run and run.state == "live" and D("2026-12-01") < run.brand < world.WEEK.after and not run.doubled
    assert page.alarm_level == 0 and run.stop < run.close == pytest.approx(page.main_closes[-1][1])
    assert page.alarm_until.startswith(f"A close below {layout.money(run.stop)} on the next session is the exit.")
    shown = layout.page(page, words, IMAGES)
    assert layout.PARABOLA_LIVE in shown and "TAPE CIRCUIT BREAKER" not in shown
    assert not any("parabola" in line.lower() for line in page.health)


def test_a_whole_report_in_the_week_of_the_stop(tmp_path, monkeypatch, from_summer):
    calm = world.before(alarm=0, alarm_since=None)                      # the tape alarm was off before the run
    calm.carry.alarm.update(level=0, level_since="2026-10-01")
    page, words = world.finished(tmp_path, monkeypatch, last=calm, closes=rise(("2027-01-06", 850e3), ("2027-01-12", 860e3)))
    run = page.parabola
    assert run.state == "exited" and run.exit_day == D("2027-01-06") and run.exit_price == pytest.approx(850e3)
    assert page.alarm_level == 3 and page.alarm_since == D("2027-01-06")
    assert page.alarm_reason.startswith("SK Hynix closed at ₩850,000 on 6 Jan, below the stop of ")
    assert layout.title(page).endswith(", parabola stop hit: SELL")
    assert layout.PARABOLA_SELL in layout.page(page, words, IMAGES)


def test_a_failure_of_the_mode_stands_under_the_health_of_the_report(tmp_path, monkeypatch, from_summer):
    def broken(*a, **k):
        raise ValueError("no prices")
    monkeypatch.setattr(replay.parabola, "evaluate", broken)
    page, _ = world.finished(tmp_path, monkeypatch, closes=rise(("2027-01-12", 1500e3)))
    assert page.parabola is None
    assert ("The parabola mode of the circuit breaker could not be computed this week (ValueError). The tape alarm "
            "decided alone.") in page.health
