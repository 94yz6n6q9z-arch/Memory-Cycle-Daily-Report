"""v3.50.0 — Parabola Circuit Breaker (PCB). Executable spec.

The rule is pinned on real prices: SK Hynix unadjusted closes and the S&P 500
(tests/fixtures/pcb_*.csv). Every check value in the module docstring is a
test: the brand on 26 Feb 2026, the one excused close on 31 Mar (Iran), the
doubling on 27 May, the exit on 1 Jul at 2,560,000, the run over on 29 Jul.
Each date is evaluated on a frame cut at that date, so nothing can look ahead.
The arbitration is pinned too: the PCB decides while a brand is live or its
stop has been hit and the run is not over; otherwise the Tape Circuit Breaker
verdict passes through untouched.
"""
import sys
sys.path.insert(0, ".")

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.analysis import parabola_circuit_breaker as P
from src.analysis import tape_circuit_breaker as T

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def hynix():
    return pd.read_csv(FIX / "pcb_hynix_close.csv", index_col=0, parse_dates=True)["close"].astype(float)


@pytest.fixture(scope="module")
def sp500():
    return pd.read_csv(FIX / "pcb_sp500_close.csv", index_col=0, parse_dates=True)["close"].astype(float)


def at(hynix, sp500, day):
    """Evaluate on a frame that ends on `day`: what a run on that day saw."""
    return P.evaluate(hynix.loc[:day], sp500.loc[:day])


# ------------------------- the rule on real prices -------------------------

def test_hynix_episode_check_values(hynix, sp500):
    eps = [e for e in P.episodes(hynix, sp500) if e["brand_date"] >= "2025-01-01"]
    assert len(eps) == 1
    ep = eps[0]
    assert ep["brand_date"] == "2026-02-26" and ep["entry"] == 1_099_000
    assert ep["first_stop"] == pytest.approx(769_300)
    assert ep["excused"] == ["2026-03-31"]
    assert ep["doubled_date"] == "2026-05-27"
    assert (ep["high"], ep["high_date"]) == (2_919_000, "2026-06-22")
    assert (ep["status"], ep["exit_date"], ep["exit_price"]) == ("exited", "2026-07-01", 2_560_000)
    assert ep["stop"] == pytest.approx(2_599_829, abs=1)
    assert ep["exit_price"] / ep["high"] == pytest.approx(0.877, abs=0.001)
    assert ep["run_over"] and ep["run_end_date"] == "2026-07-29"
    assert ep["parabola_confirmed"] and not ep["new_high_since_exit"]


def test_regime_day_by_day_without_lookahead(hynix, sp500):
    assert at(hynix, sp500, "2026-02-25")["regime"] == "none"

    v = at(hynix, sp500, "2026-02-26")                      # brand day
    assert v["regime"] == "live" and v["episode"]["brand_date"] == "2026-02-26"
    assert v["episode"]["next_stop"] == pytest.approx(774_245.5)
    assert v["episode"]["speed"] == pytest.approx(0.015)

    v = at(hynix, sp500, "2026-03-04")                      # Iran, day two: not flagged, but above the stop
    assert v["regime"] == "live" and v["episode"]["excused"] == []
    assert v["last_close"] == 849_000 and v["episode"]["stop"] == pytest.approx(783_915, abs=1)

    v = at(hynix, sp500, "2026-03-31")                      # below the stop, excused as market-wide
    assert v["regime"] == "live" and v["episode"]["excused"] == ["2026-03-31"]
    assert v["last_close"] == 807_000 < v["episode"]["stop"] == pytest.approx(862_563, abs=1)

    v = at(hynix, sp500, "2026-05-27")                      # doubled: speed switches to 0.10
    assert v["episode"]["doubled_date"] == "2026-05-27" and v["episode"]["speed"] == pytest.approx(0.10)

    v = at(hynix, sp500, "2026-06-22")                      # the peak
    assert v["regime"] == "live" and v["episode"]["stop"] == pytest.approx(2_251_692, abs=1)
    assert v["stop_distance_pct"] < 0

    assert at(hynix, sp500, "2026-06-30")["regime"] == "live"

    v = at(hynix, sp500, "2026-07-01")                      # the exit
    assert v["regime"] == "exited" and v["episode"]["exit_price"] == 2_560_000

    v = at(hynix, sp500, "2026-07-28")                      # stopped out, run not over (−47%)
    assert v["regime"] == "exited" and not v["episode"]["run_over"]

    v = at(hynix, sp500, "2026-07-29")                      # −52% from the high: the run is over
    assert v["regime"] == "none" and v["episode"]["run_over"] and v["episode"]["parabola_confirmed"]

    assert at(hynix, sp500, "2026-12-30")["regime"] == "none"


