#!/usr/bin/env python3
"""Stage 3 — circuit-breaker study for parabola candidates (research only; nothing is wired
into the Tape Circuit Breaker).

Question: from the day a stock is branded a parabola candidate (4x in six months at a 3-year
high), which exit rule keeps the most of a real parabola without being knocked out by the
setbacks real parabolas have on the way up — and how much does it cost on the candidates
that fizzle?

Every rule is run on every candidate from the brand day, using only past closes. Real /
fizzled is the strict ex-post label from analyze.py section 10.
"""
import json
import warnings

import numpy as np
import pandas as pd

import analyze as A
import lib

warnings.filterwarnings("ignore")
G4 = "6m>=4x"
HORIZON = 756
OUT = lib.HERE / "results"


# ------------------------------------------------------------------ rule primitives
def trail(pct):
    def f(v, ctx):
        rm = np.maximum.accumulate(v)
        hit = np.flatnonzero(v <= (1 - pct) * rm)
        return int(hit[0]) if len(hit) else None
    return f


def sar_daily(step, mx, init_lb=20):
    """Wilder's parabolic SAR on closes: the stop accelerates with every new high."""
    def f(v, ctx):
        pre = ctx["pre"]
        sar = float(pre[-init_lb:].min()) if len(pre) >= 2 else v[0] * 0.8
        ep, af = v[0], step
        for i in range(1, len(v)):
            sar = sar + af * (ep - sar)
            lo2 = min(v[i - 1], v[i - 2] if i >= 2 else v[i - 1])
            sar = min(sar, lo2)
            if v[i] < sar:
                return i
            if v[i] > ep:
                ep, af = v[i], min(af + step, mx)
        return None
    return f


def weekly_bars(v, start_weekday):
    """Group daily closes into 5-bar weeks (calendar-free, good enough for a stop)."""
    n = len(v)
    ends = list(range(4, n, 5))
    if not ends or ends[-1] != n - 1:
        ends.append(n - 1)
    bars, s = [], 0
    for e in ends:
        seg = v[s:e + 1]
        bars.append((e, seg.max(), seg.min(), seg[-1]))
        s = e + 1
    return bars


def sar_weekly(step, mx, init_weeks=8, confirm_close=True):
    def f(v, ctx):
        pre = ctx["pre"]
        sar = float(pre[-5 * init_weeks:].min()) if len(pre) >= 5 else v[0] * 0.7
        bars = weekly_bars(v, 0)
        ep, af = bars[0][1], step
        for k in range(1, len(bars)):
            sar = sar + af * (ep - sar)
            sar = min(sar, bars[k - 1][2], bars[k - 2][2] if k >= 2 else bars[k - 1][2])
            e, hi, lo, cl = bars[k]
            if (cl if confirm_close else lo) < sar:
                return e
            if hi > ep:
                ep, af = hi, min(af + step, mx)
        return None
    return f


def chandelier(k, win=22):
    def f(v, ctx):
        full = np.r_[ctx["pre"][-(win + 1):], v]
        off = len(full) - len(v)
        ar = np.abs(np.diff(np.log(full)))
        atr = pd.Series(ar).rolling(win, min_periods=10).mean().values   # aligned to full[1:]
        rm = np.maximum.accumulate(v)
        for i in range(1, len(v)):
            a = atr[off + i - 1]
            if np.isfinite(a) and v[i] < rm[i] * (1 - k * a):
                return i
        return None
    return f


def ma_break(win=50, confirm=2):
    def f(v, ctx):
        full = np.r_[ctx["pre"][-win:], v]
        off = len(full) - len(v)
        ma = pd.Series(full).rolling(win, min_periods=win).mean().values
        below = 0
        for i in range(1, len(v)):
            m = ma[off + i]
            below = below + 1 if (np.isfinite(m) and v[i] < m) else 0
            if below >= confirm:
                return i
        return None
    return f


def depth_and_time(pct, bars, hard=0.35):
    """Exit when the price is still `pct` below its high `bars` sessions after that high
    (a setback that does not heal), or at the hard stop."""
    def f(v, ctx):
        hi = 0
        for i in range(1, len(v)):
            if v[i] >= v[hi]:
                hi = i
                continue
            dd = 1 - v[i] / v[hi]
            if dd >= hard or (dd >= pct and i - hi >= bars):
                return i
        return None
    return f


def staged(loose, tight_fn, arm):
    """Loose stop until `arm(i, v, ctx)` is true, then hand over to a tighter rule."""
    def f(v, ctx):
        rm = v[0]
        for i in range(1, len(v)):
            rm = max(rm, v[i])
            if v[i] <= (1 - loose) * rm:
                return i
            if arm(i, v, ctx):
                sub = tight_fn(v[i:], dict(pre=np.r_[ctx["pre"], v[:i]], r252=ctx["r252"][i:], r126=ctx["r126"][i:],
                                           cluster=ctx["cluster"][i:], below_ma50=ctx["below_ma50"][i:]))
                return None if sub is None else i + sub
        return None
    return f


