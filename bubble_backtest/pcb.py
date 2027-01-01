#!/usr/bin/env python3
"""Parabola Circuit Breaker — backtest of the rule in parabola_circuit_breaker.py (research only).

Nothing here is wired into fast_tier / deep_tier / the Tape Circuit Breaker. The rule itself
lives in parabola_circuit_breaker.py (self-contained); this script runs it on the study's
candidates and writes results/pcb_summary.md, pcb_summary.json and pcb_hynix_trace.csv.
"""
import json
import warnings

import numpy as np
import pandas as pd

import analyze as A
import lib
from parabola_circuit_breaker import CONFIG, market_shock_days, parabola_circuit_breaker, pcb_run

warnings.filterwarnings("ignore")
OUT = lib.HERE / "results"
G4 = "6m>=4x"
HORIZON = 756

PCB = CONFIG
FASTER = dict(CONFIG, doubled_speed=None)                                       # without the doubled switch
PLAIN = dict(CONFIG, start_speed=0.002, max_speed=0.05, doubled_speed=None, excuse_market_shock=False)
RULES = [("plain SAR 0.002 / 0.001 / 0.05", PLAIN), ("faster start 0.015, shock days excused", FASTER),
         ("Parabola Circuit Breaker (adds speed 0.10 once doubled)", PCB)]


def candidates(S, meta):
    E = A.build(S, meta, strict=True, gates=[G4])
    E = E[(E.gate == G4) & (E.ticker != "3436.T")].copy()      # Sumco: brand rests on bad pre-listing prints
    E["real"] = (E.up >= 2) & (E.dd >= E.fall_rule)
    E["chips"] = E.cls.isin(["memory", "semis"])
    E["now"] = E.gate_date >= pd.Timestamp("2025-01-01")
    E["cohort"] = E.gate_date <= pd.Timestamp("2024-01-01")
    return E.reset_index(drop=True)


def listed(cfg, ticker):
    """The rule for this listing: outside the US (a suffix in the ticker) only S&P sessions of earlier dates count."""
    return dict(cfg, sp_lag_days=1 if "." in ticker else 0)


def evaluate(S, E, sp, cfg, same_day=False):
    """`same_day`: the first version of 1 Jan 2027, which let the S&P close of the same date count for every listing."""
    kept, result, lag = [], [], []
    for r in E.itertuples():
        idx, vf = S[r.ticker]
        cfg = dict(cfg, sp_lag_days=0) if same_day else listed(cfg, r.ticker)
        v = vf[r.t0:r.t0 + HORIZON + 1]
        shock = market_shock_days(sp, idx, cfg)[r.t0:r.t0 + HORIZON + 1]
        n, pk = len(v), r.pk - r.t0
        e, lapsed, rows = pcb_run(v, shock, cfg, path=True)
        e = e if e is not None else (rows[-1][0] if lapsed else n - 1)     # exit, lapse day, or last bar
        post = np.flatnonzero(v[pk:] <= (1 - r.fall_rule) * v[pk])
        fi = pk + int(post[0]) if len(post) else n - 1
        px = v[e] if e <= fi else min(v[e], v[fi])                           # never credit an exit after the run has ended
        kept.append(px / v[pk])
        result.append(v[e] / v[0])
        lag.append(e - pk)
    return np.array(kept), np.array(result), np.array(lag)