def test_path_is_the_same_on_a_cut_frame_and_on_the_full_frame(hynix, sp500):
    """No look-ahead: the stop on 22 Jun is the same whether or not July is known."""
    cut = at(hynix, sp500, "2026-06-22")["episode"]
    b = hynix.index.get_loc(pd.Timestamp("2026-02-26"))
    shock = P.market_shock_days(sp500, hynix.index)
    _, _, rows = P.pcb_run(hynix.values[b:], shock[b:], path=True)
    k = hynix.index.get_loc(pd.Timestamp("2026-06-22")) - b
    assert rows[k][1] == pytest.approx(cut["stop"]) and rows[k][2] == pytest.approx(cut["speed"])


def test_without_the_excusal_march_is_the_exit(hynix, sp500):
    strict = dict(P.CONFIG, excuse_market_shock=False)
    ep = [e for e in P.episodes(hynix, sp500, strict) if e["brand_date"] == "2026-02-26"][0]
    assert (ep["exit_date"], ep["exit_price"]) == ("2026-03-31", 807_000)
    # no benchmark → nothing is excused (fail-safe is the stricter behaviour)
    ep = [e for e in P.episodes(hynix, None) if e["brand_date"] == "2026-02-26"][0]
    assert ep["exit_date"] == "2026-03-31"


def test_market_shock_test_is_the_tape_circuit_breakers_on_what_new_york_had_closed(hynix, sp500):
    flags = pd.Series(P.market_shock_days(sp500, hynix.index), index=hynix.index)
    stress = T.benchmark_stress(sp500, hynix.index - pd.Timedelta(days=1))      # the test itself, asked for the day before
    own = ((stress["dd_sig"] <= T.SP_DD_SIGMA) | (stress["day_sig"] <= T.SP_DAY_SIGMA)).fillna(False)
    assert (flags.values == own.values).all()
    assert flags.loc["2026-03-31"] and flags.loc["2026-06-08"]          # Iran, early June
    assert not flags.loc["2026-03-04"] and not flags.loc["2026-07-02"]  # day zero; the real crash
    assert not P.market_shock_days(None, hynix.index).any()


def test_a_day_is_judged_by_what_was_known_at_the_korean_close(hynix, sp500):
    """v3.51.0. Seoul closes 14 hours before New York. The S&P close of the same date, or a part of that session, must
    not change what is said about the day: else a SELL of the afternoon could be taken back overnight."""
    whole = pd.Series(P.market_shock_days(sp500, hynix.index), index=hynix.index)
    for day in ("2026-03-09", "2026-03-31", "2026-06-08", "2026-07-01", "2026-07-30"):
        before = sp500.loc[:pd.Timestamp(day) - pd.Timedelta(days=1)]           # New York has not closed that date yet
        opens_down = pd.concat([before, pd.Series([before.iloc[-1] * 0.8], index=[pd.Timestamp(day)])])
        for known in (before, opens_down):
            assert P.market_shock_days(known, hynix.loc[:day].index)[-1] == whole.loc[day]
    for day in ("2026-03-31", "2026-06-22", "2026-07-01"):                      # the verdict of a day stays when later closes arrive
        then = P.evaluate(hynix.loc[:day], sp500.loc[:pd.Timestamp(day) - pd.Timedelta(days=1)])
        later = P.evaluate(hynix.loc[:day], sp500)
        for key in ("status", "stop", "next_stop", "excused", "exit_date"):
            assert then["episode"][key] == later["episode"][key]
        assert then["regime"] == later["regime"]