def ratchet(levels):
    """Stop distance tightens as the run extends: levels = [(multiple_of_brand, stop_pct), ...]."""
    def f(v, ctx):
        rm = v[0]
        for i in range(1, len(v)):
            rm = max(rm, v[i])
            m = rm / v[0]
            pct = [p for thr, p in levels if m >= thr][-1]
            if v[i] <= (1 - pct) * rm:
                return i
        return None
    return f


def ratchet_plus(levels, cluster_stop=None, confirm=1, need_trend_break=False, hard=0.35):
    """Ratchet stop with optional enrichments taken from the Tape Circuit Breaker:
      cluster_stop      tighten to this distance while an idiosyncratic shock cluster is live
                        (>=3 idio shocks in 10 sessions, latched 5 — the BREAKING rule)
      confirm           closes in a row below the stop before acting
      need_trend_break  also require close < 50-day average (unless the hard stop is hit)
    """
    def f(v, ctx):
        rm, below = v[0], 0
        for i in range(1, len(v)):
            rm = max(rm, v[i])
            m = rm / v[0]
            pct = [p for thr, p in levels if m >= thr][-1]
            if cluster_stop is not None and ctx["cluster"][i]:
                pct = min(pct, cluster_stop)
            dd = 1 - v[i] / rm
            hit = dd >= pct
            if hit and need_trend_break and dd < hard and not ctx["below_ma50"][i]:
                hit = False
            below = below + 1 if hit else 0
            if below >= confirm:
                return i
        return None
    return f


arm_double = lambda i, v, ctx: v[i] >= 2 * v[0]                          # noqa: E731
arm_blowoff = lambda i, v, ctx: (ctx["r252"][i] >= 10) or (ctx["r126"][i] >= 5)   # noqa: E731
arm_either = lambda i, v, ctx: arm_double(i, v, ctx) or arm_blowoff(i, v, ctx)    # noqa: E731

LV = [(1.0, 0.35), (2.0, 0.25), (3.0, 0.20)]
RULES = {
    "trail -20%": trail(0.20),
    "trail -25%": trail(0.25),
    "trail -30% (TCB base gate)": trail(0.30),
    "trail -35%": trail(0.35),
    "SAR daily 0.02/0.20 (textbook)": sar_daily(0.02, 0.20),
    "SAR daily 0.01/0.10": sar_daily(0.01, 0.10),
    "SAR daily 0.005/0.05": sar_daily(0.005, 0.05),
    "SAR weekly 0.02/0.20": sar_weekly(0.02, 0.20),
    "SAR weekly 0.03/0.30": sar_weekly(0.03, 0.30),
    "SAR weekly 0.01/0.10": sar_weekly(0.01, 0.10),
    "chandelier 4x ATR": chandelier(4),
    "chandelier 5x ATR": chandelier(5),
    "chandelier 6x ATR": chandelier(6),
    "2 closes below 50-day avg": ma_break(50, 2),
    "-20% and not healed in 3 weeks (hard -35%)": depth_and_time(0.20, 15),
    "-20% and not healed in 5 weeks (hard -35%)": depth_and_time(0.20, 25),
    "-35% until doubled, then -20%": staged(0.35, trail(0.20), arm_double),
    "-35% until doubled, then -25%": staged(0.35, trail(0.25), arm_double),
    "-35% until doubled, then weekly SAR": staged(0.35, sar_weekly(0.02, 0.20), arm_double),
    "-35% until doubled, then daily SAR 0.01/0.10": staged(0.35, sar_daily(0.01, 0.10), arm_double),
    "-35% until blow-off (10x/12m or 5x/6m), then -20%": staged(0.35, trail(0.20), arm_blowoff),
    "-35% until doubled or blow-off, then -20%": staged(0.35, trail(0.20), arm_either),
    "ratchet 35/30/25/20 at 1x/1.5x/2x/3x": ratchet([(1.0, 0.35), (1.5, 0.30), (2.0, 0.25), (3.0, 0.20)]),
    "ratchet 35/35/25/20 at 1x/1.5x/2x/3x": ratchet([(1.0, 0.35), (1.5, 0.35), (2.0, 0.25), (3.0, 0.20)]),
    "ratchet 35/25/20 at 1x/2x/3x": ratchet([(1.0, 0.35), (2.0, 0.25), (3.0, 0.20)]),
    "ratchet 35/25 at 1x/2x": ratchet([(1.0, 0.35), (2.0, 0.25)]),
    "ratchet 35/30/25 at 1x/2x/3x": ratchet([(1.0, 0.35), (2.0, 0.30), (3.0, 0.25)]),
    "ratchet 35/25/20, 2 closes to confirm": ratchet_plus(LV, confirm=2),
    "ratchet 35/25/20 + below 50-day avg": ratchet_plus(LV, need_trend_break=True),
    "ratchet 35/25/20 + shock cluster -> -20%": ratchet_plus(LV, cluster_stop=0.20),
    "ratchet 35/25/20 + shock cluster -> -15%": ratchet_plus(LV, cluster_stop=0.15),
    "ratchet 30/25/20 + below 50-day avg": ratchet_plus([(1.0, 0.30), (2.0, 0.25), (3.0, 0.20)], need_trend_break=True),
    "ratchet 25/20/20 + below 50-day avg": ratchet_plus([(1.0, 0.25), (2.0, 0.20), (3.0, 0.20)], need_trend_break=True),
    "ratchet 35/25/20 + below 50-day avg + shock cluster -> -20%": ratchet_plus(LV, cluster_stop=0.20, need_trend_break=True),
    "ratchet 35/20/15 + below 50-day avg": ratchet_plus([(1.0, 0.35), (2.0, 0.20), (3.0, 0.15)], need_trend_break=True),
    "ratchet 35/25/20 + below 50-day avg, 2 closes": ratchet_plus(LV, need_trend_break=True, confirm=2),
    "-35% + shock cluster -> -20% (TCB BREAKING logic)": ratchet_plus([(1.0, 0.35)], cluster_stop=0.20),
    "-30% + shock cluster -> -20% (TCB as built)": ratchet_plus([(1.0, 0.30)], cluster_stop=0.20),
}