def main():
    S, meta = lib.load()
    sp = pd.Series(S["^GSPC"][1], index=S["^GSPC"][0])
    E = candidates(S, meta)
    chips_real = (E.chips & E.real).values
    now_real = (E.chips & E.now & E.real).values
    old_real = (E.chips & ~E.now & E.real).values
    all_real = (E.real & E.cohort).values
    chips = E.chips.values
    L = []
    say = lambda s="": (L.append(s), print(s, flush=True))   # noqa: E731
    say("# Parabola Circuit Breaker — backtest")
    say(f"Candidates: 4x in six months at a 3-year high. Chips = memory + semis: {int(chips.sum())} candidates, "
        f"{int(chips_real.sum())} real parabolas ({int(now_real.sum())} branded 2025-26, {int(old_real.sum())} earlier). "
        f"All sectors, cohort to 2024: {int(all_real.sum())} real parabolas.")
    say("")
    say("| rule | all chips kept | this cycle mean / median | earlier chips | all sectors | lose money | typical loss | worst loss | median result | mean result |")
    say("|---|---|---|---|---|---|---|---|---|---|")
    summ, res = {}, {}
    for name, cfg in RULES:
        K, R, X = evaluate(S, E, sp, cfg)
        res[name] = (K, R, X)
        lose = R[chips] < 1
        s = dict(all_chips=float(K[chips_real].mean()), now_mean=float(K[now_real].mean()), now_median=float(np.median(K[now_real])),
                 earlier=float(K[old_real].mean()), all_sectors=float(K[all_real].mean()), lose=float(lose.mean()),
                 typical_loss=float(np.median(R[chips][lose]) - 1), worst_loss=float(R[chips].min() - 1),
                 median_result=float(np.median(R[chips])), mean_result=float(R[chips].mean()),
                 before_peak_now=float((X[now_real] < 0).mean()))
        summ[name] = s
        say(f"| {name} | {s['all_chips']:.1%} | {s['now_mean']:.1%} / {s['now_median']:.0%} | {s['earlier']:.1%} | {s['all_sectors']:.1%} | "
            f"{s['lose']:.0%} | {s['typical_loss']:.0%} | {s['worst_loss']:.0%} | x{s['median_result']:.2f} | x{s['mean_result']:.2f} |")
    say("")
    say("Kept = exit price as a share of the run's peak, real parabolas only. Loss columns = all chip candidates, entry at the brand price,")
    say("result = price at the exit (or when the brand lapses) divided by entry.")
    K0 = evaluate(S, E, sp, PCB, same_day=True)[0]
    say("")
    say("Market-wide shock days count only S&P sessions that had closed before the stock's own close: for listings outside the US")
    say("those of earlier dates. The first version of 1 Jan 2027 let the S&P close of the same date count for every listing, which")
    say(f"a stock in Asia or Europe cannot know at its close. With it the Parabola Circuit Breaker kept {K0[chips_real].mean():.1%} on all chips,")
    say(f"{K0[now_real].mean():.1%} / {np.median(K0[now_real]):.0%} this cycle, {K0[old_real].mean():.1%} on earlier chips and {K0[all_real].mean():.1%} on all sectors.")

    K, R, X = res[RULES[2][0]]
    Kf = res[RULES[1][0]][0]
    say("\n## This cycle, name by name (Parabola Circuit Breaker)")
    say("| ticker | brand | peak | peak / entry | exit vs peak (sessions) | kept | exit / entry | without the doubled speed: kept |")
    say("|---|---|---|---|---|---|---|---|")
    for i in np.flatnonzero(now_real):
        r = E.iloc[i]
        say(f"| {r.ticker} | {r.gate_date.date()} | {r.peak_date.date()} | x{r.up:.2f} | {int(X[i]):+d} | {K[i]:.0%} | x{K[i] * r.up:.2f} | {Kf[i]:.0%} |")

    # SK Hynix on unadjusted closes, through the stand-alone entry point (brand detection included)
    H = pd.read_csv(lib.DATA / "hynix_raw.csv", index_col=0, parse_dates=True)
    hc = H["Close"].astype(float)
    eps = parabola_circuit_breaker(hc, sp)                       # Seoul: the default, S&P sessions of earlier dates
    ep = [x for x in eps if x["brand_date"] >= pd.Timestamp("2025-01-01")][0]
    peak = float(hc.max())
    b = hc.index.get_loc(ep["brand_date"])
    _, _, rows = pcb_run(hc.values[b:], market_shock_days(sp, hc.index)[b:], PCB, path=True)
    shock = market_shock_days(sp, hc.index)
    tr = pd.DataFrame([(hc.index[b + i].date(), float(hc.iloc[b + i]), round(st), round(sp_, 4), bool(shock[b + i]), note)
                       for i, st, sp_, note in rows], columns=["date", "close", "stop", "speed", "market_shock_day", "note"])
    tr.to_csv(OUT / "pcb_hynix_trace.csv", index=False)
    say(f"\n## SK Hynix, unadjusted closes (brand {ep['brand_date'].date()} at ₩{ep['entry']:,.0f}; peak ₩{peak:,.0f})")
    say(f"- first stop ₩{ep['first_stop']:,.0f}")
    for _, r in tr[tr.note.isin(["excused", "doubled"])].iterrows():
        say(f"- {r.date}: {r.note} (close ₩{r.close:,.0f}, stop ₩{r.stop:,.0f}, speed {r.speed})")
    pkrow = tr[tr.close == peak].iloc[0]
    say(f"- {pkrow.date}: peak, stop ₩{pkrow.stop:,.0f} ({1 - pkrow.stop / peak:.0%} below), speed {pkrow.speed}")
    say(f"- {ep['exit_date'].date()}: {ep['status'].upper()} at ₩{ep['exit_price']:,.0f} (stop ₩{tr.stop.iloc[-1]:,.0f}) = "
        f"{ep['exit_price'] / peak:.1%} of the peak, x{ep['exit_price'] / ep['entry']:.2f} entry")
    for name, cfg in RULES[:2]:
        e2, _, _ = pcb_run(hc.values[b:], shock[b:], cfg)
        d2 = hc.index[b + e2]
        say(f"- {name}: exit {d2.date()} at ₩{float(hc.loc[d2]):,.0f} ({float(hc.loc[d2]) / peak:.0%} of the peak)")
    later = [x for x in eps if x["brand_date"] > ep["brand_date"]]
    say(f"- brands since: {len(later)}; status today: {'live brand' if eps[-1]['status'] == 'live' else 'no live brand'}")

    # does the stand-alone entry point (its own brand detection and re-arm rule) find the study's chip brands?
    hit = same_exit = 0
    sub = E[E.chips]
    for r in sub.itertuples():
        idx, vf = S[r.ticker]
        rule = listed(PCB, r.ticker)
        got = {x["brand_date"]: x for x in parabola_circuit_breaker(pd.Series(vf, index=idx), sp, rule)}
        if r.gate_date in got:
            hit += 1
            e, lapsed, rows = pcb_run(vf[r.t0:r.t0 + HORIZON + 1], market_shock_days(sp, idx, rule)[r.t0:r.t0 + HORIZON + 1], rule, path=True)
            want = idx[r.t0 + e] if e is not None else (idx[r.t0 + rows[-1][0]] if lapsed else None)
            same_exit += int(got[r.gate_date]["exit_date"] == want or (want is None and got[r.gate_date]["status"] == "live"))
    say(f"\nStand-alone entry point on the {len(sub)} chip candidates: finds {hit} of the study's brand days; same outcome date on {same_exit} of those.")
    (OUT / "pcb_summary.md").write_text("\n".join(L) + "\n")
    (OUT / "pcb_summary.json").write_text(json.dumps(dict(
        config=CONFIG, rules=summ,
        hynix=dict(brand=str(ep["brand_date"].date()), entry=ep["entry"], exit=str(ep["exit_date"].date()),
                   price=ep["exit_price"], kept=ep["exit_price"] / peak)), indent=1))


if __name__ == "__main__":
    main()
