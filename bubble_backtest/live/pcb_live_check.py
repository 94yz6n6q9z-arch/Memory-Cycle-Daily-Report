"""Live dry run of the production breakers on GitHub's machines.

Usage:  python pcb_live_check.py <checkout of the production code> <results dir>

Runs what the daily run does for the breakers, in the same order and through the
names the daily run imports:  Tape Circuit Breaker -> Parabola Circuit Breaker ->
arbitration, on live prices. Then the weekly report's path of the same circuit
breaker: the sessions of this week and the year it plays back. No email, no AI calls, no secrets. State files are
written inside the throwaway checkout only and are never committed.
"""
import json
import os
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

prod, out_dir = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
out_dir.mkdir(parents=True, exist_ok=True)
res = {"ok": False, "ran_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "steps": {}}
failed = []


def step(name, fn):
    try:
        res["steps"][name] = fn()
        print(f"[ok]   {name}: {json.dumps(res['steps'][name], default=str)[:600]}", flush=True)
    except Exception as e:
        failed.append(name)
        res["steps"][name] = {"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]}
        print(f"[FAIL] {name}: {type(e).__name__}: {e}", flush=True)


os.chdir(prod)
sys.path.insert(0, str(prod))
ctx = {}


def s_ref():
    import numpy, pandas, yfinance
    sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    subj = subprocess.run(["git", "log", "-1", "--format=%s"], capture_output=True, text=True).stdout.strip()
    return {"commit": sha[:7], "subject": subj, "python": sys.version.split()[0],
            "pandas": pandas.__version__, "numpy": numpy.__version__, "yfinance": yfinance.__version__}


def s_import():
    import src.fast_tier as ft
    from src.analysis import parabola_circuit_breaker as P, tape_circuit_breaker as T
    assert ft.arbitrate_breakers is P.arbitrate and ft.run_parabola_circuit_breaker is P.run_parabola_circuit_breaker
    ctx.update(ft=ft, P=P, T=T)
    return {"fast_tier_imports": True, "config": P.CONFIG}


def s_state_before():
    tcb = json.loads(Path("state/tcb_state.json").read_text())
    v = tcb.get("last_verdict") or {}
    return {"tcb_state": {k: v.get(k) for k in ("level", "action", "level_since", "last_date", "data_status")},
            "pcb_state_exists": Path("state/pcb_state.json").exists()}


def s_tcb():
    v = ctx["ft"].run_tape_circuit_breaker()
    ctx["tcb"] = v
    assert v is not None, "Tape Circuit Breaker offline"
    return {k: v.get(k) for k in ("level", "action", "level_since", "post_peak", "data_status", "last_close",
                                   "last_date", "peak_price", "peak_date", "drawdown_pct", "components_fired")}


def s_pcb():
    v = ctx["ft"].run_parabola_circuit_breaker()
    ctx["pcb"] = v
    assert v is not None, "Parabola Circuit Breaker offline"
    saved = json.loads(Path("state/pcb_state.json").read_text())
    assert saved["verdict"]["regime"] == v["regime"]
    return {"verdict": v, "state_file_written": True, "state_updated": saved["updated"]}


def s_arbitrate():
    out = ctx["ft"].arbitrate_breakers(ctx.get("tcb"), ctx.get("pcb"))
    ctx["out"] = out
    return {"passes_tcb_through_untouched": out is ctx.get("tcb"), "governed_by": (out or {}).get("governed_by", "tcb"),
            "level": (out or {}).get("level"), "action": (out or {}).get("action"),
            "level_since": (out or {}).get("level_since")}


def s_replay():
    import pandas as pd
    P, T = ctx["P"], ctx["T"]
    df, sp = T.fetch_tcb_ohlcv(period="5y"), T.fetch_benchmark_closes(period="5y")
    close = df["close"]
    shock = pd.Series(P.market_shock_days(sp, close.index), index=close.index)
    days = [d for d in close.index if d >= pd.Timestamp("2025-06-01")]
    prev, changes = None, []
    for d in days:
        r = P.evaluate(close.loc[:d], sp.loc[:d])
        if r["regime"] != prev:
            ep = r.get("episode") or {}
            changes.append({"date": str(d.date()), "regime": r["regime"], "close": float(close.loc[d]),
                            "brand": ep.get("brand_date"), "exit": ep.get("exit_date")})
            prev = r["regime"]
    eps = P.episodes(close, sp)
    return {"rows": int(len(close)), "from": str(close.index[0].date()), "to": str(close.index[-1].date()),
            "benchmark_rows": int(len(sp)), "days_replayed": len(days), "regime_changes": changes,
            "episodes": eps,
            "market_shock_days_2026": [str(d.date()) for d in shock.index[shock.values] if d.year == 2026]}


def s_email():
    from datetime import datetime as dt
    from src.analysis.llm_summarizer import BriefAnalysis, CaseScenario, ExecutiveSummary
    from src.email_module.template import build_email_html
    case = lambda p, m, r: CaseScenario(probability_pct=p, peak_months_away=m, peak_window_start="Q3",
                                        peak_window_end="Q4", return_to_peak_pct=r)
    es = ExecutiveSummary(current_phase=5, current_phase_label="x", tier_status_summary="x", new_triggers_today=[],
                          base_case=case(50, 4, 18), bull_case=case(25, 12, 55), bear_case=case(25, 0, -15),
                          delta_from_prior_text="", urgent_attention_needed=False, urgent_attention_text="")
    an = BriefAnalysis(executive_summary=es, big_movers=[], indicator_assessments=[], top_5_deep_dives=[],
                       market_summary="t", key_news_summary=[], cycle_position_call="t")
    render = lambda v: build_email_html(analysis=an, performance=[], chart_base64="", tcb_verdict=v,
                                        brief_datetime=dt(2027, 1, 2, 7, 0))
    html = render(ctx["out"])
    return {"tape_banner": "TAPE CIRCUIT BREAKER" in html, "parabola_banner": "PARABOLA CIRCUIT BREAKER" in html,
            "same_email_as_tcb_alone": html == render(ctx["tcb"]), "html_chars": len(html)}


def s_weekly():
    """The weekly report's path of the circuit breaker on live prices: the sessions of this week, and the year that the
    first report with new rules plays back. Each is run with the parabola mode and with it switched off."""
    import types
    from datetime import timedelta
    from src.weekly import collect, handover, layout, replay, store
    from src.weekly.model import Carry
    P = ctx["P"]
    today = datetime.now(timezone.utc).date()
    end = today - timedelta(days=(today.weekday() - 4) % 7)                 # the last Friday, today if it is one
    frame, bench = collect.tape(end)
    long = collect.long_closes(end)
    report, words, carry = store.load(store.reports()[-1])
    history = long if long is not None else frame["close"]
    year_ago = {"level": 0, "level_since": None, "through": (report.period.end - timedelta(days=365)).isoformat()}

    def both():
        return (replay.tape_alarm(frame, bench, carry.alarm, end, closes=long),
                replay.tape_alarm(frame, bench, year_ago, report.period.end, closes=long))
    (days, state), (past, past_state) = both()
    keep, replay.parabola_possible = replay.parabola_possible, lambda *a: False
    try:
        (days0, state0), (past0, past_state0) = both()
    finally:
        replay.parabola_possible = keep
    told = lambda rows: [(str(d["day"]), d["level"], d["level_since"], d["action"]) for d in rows]      # noqa: E731
    assert told(days) == told(days0) and state == state0, "this week differs with the parabola mode"
    assert told(past) == told(past0) and past_state == past_state0, "the year played back differs with the parabola mode"
    assert not any("pcb" in d or "parabola_failed" in d for d in days + past), "a session of the past in parabola mode"
    steps, level = [], None
    for d in past:
        if d["level"] != level:
            steps.append([str(d["day"]), d["level"]])
            level = d["level"]
    page = layout.page(report, words, {n: f"cid:{n}" for n in ("cycle", "matrix", "spot", "captive", "spectrum", "analysts")})
    handover._alarm(Carry(datetime.now(timezone.utc), state, {}), types.SimpleNamespace(tape=frame, benchmark=bench))
    saved = json.loads(Path("state/tcb_state.json").read_text())
    assert (saved["level"], saved["level_since"]) == (state["level"], state["level_since"])
    return {"week_to": str(end), "tape_rows": int(len(frame)), "long_rows": None if long is None else int(len(long)),
            "long_from": None if long is None else str(long.index[0].date()), "benchmark_rows": int(len(bench)),
            "last_report": str(report.period.end), "carried_alarm": carry.alarm,
            "a_brand_is_possible": bool(replay.parabola_possible(history, end)),
            "this_week": told(days), "state_after": state, "same_without_the_mode": True,
            "year_played_back": {"sessions": len(past), "level_steps": steps, "state": past_state},
            "the_rule_itself_on_the_past": [{k: e[k] for k in ("brand_date", "status", "exit_date", "run_end_date",
                                                               "excused", "parabola_confirmed")}
                                            for e in P.episodes(history, bench)],
            "page_of_the_last_report": {"chars": len(page), "title": layout.title(report),
                                        "tape_box": "TAPE CIRCUIT BREAKER" in page, "parabola_box": "PARABOLA" in page},
            "file_for_the_daily_report": {k: saved[k] for k in ("level", "level_since")}}


def s_tests():
    import glob
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
                        "tests/test_v3_50_0_parabola_circuit_breaker.py", "tests/test_v3_42_0_tcb_and_truth.py",
                        "tests/test_v3_46_0_tcb_breaking_distv2.py", *sorted(glob.glob("tests/test_weekly_*.py"))],
                       capture_output=True, text=True)
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    assert r.returncode == 0, (r.stdout or "")[-1500:]
    return {"returncode": r.returncode, "summary": tail[0]}


for name, fn in (("ref", s_ref), ("import", s_import), ("state_before", s_state_before), ("tcb", s_tcb),
                 ("pcb", s_pcb), ("arbitrate", s_arbitrate), ("replay", s_replay), ("email", s_email),
                 ("weekly", s_weekly), ("tests", s_tests)):
    step(name, fn)

res["ok"], res["failed_steps"] = not failed, failed
(out_dir / "pcb_live_check.json").write_text(json.dumps(res, indent=1, default=str))
print("RESULT:", "ok" if res["ok"] else f"FAILED {failed}")
sys.exit(0 if res["ok"] else 1)