# ------------------------- the rule on built paths -------------------------

def test_speed_schedule():
    c = 100 * 1.01 ** np.arange(120)                        # a new closing high every session
    _, _, rows = P.pcb_run(c, np.zeros(len(c), bool), path=True)
    speed = {i: s for i, _, s, _ in rows}
    assert speed[0] == pytest.approx(0.015) and speed[10] == pytest.approx(0.025)
    assert speed[60] == pytest.approx(0.075) and speed[69] == pytest.approx(0.075)   # capped
    assert c[70] / c[0] >= 2 > c[69] / c[0]
    assert speed[70] == pytest.approx(0.10) and speed[119] == pytest.approx(0.10)    # doubled: fixed
    assert [n for _, _, _, n in rows].count("doubled") == 1


def test_stop_never_above_the_two_previous_closes():
    c = np.array([100, 101, 102, 80.0, 79.0, 78.5])
    shock = np.array([False, False, False, True, True, True])   # excused, so the path goes on
    _, _, rows = P.pcb_run(c, shock, path=True)
    for i, stop, _, _ in rows[1:]:
        assert stop <= min(c[i - 1], c[i - 2] if i >= 2 else c[i - 1]) + 1e-9


def test_floors_act_even_on_a_market_shock_day():
    quiet, shocked = np.array([False, False]), np.array([False, True])
    # first stop 70, stop on day one 70.45
    assert P.pcb_run(np.array([100, 70.2]), shocked)[0] is None       # below the stop, above the floor: excused
    assert P.pcb_run(np.array([100, 70.2]), quiet)[0] == 1            # same close on an ordinary day: exit
    assert P.pcb_run(np.array([100, 69.9]), shocked)[0] == 1          # at or below the first stop: exit
    # 35% below the highest close acts too
    up = list(100 * 1.02 ** np.arange(60))                            # to about 322, doubled on the way
    high = up[-1]
    for close, want in ((high * 0.70, None), (high * 0.64, len(up))):
        c = np.array(up + [close])
        shock = np.zeros(len(c), bool)
        shock[-1] = True
        assert P.pcb_run(c, shock)[0] == want


def test_brand_lapses_after_six_months_without_a_new_high():
    c = np.array([100.0] + [99.9] * 130)
    e, lapsed, rows = P.pcb_run(c, np.zeros(len(c), bool), path=True)
    assert e is None and lapsed and rows[-1][0] == 126


def test_short_or_empty_frame_is_no_brand():
    assert P.evaluate(pd.Series([1.0, 2.0, 3.0]))["regime"] == "none"
    assert P.evaluate(pd.Series(dtype=float))["status"] == "short_frame"


# ------------------------- arbitration with the TCB -------------------------

TCB = {"level": 2, "action": "DE-RISK — peak likely behind us", "level_since": "2026-03-04",
       "post_peak": True, "components_fired": ["shock", "drawdown"], "components": {},
       "peak_price": 1_099_000.0, "peak_date": "2026-02-26", "drawdown_pct": -22.7,
       "last_close": 849_000.0, "last_date": "2026-03-04", "data_status": "fresh"}


def test_outside_a_brand_the_tcb_verdict_passes_through_untouched(hynix, sp500):
    assert P.arbitrate(TCB, None) is TCB
    assert P.arbitrate(TCB, at(hynix, sp500, "2026-02-25")) is TCB      # no brand yet
    assert P.arbitrate(TCB, at(hynix, sp500, "2026-12-30")) is TCB      # run over: the TCB decides
    assert P.arbitrate(None, None) is None