SHOCK_SIGMA, SHOCK_ABS = 3.0, -0.08            # same constants as tape_circuit_breaker.py
SP_VOL_WIN, SP_DD_SIGMA, SP_DAY_SIGMA, PEAK_WINDOW = 60, -4.0, -2.0, 250
BRK_N, BRK_WIN, BRK_LATCH = 3, 10, 5


def idio_cluster(idx, v_full, sp):
    """BREAKING, frame-derived: idiosyncratic shock cluster live on each day (latched)."""
    close = pd.Series(v_full, index=idx)
    rets = close.pct_change()
    sigma = rets.rolling(120, min_periods=30).std().shift(1)
    thr = (-SHOCK_SIGMA * sigma).clip(lower=SHOCK_ABS).fillna(SHOCK_ABS)
    shocks = (rets <= thr).fillna(False)
    spr = sp.pct_change()
    vol = spr.rolling(SP_VOL_WIN).std()
    dd = sp / sp.rolling(PEAK_WINDOW, min_periods=20).max() - 1
    worst = lambda x: pd.concat([x, x.shift(1)], axis=1).min(axis=1)   # noqa: E731
    day_sig = worst(spr / vol).reindex(idx, method="ffill")
    dd_sig = worst(dd / vol).reindex(idx, method="ffill")
    macro = ((dd_sig <= SP_DD_SIGMA) | (day_sig <= SP_DAY_SIGMA)).fillna(False)
    idio = shocks & ~macro
    armed = idio.rolling(BRK_WIN).sum() >= BRK_N
    return armed.rolling(BRK_LATCH, min_periods=1).max().astype(bool).values, shocks.values


def context(idx, v_full, t0, sp):
    a = lib.base_arrays(v_full)
    cl, _ = idio_cluster(idx, v_full, sp)
    ma50 = pd.Series(v_full).rolling(50, min_periods=50).mean().values
    sl = slice(t0, t0 + HORIZON + 1)
    return dict(pre=v_full[max(0, t0 - 300):t0], r252=a["r252"][sl], r126=a["r126"][sl], cluster=cl[sl],
                below_ma50=(v_full < ma50)[sl])


def run_rules(idx, v_full, t0, sp):
    v = v_full[t0:t0 + HORIZON + 1]
    ctx = context(idx, v_full, t0, sp)
    return {name: fn(v, ctx) for name, fn in RULES.items()}