def test_while_the_brand_is_live_the_pcb_decides(hynix, sp500):
    before = json.dumps(TCB, sort_keys=True)
    v = P.arbitrate(TCB, at(hynix, sp500, "2026-03-04"))     # the TCB alone said DE-RISK in the Iran dip
    assert v["governed_by"] == "pcb" and v["level"] == 0 and v["action"] == P.ACTION_LIVE
    assert v["post_peak"] is False and v["level_since"] == "2026-02-26"
    assert v["tcb_shadow"]["level"] == 2 and v["tcb_shadow"]["components_fired"] == ["shock", "drawdown"]
    assert v["pcb"]["regime"] == "live"
    assert json.dumps(TCB, sort_keys=True) == before         # the TCB verdict is not mutated


def test_after_the_stop_is_hit_the_pcb_says_sell_until_the_run_is_over(hynix, sp500):
    v = P.arbitrate(dict(TCB, level=1, post_peak=False), at(hynix, sp500, "2026-07-01"))
    assert v["governed_by"] == "pcb" and v["level"] == 3 and v["action"] == P.ACTION_EXITED
    assert v["level_since"] == "2026-07-01" and v["post_peak"] is True
    assert (v["peak_price"], v["peak_date"]) == (2_919_000, "2026-06-22")
    assert v["drawdown_pct"] == pytest.approx(-12.3, abs=0.05)
    # the TCB offline does not stop the PCB from speaking
    assert P.arbitrate(None, at(hynix, sp500, "2026-07-10"))["level"] == 3


def test_a_new_high_after_the_exit_is_a_sell_that_did_not_mark_the_peak():
    idx = pd.date_range("2020-01-01", periods=420, freq="B")
    flat = [100.0] * 260
    run = list(100 * 1.025 ** np.arange(1, 111))              # brands at 4x, doubles the entry, runs on
    dip = [run[-1] * 0.72] * 3                                # shake-out below the stop, far above −50%
    c = flat + run + dip
    c = c + list(np.linspace(run[-1] * 0.9, run[-1] * 1.5, 420 - len(c)))    # then new highs
    close = pd.Series(c, index=idx)
    v = P.evaluate(close, None)
    assert v["episode"]["doubled_date"] is not None and v["episode"]["status"] == "exited"
    assert v["regime"] == "exited" and v["episode"]["new_high_since_exit"]
    out = P.arbitrate(None, v)
    assert out["level"] == 3 and out["post_peak"] is False


# ------------------------- the run: state, failure -------------------------

def test_run_persists_and_never_raises(hynix, sp500, tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PCB_STATE_FILE", tmp_path / "pcb_state.json")
    df = pd.DataFrame({"close": hynix.loc[:"2026-06-22"]})
    v = P.run_parabola_circuit_breaker(df=df, sp_close=sp500.loc[:"2026-06-22"], today_iso="2026-06-22")
    assert v["regime"] == "live"
    saved = json.loads((tmp_path / "pcb_state.json").read_text())
    assert saved["updated"] == "2026-06-22" and saved["verdict"]["episode"]["brand_date"] == "2026-02-26"
    # no usable frame while the PCB decides → the stored verdict, flagged stale; state left alone
    v = P.run_parabola_circuit_breaker(df=pd.DataFrame({"x": [1.0]}), sp_close=sp500)
    assert v["regime"] == "live" and v["status"] == "stale"
    assert json.loads((tmp_path / "pcb_state.json").read_text())["updated"] == "2026-06-22"
    # persist=False leaves no trace
    monkeypatch.setattr(P, "PCB_STATE_FILE", tmp_path / "other.json")
    P.run_parabola_circuit_breaker(df=df, sp_close=sp500, persist=False)
    assert not (tmp_path / "other.json").exists()


def test_a_failing_fetch_takes_the_pcb_offline_not_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "PCB_STATE_FILE", tmp_path / "pcb_state.json")

    def boom(*a, **k):
        raise RuntimeError("network down")
    monkeypatch.setattr(T, "fetch_tcb_ohlcv", boom)
    assert P.run_parabola_circuit_breaker() is None
    monkeypatch.setattr(T, "fetch_tcb_ohlcv", lambda *a, **k: None)
    assert P.run_parabola_circuit_breaker() is None
    assert P.arbitrate(TCB, None) is TCB