def main():
    S, meta = lib.load()
    today = max(idx[-1] for idx, _ in S.values())
    Es = A.build(S, meta, strict=True, gates=[G4])
    cand = Es[(Es.gate == G4) & (Es.gate_date <= today - A.years(A.COHORT_Y[G4]))]
    done = cand[cand.status != "open"].copy()
    done["real"] = (done.up >= 2) & (done.dd >= done.fall_rule)
    sp = pd.Series(S["^GSPC"][1], index=S["^GSPC"][0])
    rows = []
    for r in done.itertuples():
        idx_t, v_full = S[r.ticker]
        v = v_full[r.t0:r.t0 + HORIZON + 1]
        exits = run_rules(idx_t, v_full, r.t0, sp)
        pk = r.pk - r.t0
        for name, i in exits.items():
            j = len(v) - 1 if i is None else i
            rows.append(dict(ticker=r.ticker, rule=name, real=r.real, cyc=r.cls in lib.CYCLICAL, exit_vs_brand=v[j] / v[0],
                             exit_vs_peak=v[j] / v_full[r.pk], before_peak=j < pk, weeks_held=j / 5,
                             missed=v_full[r.pk] / v[j] if j < pk else 1.0, no_exit=i is None))
    X = pd.DataFrame(rows)
    X.to_csv(OUT / "breaker_exits.csv", index=False)

    L = []
    say = lambda s="": (L.append(s), print(s, flush=True))   # noqa: E731
    n_real, n_fizz = int(done.real.sum()), int((done.up < 2).sum())
    say(f"# Circuit-breaker study — {len(done)} candidates ({G4}); {n_real} real parabolas, {n_fizz} fizzled")
    say("Run from the brand day on closes only. 'Knocked out early' = exited before the real peak.")
    say("'Kept' = exit price as % of the peak price. Fizzled column = exit price ÷ brand price.")
    say("")
    say("| rule | real: knocked out early | real: kept of peak (median) | real: kept (lower quartile) | real: exit ÷ brand (median) | fizzled: exit ÷ brand (median) | all: exit ÷ brand (mean) |")
    say("|---|---|---|---|---|---|---|")
    summ = {}
    for name in RULES:
        x = X[X.rule == name]
        re_, fz = x[x.real], x[~x.real]
        summ[name] = dict(early=float(re_.before_peak.mean()), kept=float(re_.exit_vs_peak.median()),
                          kept_q1=float(re_.exit_vs_peak.quantile(.25)), real_vs_brand=float(re_.exit_vs_brand.median()),
                          fizz_vs_brand=float(fz.exit_vs_brand.median()), all_mean=float(x.exit_vs_brand.mean()),
                          all_median=float(x.exit_vs_brand.median()))
        s_ = summ[name]
        say(f"| {name} | {s_['early']:.0%} | {s_['kept']:.0%} | {s_['kept_q1']:.0%} | ×{s_['real_vs_brand']:.2f} | "
            f"×{s_['fizz_vs_brand']:.2f} | ×{s_['all_mean']:.2f} |")
    cyc_t = set(done[done.real & done.cls.isin(lib.CYCLICAL)].ticker + done[done.real & done.cls.isin(lib.CYCLICAL)].gate_date.astype(str))
    X["key"] = X.ticker
    say("\nCyclical real parabolas only (n=%d): kept of peak (median) / knocked out early" % int((done.real & done.cls.isin(lib.CYCLICAL)).sum()))
    cyc_names = set(done[done.real & done.cls.isin(lib.CYCLICAL)].ticker)
    for name in RULES:
        x = X[(X.rule == name) & X.real & X.ticker.isin(cyc_names) & X.cyc]
        say(f"- {name}: {x.exit_vs_peak.median():.0%} / {x.before_peak.mean():.0%}")
    perfect = done[done.real].up.median()
    say(f"\nReference: selling at the exact peak = ×{perfect:.2f} the brand price (median real parabola); "
        f"fizzled candidates peaked at a median ×{done[done.up < 2].up.median():.2f}.")

    # SK Hynix, same rules, raw closes from the brand day
    H = pd.read_csv(lib.DATA / "hynix_raw.csv", index_col=0, parse_dates=True)
    hc = H["Close"]
    adj_idx, adj_v = S[A.HYNIX]
    hrow = Es[(Es.ticker == A.HYNIX) & (Es.gate_year >= 2025)].iloc[0]
    t0 = int(hrow.t0)
    ex = run_rules(adj_idx, adj_v, t0, sp)
    peak_raw = float(hc.max())
    px0 = float(hc.loc[hrow.gate_date])
    say(f"\n## SK Hynix under each rule (brand {hrow.gate_date.date()} at ₩{px0:,.0f}; peak ₩{peak_raw:,.0f})")
    say("| rule | exit date | exit price | % of peak kept | vs brand |")
    say("|---|---|---|---|---|")
    hres = {}
    for name, i in ex.items():
        if i is None:
            say(f"| {name} | still in | — | — | — |")
            continue
        d = adj_idx[t0 + i]
        px = float(hc.loc[d])
        hres[name] = dict(date=str(d.date()), px=px, kept=px / peak_raw)
        say(f"| {name} | {d.date()} | ₩{px / 1e6:.2f}M | {px / peak_raw:.0%} | ×{px / px0:.2f} |")
    (OUT / "breaker_summary.md").write_text("\n".join(L) + "\n")
    (OUT / "breaker_summary.json").write_text(json.dumps(dict(rules=summ, hynix=hres), indent=1))


if __name__ == "__main__":
    main()