def test_a_failed_fetch_while_the_pcb_decides_serves_the_stored_verdict_as_stale(hynix, sp500, tmp_path, monkeypatch):
    """Same contract as the Tape Circuit Breaker: the brief never silently loses the
    breaker that was deciding. No stored live/exited verdict → offline (None)."""
    monkeypatch.setattr(P, "PCB_STATE_FILE", tmp_path / "pcb_state.json")
    monkeypatch.setattr(T, "fetch_tcb_ohlcv", lambda *a, **k: None)
    monkeypatch.setattr(T, "fetch_benchmark_closes", lambda *a, **k: None)
    for day, regime, level in (("2026-06-22", "live", 0), ("2026-07-10", "exited", 3)):
        df = pd.DataFrame({"close": hynix.loc[:day]})
        P.run_parabola_circuit_breaker(df=df, sp_close=sp500.loc[:day], today_iso=day)
        v = P.run_parabola_circuit_breaker()                     # next day: the fetch fails
        assert v["regime"] == regime and v["status"] == "stale" and v["last_date"] == day
        out = P.arbitrate(TCB, v)
        assert out["governed_by"] == "pcb" and out["level"] == level and out["data_status"] == "stale"
        from src.email_module.template import _build_pcb_banner
        assert "STALE DATA" in _build_pcb_banner(out)
        stored = json.loads((tmp_path / "pcb_state.json").read_text())
        assert stored["updated"] == day and stored["verdict"]["status"] == "data_ok"   # state not overwritten
    # the run is over in the stored state → nothing to carry: offline, the TCB decides
    df = pd.DataFrame({"close": hynix})
    P.run_parabola_circuit_breaker(df=df, sp_close=sp500, today_iso="2026-12-30")
    assert P.run_parabola_circuit_breaker() is None


# ------------------------- what the brief shows -------------------------

def test_banner_while_live_and_after_the_exit(hynix, sp500):
    from src.email_module.template import _build_pcb_banner
    live = _build_pcb_banner(P.arbitrate(TCB, at(hynix, sp500, "2026-06-22")))
    assert "PARABOLA CIRCUIT BREAKER — RUN LIVE" in live and "₩2,919,000" in live
    assert "2026-05-27" in live and "2026-03-31" in live          # doubled; the excused close
    assert "Stop for the next close" in live
    sold = _build_pcb_banner(P.arbitrate(TCB, at(hynix, sp500, "2026-07-01")))
    assert "PARABOLA CIRCUIT BREAKER — SELL" in sold
    assert "₩2,560,000" in sold and "88% of the high" in sold and "2.33× the brand price" in sold


def test_prompt_quotes_the_pcb_and_the_post_peak_rule_follows_post_peak(hynix, sp500):
    from src.analysis.llm_summarizer import NewsTriage, build_sonnet_analysis_prompt
    triage = NewsTriage(relevant_news=[], broker_actions=[], trendforce_commentary=[], indicator_relevance={})

    def prompt(tcb, pcb):
        return build_sonnet_analysis_prompt(
            triage=triage, performance_data=[], estimates_data={}, big_movers=[], prior_state={},
            computed_metrics={"tape_circuit_breaker": tcb or {}, "parabola_circuit_breaker": pcb or {}})

    pcb = at(hynix, sp500, "2026-06-22")
    text = prompt(P.arbitrate(TCB, pcb), pcb)
    assert "PARABOLA CIRCUIT BREAKER: RUN LIVE" in text and "HARD RULE — POST-PEAK STATE" not in text
    pcb = at(hynix, sp500, "2026-07-01")
    text = prompt(P.arbitrate(TCB, pcb), pcb)
    assert "PARABOLA CIRCUIT BREAKER: SELL" in text and "HARD RULE — POST-PEAK STATE" in text
    # outside a brand nothing changes: the TCB line and rule as before, no PCB line
    pcb = at(hynix, sp500, "2026-12-30")
    text = prompt(P.arbitrate(TCB, pcb), pcb)
    assert "TAPE CIRCUIT BREAKER: LEVEL 2" in text and "HARD RULE — POST-PEAK STATE" in text
    assert "PARABOLA CIRCUIT BREAKER" not in text
    # a stale PCB verdict says so in the prompt
    stale = dict(at(hynix, sp500, "2026-06-22"), status="stale")
    assert "PARABOLA CIRCUIT BREAKER DATA IS STALE" in prompt(P.arbitrate(TCB, stale), stale)
    # a sell that did not mark the peak does not claim the peak is behind us
    stale_peak = dict(P.arbitrate(TCB, at(hynix, sp500, "2026-07-01")), post_peak=False)
    assert "HARD RULE — POST-PEAK STATE" not in prompt(stale_peak, None)


def _analysis(phase=4):
    from src.analysis.llm_summarizer import BriefAnalysis, CaseScenario, ExecutiveSummary
    case = lambda p, m, r: CaseScenario(probability_pct=p, peak_months_away=m,           # noqa: E731
                                        peak_window_start="Q3", peak_window_end="Q4", return_to_peak_pct=r)
    es = ExecutiveSummary(
        current_phase=phase, current_phase_label="Boom", tier_status_summary="T1: 4/6",
        new_triggers_today=[], base_case=case(50, 4, 18), bull_case=case(25, 12, 55),
        bear_case=case(25, 0, -15), delta_from_prior_text="", urgent_attention_needed=False,
        urgent_attention_text="")
    return BriefAnalysis(executive_summary=es, big_movers=[], indicator_assessments=[],
                         top_5_deep_dives=[], market_summary="t", key_news_summary=[],
                         cycle_position_call="t")


def test_the_whole_email_follows_the_breaker_that_decides(hynix, sp500):
    from src.email_module.template import build_email_html
    tcb = dict(TCB, components={"shock": {"fired": True}, "drawdown": {"fired": True}})

    def render(verdict):
        from datetime import datetime
        return build_email_html(analysis=_analysis(), performance=[], chart_base64="", tcb_verdict=verdict,
                                brief_datetime=datetime(2026, 7, 2, 7, 0))   # fixed, so renders compare

    # brand live: the PCB banner, no Tape Circuit Breaker banner, the peak is still ahead
    live = render(P.arbitrate(tcb, at(hynix, sp500, "2026-03-04")))
    assert "PARABOLA CIRCUIT BREAKER — RUN LIVE" in live
    assert "TAPE CIRCUIT BREAKER" not in live and "TAPE STATE: POST-PEAK" not in live
    assert "estimates the peak is" in live
    # stopped out: the PCB SELL banner and post-peak framing from the run's high
    sold = render(P.arbitrate(tcb, at(hynix, sp500, "2026-07-01")))
    assert "PARABOLA CIRCUIT BREAKER — SELL" in sold and "TAPE CIRCUIT BREAKER" not in sold
    assert "TAPE STATE: POST-PEAK" in sold and "₩2,919,000 on 2026-06-22" in sold
    assert "estimates the trough is" in sold
    # no brand / run over: exactly the email the Tape Circuit Breaker alone produces
    for day in ("2026-02-25", "2026-12-30"):
        assert render(P.arbitrate(tcb, at(hynix, sp500, day))) == render(tcb)
    assert "TAPE CIRCUIT BREAKER" in render(tcb) and "PARABOLA CIRCUIT BREAKER" not in render(tcb)


def test_fast_tier_binds_the_new_names_at_module_level():
    # same class of bug as the v3.42.1 hotfix: a call whose import did not land
    import src.fast_tier as ft
    assert ft.arbitrate_breakers is P.arbitrate
    assert ft.run_parabola_circuit_breaker is P.run_parabola_circuit_breaker


def test_the_daily_run_is_wired():
    src = Path("src/fast_tier.py").read_text()
    assert "run_parabola_circuit_breaker()" in src and "arbitrate_breakers(tcb_verdict, pcb_verdict)" in src
    assert '"parabola_circuit_breaker": pcb_verdict or {}' in src
    tpl = Path("src/email_module/template.py").read_text()
    assert 'tcb_verdict.get("governed_by") == "pcb"' in tpl
