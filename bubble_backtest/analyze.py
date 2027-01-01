#!/usr/bin/env python3
"""Stage 2 — 80% prediction ranges for parabolic runs, and what they said for SK Hynix.

Reads the committed price snapshot (data/prices.npz); no network. Writes results/.

Method
  gate       first day a run has multiplied K-fold in 12 months while at a 3-year high
  targets    final peak / gate price, weeks gate->peak, trough / peak, trough / gate price
  ranges     quantile regression on point-in-time features (volatility; last-month speed for
             timing), then a conformal adjustment from leave-one-year-out residuals so that the
             10-90 band covers ~80% of held-out cases
  samples    cohort rules, no selection on outcome: a gate counts on the peak side only once it
             is old enough for ~95% of such gates to have resolved; a peak counts on the trough
             side only once its 5-year trough window has closed (or the stock is delisted)
  ex-ante    every SK Hynix range is fitted on the data cut at the gate day: all series are
             truncated there before any episode, cohort or quantile is computed
"""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

import lib

warnings.filterwarnings("ignore")
OUT = lib.HERE / "results"
OUT.mkdir(exist_ok=True)
HYNIX = "000660.KS"
MAIN = ["12m>=3x", "12m>=5x", "12m>=10x"]
COHORT_Y = {"12m>=3x": 5.0, "12m>=5x": 4.0, "12m>=10x": 3.0,   # ~95th pct of gate->burst time
            "6m>=3x": 4.0, "6m>=3.5x": 4.0, "6m>=4x": 3.0, "6m>=5x": 3.0}
SIX = ["6m>=3x", "6m>=3.5x", "6m>=4x", "6m>=5x"]   # speed over the last six months
TROUGH_Y = 5.0
QS = (0.10, 0.25, 0.50, 0.75, 0.90)
MAX_VOL = 2.0     # >200% annualised vol = penny stock / bad data: excluded everywhere
L = []            # summary lines


def say(s=""):
    L.append(s)
    print(s, flush=True)


def years(y):
    return pd.Timedelta(days=round(365.25 * y))


def fq(x, f="{:.2f}"):
    return " / ".join(f.format(v) for v in lib.wq(x, QS))


# ------------------------------------------------------------------ samples
def peak_side(E, g, cutoff):
    """Gates old enough to have resolved; still-open ones kept at their running max."""
    return E[(E.gate == g) & (E.gate_date <= cutoff - years(COHORT_Y[g]))]


def trough_side(E, g, cutoff):
    a = E[(E.gate == g) & (E.status != "open")]
    done = (a.peak_date <= cutoff - years(TROUGH_Y)) | (a.dead & (a.last_date < cutoff))
    return a[done]


# ------------------------------------------------------------------ model
def qr_fit(df, y, feats, q):
    X = sm.add_constant(df[feats], has_constant="add")
    try:
        return sm.QuantReg(df[y], X).fit(q=q, max_iter=5000).params.values
    except Exception:  # noqa: BLE001
        b = np.zeros(len(feats) + 1)
        b[0] = df[y].quantile(q)
        return b


def qr_predict(df, y, feats, x0):
    x = np.r_[1.0, [x0[f] for f in feats]]
    return [float(qr_fit(df, y, feats, q) @ x) for q in QS]


def loyo(df, y, feats, group):
    """Leave-one-year-out 10-90 band: coverage, and the conformal widening for 80%."""
    lo = np.full(len(df), np.nan)
    hi = np.full(len(df), np.nan)
    gs = df[group].values
    for g in np.unique(gs):
        tr, te = df[gs != g], df[gs == g]
        if len(tr) < 30:
            continue
        X = sm.add_constant(te[feats], has_constant="add").values if feats else np.ones((len(te), 1))
        lo[gs == g] = X @ qr_fit(tr, y, feats, 0.10)
        hi[gs == g] = X @ qr_fit(tr, y, feats, 0.90)
    m = ~np.isnan(lo)
    yv = df[y].values[m]
    cover = float(np.mean((yv >= lo[m] - 1e-9) & (yv <= hi[m] + 1e-9)))
    score = np.maximum(lo[m] - yv, yv - hi[m])
    n = m.sum()
    qhat = float(np.quantile(score, min(1.0, 0.80 * (1 + 1 / n))))
    cover_adj = float(np.mean(score <= qhat + 1e-9))
    return dict(n=int(n), cover_raw=cover, qhat=qhat, cover=cover_adj,
                width=float(np.mean(hi[m] - lo[m]) + 2 * qhat))


TARGETS = {   # name: (column, features, cv group, side)
    "up": ("y_up", ["vol250"], "gate_year", "peak"),
    "weeks": ("y_wk", ["vol250", "ln_r21"], "gate_year", "peak"),
    "trough_vs_peak": ("y_tp", ["vol250"], "peak_year", "trough"),
    "trough_vs_gate": ("y_tg", ["vol250"], "gate_year", "trough"),
}


def ranges_for(E, g, cutoff, x0):
    """80% ranges for one gate, fitted on what was knowable at `cutoff`, at features x0."""
    out = {}
    for name, (y, feats, grp, side) in TARGETS.items():
        df = (peak_side if side == "peak" else trough_side)(E, g, cutoff).dropna(subset=feats + [y])
        pred = qr_predict(df, y, feats, x0)
        cv = loyo(df, y, feats, grp)
        unc = lib.wq(df[y], QS)
        lo, hi = pred[0] - cv["qhat"], pred[4] + cv["qhat"]
        if name == "up":
            lo = max(lo, 0.0)
            conv = np.exp
        elif name == "weeks":
            lo = max(lo, 0.0)
            conv = lambda z: np.expm1(z) / 5.0   # noqa: E731
        else:
            conv = np.exp
        x = np.r_[1.0, [x0[f] for f in feats]]
        one = {f"p{int(q * 100)}": float(conv(qr_fit(df, y, feats, q) @ x)) for q in (0.8, 0.9)}
        out[name] = dict(n=cv["n"], q=[float(conv(v)) for v in pred], one_sided=one,
                         lo80=float(conv(lo)), hi80=float(conv(hi)),
                         uncond=[float(conv(v)) for v in unc],
                         loyo_cover=cv["cover"], loyo_cover_raw=cv["cover_raw"], qhat=cv["qhat"])
    return out


# ------------------------------------------------------------------ pieces
def forward(S, t, t0, h, dead):
    v = S[t][1]
    j = t0 + h
    if j < len(v):
        return v[j] / v[t0]
    return v[-1] / v[t0] if dead else np.nan


def cone(S, E, g, cutoff, weeks=60, sub=None):
    a = E[(E.gate == g) & (E.gate_date <= cutoff - pd.Timedelta(weeks=weeks + 1))]
    if sub is not None:
        a = a[sub(a)]
    rows = []
    for w in range(weeks + 1):
        x = np.array([forward(S, r.ticker, r.t0, 5 * w, r.dead) for r in a.itertuples()])
        x = x[~np.isnan(x)]
        rows.append([w, len(x)] + [float(np.quantile(x, q)) for q in QS] + [float(np.mean(x < 1))])
    return pd.DataFrame(rows, columns=["week", "n", "p10", "p25", "p50", "p75", "p90", "p_below_gate"])


def exit_rules(v, t0, dead, horizon=756):
    seg = v[t0:min(len(v), t0 + horizon + 1)]
    full = (len(seg) == horizon + 1) or dead
    p0 = seg[0]
    rm = np.maximum.accumulate(seg)
    o = {"sell at gate": 1.0}
    for w in (4, 6, 13, 26, 52, 104):
        j = 5 * w
        o[f"hold {w}w"] = seg[j] / p0 if j < len(seg) else (seg[-1] / p0 if dead else np.nan)
    for X in (20, 30):
        hit = np.flatnonzero(seg <= (1 - X / 100) * rm)
        o[f"trail -{X}%"] = seg[hit[0]] / p0 if len(hit) else (seg[-1] / p0 if full else np.nan)
        o[f"trail -{X}% at final top"] = float(hit[0] >= int(np.argmax(seg))) if len(hit) else np.nan
    return o


def ladder(v, t0, levels, stop=0.20, horizon=756, dead=False):
    """Sell a third at each level (× gate price); whatever is left goes at a trailing stop."""
    seg = v[t0:min(len(v), t0 + horizon + 1)]
    p0, rm, left, got = seg[0], seg[0], list(levels), []
    for px in seg[1:]:
        rm = max(rm, px)
        while left and px >= left[0] * p0:
            got.append(left.pop(0))
        if px <= (1 - stop) * rm:
            got += [px / p0] * len(left)
            left = []
            break
    if left:
        if len(seg) < horizon + 1 and not dead:
            return np.nan
        got += [seg[-1] / p0] * len(left)
    return float(np.mean(got))


def zigzag(v, down=0.40, up=1.0):
    piv, mode, hi, lo = [], "up", 0, 0
    for i in range(1, len(v)):
        if mode == "up":
            if v[i] > v[hi]:
                hi = i
            elif v[i] <= v[hi] * (1 - down):
                piv.append(("peak", hi))
                mode, lo = "down", i
        else:
            if v[i] < v[lo]:
                lo = i
            elif v[i] >= v[lo] * (1 + up):
                piv.append(("trough", lo))
                mode, hi = "up", i
    return piv


def build(S, meta):
    E = lib.extract(S, meta)
    E = E[(E.vol250 <= MAX_VOL) | E.vol250.isna()].copy()
    E["y_up"] = np.log(E.up)
    E["y_wk"] = np.log1p(E.bars_to_peak)
    E["y_tp"] = np.log((1 - E.dd).clip(lower=1e-3))
    E["y_tg"] = np.log(E.trough_vs_gate.clip(lower=1e-3))
    return E


def as_of(S, day):
    """The world as it looked at the close of `day`: every series cut there."""
    out = {}
    for t, (idx, v) in S.items():
        k = int(np.searchsorted(idx.values, np.datetime64(day), side="right"))
        if k >= 320:
            out[t] = (idx[:k], v[:k])
    return out


def main():
    S, meta = lib.load()
    E = build(S, meta)
    today = max(idx[-1] for idx, _ in S.values())
    H = pd.read_csv(lib.DATA / "hynix_raw.csv", index_col=0, parse_dates=True)
    hc = H["Close"]
    peak_raw, peak_day = float(hc.max()), hc.idxmax()
    low_raw, low_day = float(hc.loc[peak_day:].min()), hc.loc[peak_day:].idxmin()
    last_raw, last_day = float(hc.iloc[-1]), hc.index[-1]
    res = dict(data_through=str(today.date()), series=len(S),
               hynix=dict(peak=peak_raw, peak_day=str(peak_day.date()), low=low_raw,
                          low_day=str(low_day.date()), last=last_raw, last_day=str(last_day.date())))

    say(f"# Parabolic-run study — data through {today.date()}, {len(S)} series "
        f"({int((meta.cls == 'delisted').sum())} delisted fetched)")
    say("All ranges are 10th-90th percentile (80%) unless stated; quantile lists are p10 / p25 / p50 / p75 / p90.")
    say(f"SK Hynix (raw closes): peak ₩{peak_raw:,.0f} on {peak_day.date()}, low since ₩{low_raw:,.0f} on "
        f"{low_day.date()} ({low_raw / peak_raw - 1:+.1%}), last ₩{last_raw:,.0f} on {last_day.date()} "
        f"({last_raw / peak_raw - 1:+.1%}).")

    # ---------------------------------------------------------------- 1. gates, all assets
    say("\n## 1. What happens after each gate (all assets, unconditional)")
    say("| gate | n | peak ÷ gate price | weeks to peak | trough ÷ peak | trough ÷ gate price | P(trough < gate px) | P(≥ -50% from peak) |")
    say("|---|---|---|---|---|---|---|---|")
    res["gates"] = {}
    for g in MAIN + ["px>=3x200d", "12m>=20x"]:
        if g not in COHORT_Y:
            COHORT_Y[g] = 3.0
        a, b = peak_side(E, g, today), trough_side(E, g, today)
        res["gates"][g] = dict(n_peak=len(a), n_trough=len(b), up=lib.wq(a.up, QS),
                               weeks=lib.wq(a.bars_to_peak / 5, QS), trough_vs_peak=lib.wq(1 - b.dd, QS),
                               trough_vs_gate=lib.wq(b.trough_vs_gate, QS),
                               p_trough_below_gate=float((b.trough_vs_gate < 1).mean()),
                               p_dd50=float((b.dd >= 0.5).mean()))
        say(f"| {g} | {len(a)}/{len(b)} | {fq(a.up)} | {fq(a.bars_to_peak / 5, '{:.1f}')} | {fq(1 - b.dd)} | "
            f"{fq(b.trough_vs_gate)} | {(b.trough_vs_gate < 1).mean():.0%} | {(b.dd >= 0.5).mean():.0%} |")

    # ---------------------------------------------------------------- 2. Hynix, ex-ante
    say("\n## 2. SK Hynix — what the ranges said on each gate day (fitted only on outcomes known that day)")
    res["hynix_gates"] = {}
    for g in MAIN:
        h = E[(E.ticker == HYNIX) & (E.gate == g) & (E.gate_year >= 2025)].iloc[0]
        gd = h.gate_date
        px = float(hc.loc[gd])
        S_gd = as_of(S, gd)
        E_gd = build(S_gd, meta)
        r = ranges_for(E_gd, g, gd, h)
        r_now = ranges_for(E, g, today, h)
        act_up = peak_raw / px
        act_wk = h.bars_to_peak / 5
        u, w, tp, tg = r["up"], r["weeks"], r["trough_vs_peak"], r["trough_vs_gate"]
        say(f"\n### Gate {g}: {gd.date()} at ₩{px:,.0f}  (250-day vol {h.vol250:.0%}, last month {np.exp(h.ln_r21) - 1:+.0%})")
        say(f"- Peak level: 80% range ×{u['lo80']:.2f}–×{u['hi80']:.2f} → ₩{px * u['lo80'] / 1e6:.2f}M–₩{px * u['hi80'] / 1e6:.2f}M; "
            f"median ×{u['q'][2]:.2f} = ₩{px * u['q'][2] / 1e6:.2f}M; middle half ₩{px * u['q'][1] / 1e6:.2f}M–₩{px * u['q'][3] / 1e6:.2f}M. "
            f"ACTUAL ₩{peak_raw / 1e6:.2f}M (×{act_up:.2f}). [n={u['n']}, held-out coverage {u['loyo_cover']:.0%}]")
        say(f"- Time to peak: 80% range {w['lo80']:.1f}–{w['hi80']:.1f} weeks; median {w['q'][2]:.1f}; middle half "
            f"{w['q'][1]:.1f}–{w['q'][3]:.1f}. ACTUAL {act_wk:.1f} weeks. [n={w['n']}, held-out coverage {w['loyo_cover']:.0%}]")
        say(f"- Fall, as share of the peak: 80% range {tp['lo80']:.0%}–{tp['hi80']:.0%} of peak (i.e. {tp['hi80'] - 1:+.0%} to {tp['lo80'] - 1:+.0%}); "
            f"median {tp['q'][2]:.0%} ({tp['q'][2] - 1:+.0%}). With the actual peak: ₩{peak_raw * tp['lo80'] / 1e6:.2f}M–₩{peak_raw * tp['hi80'] / 1e6:.2f}M, "
            f"median ₩{peak_raw * tp['q'][2] / 1e6:.2f}M. ACTUAL low so far ₩{low_raw / 1e6:.2f}M ({low_raw / peak_raw:.0%}). "
            f"[n={tp['n']}, held-out coverage {tp['loyo_cover']:.0%}]")
        say(f"- Trough vs the gate price (peak unknown): 80% range {tg['lo80']:.0%}–{tg['hi80']:.0%} of gate → "
            f"₩{px * tg['lo80'] / 1e6:.2f}M–₩{px * tg['hi80'] / 1e6:.2f}M; median ₩{px * tg['q'][2] / 1e6:.2f}M; "
            f"75% odds below ₩{px * tg['q'][3] / 1e6:.2f}M. ACTUAL low so far {low_raw / px:.0%} of gate. [n={tg['n']}]")
        say(f"- One-sided: 80% of peaks were in within {w['one_sided']['p80']:.0f} weeks and below ×{u['one_sided']['p80']:.2f} "
            f"(₩{px * u['one_sided']['p80'] / 1e6:.2f}M); 90% of troughs ended below {tp['one_sided']['p90']:.0%} of the peak "
            f"(with the actual peak: below ₩{peak_raw * tp['one_sided']['p90'] / 1e6:.2f}M).")
        say(f"- Same ranges refitted with everything known today: peak ×{r_now['up']['lo80']:.2f}–×{r_now['up']['hi80']:.2f} "
            f"(median ×{r_now['up']['q'][2]:.2f}); weeks {r_now['weeks']['lo80']:.1f}–{r_now['weeks']['hi80']:.1f} "
            f"(median {r_now['weeks']['q'][2]:.1f}); trough {r_now['trough_vs_peak']['lo80']:.0%}–{r_now['trough_vs_peak']['hi80']:.0%} "
            f"of peak (median {r_now['trough_vs_peak']['q'][2]:.0%}).")
        res["hynix_gates"][g] = dict(date=str(gd.date()), px=px, vol250=float(h.vol250), actual_up=act_up,
                                     actual_weeks=float(act_wk), ex_ante=r, refit_today=r_now)

    # ---------------------------------------------------------------- 3. forward cone (10x gate)
    g10 = "12m>=10x"
    h10 = E[(E.ticker == HYNIX) & (E.gate == g10) & (E.gate_year >= 2025)].iloc[0]
    gd10, px10 = h10.gate_date, float(hc.loc[h10.gate_date])
    S10 = as_of(S, gd10)
    E10 = build(S10, meta)
    c = cone(S10, E10, g10, gd10)
    cl = cone(S10, E10, g10, gd10, sub=lambda d: d.vol250 <= 0.8)
    path = hc.loc[gd10:]
    c["hynix"] = [float(path.iloc[5 * w] / px10) if 5 * w < len(path) else np.nan for w in c.week]
    c["lowvol_p10"], c["lowvol_p50"], c["lowvol_p90"], c["lowvol_n"] = cl.p10, cl.p50, cl.p90, cl.n
    c.round(4).to_csv(OUT / "cone_10x.csv", index=False)
    inside = c.dropna(subset=["hynix"])
    share_in = float(((inside.hynix >= inside.p10) & (inside.hynix <= inside.p90)).mean())
    say(f"\n## 3. Week-by-week 80% cone after the 10x gate (n={int(c.n.iloc[0])} earlier gates), price ÷ gate price")
    say("| week | p10 | p50 | p90 | P(below gate px) | Hynix |")
    say("|---|---|---|---|---|---|")
    for w in (2, 4, 6, 8, 13, 17, 21, 26, 33, 39, 52, 60):
        r = c.iloc[w]
        hy = f"{r.hynix:.2f}" if np.isfinite(r.hynix) else "—"
        say(f"| {w} | {r.p10:.2f} | {r.p50:.2f} | {r.p90:.2f} | {r.p_below_gate:.0%} | {hy} |")
    say(f"Hynix sat inside the 80% cone in {share_in:.0%} of the {len(inside)} weeks observed so far.")
    res["cone"] = dict(n=int(c.n.iloc[0]), hynix_share_inside=share_in)

    # ---------------------------------------------------------------- 4. exit rules (10x gate)
    a = E10[(E10.gate == g10) & (E10.gate_date <= gd10 - years(3))]
    R = pd.DataFrame([exit_rules(S10[r.ticker][1], r.t0, r.dead) for r in a.itertuples()])
    hv = path.values
    hr = {"sell at gate": px10}
    for w in (4, 6, 13, 26):
        if 5 * w < len(hv):
            hr[f"hold {w}w"] = float(hv[5 * w])
    rm = np.maximum.accumulate(hv)
    for X in (20, 30):
        hit = np.flatnonzero(hv <= (1 - X / 100) * rm)
        if len(hit):
            hr[f"trail -{X}%"] = float(hv[hit[0]])
            hr[f"trail -{X}% date"] = str(path.index[hit[0]].date())
    say(f"\n## 4. Exit rules after the 10x gate — exit price ÷ gate price across {len(a)} earlier cases")
    say("| rule | p10 | p50 | p90 | mean | share > gate px | Hynix actual |")
    say("|---|---|---|---|---|---|---|")
    res["rules"] = {}
    for col in ["sell at gate", "hold 4w", "hold 6w", "hold 13w", "hold 26w", "hold 52w", "hold 104w",
                "trail -20%", "trail -30%"]:
        x = R[col].dropna()
        hy = f"₩{hr[col] / 1e6:.2f}M ({hr[col] / px10:.2f}×)" if col in hr else "—"
        if col.startswith("trail") and col in hr:
            hy += f" on {hr[col + ' date']}"
        say(f"| {col} | {x.quantile(.1):.2f} | {x.median():.2f} | {x.quantile(.9):.2f} | {x.mean():.2f} | {(x > 1).mean():.0%} | {hy} |")
        res["rules"][col] = dict(p10=float(x.quantile(.1)), p50=float(x.median()), p90=float(x.quantile(.9)),
                                 mean=float(x.mean()), hynix=hr.get(col))
    # quantile ladder: thirds at the 25th/50th/75th percentile of the peak range, rest at a -20% trail.
    # Levels for each case come from the other years only (no peeking).
    coh = peak_side(E10, g10, gd10)
    lad = []
    for r in a.itertuples():
        oth = coh[coh.gate_year != r.gate_year].up
        lad.append(ladder(S10[r.ticker][1], r.t0, [oth.quantile(q) for q in (0.25, 0.5, 0.75)], dead=r.dead))
    lad = pd.Series(lad).dropna()
    hq = res["hynix_gates"][g10]["ex_ante"]["up"]["q"]
    h_lad = ladder(hv, 0, [hq[1], hq[2], hq[3]])
    say(f"| thirds at p25/p50/p75 of the peak range, rest trail -20% | {lad.quantile(.1):.2f} | {lad.median():.2f} | "
        f"{lad.quantile(.9):.2f} | {lad.mean():.2f} | {(lad > 1).mean():.0%} | ₩{h_lad * px10 / 1e6:.2f}M ({h_lad:.2f}×) |")
    res["rules"]["ladder"] = dict(p10=float(lad.quantile(.1)), p50=float(lad.median()), p90=float(lad.quantile(.9)),
                                  mean=float(lad.mean()), hynix=h_lad * px10,
                                  hynix_levels=[hq[1] * px10, hq[2] * px10, hq[3] * px10])
    say(f"Hynix ladder levels set on the gate day: ₩{hq[1] * px10 / 1e6:.2f}M / ₩{hq[2] * px10 / 1e6:.2f}M / ₩{hq[3] * px10 / 1e6:.2f}M "
        f"(first closes above: {', '.join(str(path.index[np.argmax(hv >= k * px10)].date()) if (hv >= k * px10).any() else 'never' for k in hq[1:4])}).")
    for X in (20, 30):
        say(f"A -{X}% trailing stop fired at the final top (not a shake-out) in {R[f'trail -{X}% at final top'].mean():.0%} of cases.")
    say(f"Hynix today ₩{last_raw / 1e6:.2f}M = {last_raw / px10:.2f}× the 10x-gate price.")

    # ---------------------------------------------------------------- 5. where now
    g3 = "12m>=3x"
    hpk = E[(E.ticker == HYNIX) & (E.gate == g3) & (E.gate_year >= 2025)].iloc[0]
    hbars = len(hc.loc[peak_day:last_day]) - 1
    lo_now, last_now = low_raw / peak_raw, last_raw / peak_raw
    rows = []
    for r in trough_side(E, g3, today).itertuples():
        v = S[r.ticker][1]
        if r.pk + hbars >= len(v) and not r.dead:
            continue
        seg = v[r.pk:min(len(v), r.pk + hbars + 1)]
        rows.append(dict(lo_h=seg.min() / v[r.pk], last_h=seg[-1] / v[r.pk], final=1 - r.dd, vol250=r.vol250,
                         cls=r.cls, months=r.bars_peak_to_trough / 21))
    D = pd.DataFrame(rows)
    D["ratio"] = D.final / D.lo_h
    near = D[(D.lo_h >= lo_now - 0.10) & (D.lo_h <= lo_now + 0.10)]
    lowv = near[near.vol250 <= 0.8]
    semi = near[near.cls.isin(["semis", "memory"])]
    say(f"\n## 5. From here: {hbars} trading days after the peak, low so far {lo_now:.0%} of peak")
    say(f"Past cases in the same state (low within ±10 points, 3x-gate sample): n={len(near)}")
    say("| sample | n | final trough ÷ low so far (p10/p25/p50/p75/p90) | P(low already in, within 10%) | P(final ≤ half the current low) | → ₩ range (p10–p90), median |")
    say("|---|---|---|---|---|---|")
    res["from_here"] = {}
    for nm, x in (("all", near), ("vol ≤ 80%", lowv), ("semis + memory", semi)):
        qv = lib.wq(x.ratio, QS)
        say(f"| {nm} | {len(x)} | {fq(x.ratio)} | {(x.ratio >= 0.9).mean():.0%} | {(x.ratio <= 0.5).mean():.0%} | "
            f"₩{low_raw * qv[0] / 1e6:.2f}M–₩{low_raw * qv[4] / 1e6:.2f}M, ₩{low_raw * qv[2] / 1e6:.2f}M |")
        res["from_here"][nm] = dict(n=len(x), q=qv, p_low_in=float((x.ratio >= 0.9).mean()),
                                    p_half=float((x.ratio <= 0.5).mean()), months=lib.wq(x.months, QS))
    say(f"Months from peak to final trough in these cases: {fq(near.months, '{:.0f}')}.")

    # ---------------------------------------------------------------- 6. memory cycles
    say("\n## 6. Memory's own cycles (zigzag: -40% confirms a peak, +100% confirms a trough)")
    legs, falls = [], []
    for t in (HYNIX, "MU"):
        idx, v = S[t]
        piv = zigzag(v)
        for k in range(1, len(piv)):
            (ta, ia), (tb, ib) = piv[k - 1], piv[k]
            if tb == "peak":
                legs.append(dict(t=t, start=idx[ia], end=idx[ib], mult=v[ib] / v[ia]))
            else:
                falls.append(dict(t=t, start=idx[ia], end=idx[ib], dd=1 - v[ib] / v[ia]))
    legs, falls = pd.DataFrame(legs), pd.DataFrame(falls)
    cur = legs[(legs.t == HYNIX)].iloc[-1]
    prior = legs[legs.end < "2025-01-01"]
    pf = falls[falls.end < "2025-01-01"]
    adj = float(H["Adj Close"].iloc[0] / H["Close"].iloc[0])
    idxh, vh = S[HYNIX]
    low22 = float(vh[idxh.get_loc(cur.start)] / adj)
    mq = lib.wq(prior.mult, QS)
    dq = lib.wq(pf.dd, QS)
    say(f"Prior up-legs (Hynix + Micron, n={len(prior)}): trough→peak multiple {fq(prior.mult, '{:.1f}')}; max {prior.mult.max():.1f}×.")
    say(f"Applied to Hynix's cycle low (₩{low22:,.0f}, {cur.start.date()}): 80% range ₩{low22 * mq[0] / 1e6:.2f}M–₩{low22 * mq[4] / 1e6:.2f}M, "
        f"median ₩{low22 * mq[2] / 1e6:.2f}M. Actual ₩{peak_raw / 1e6:.2f}M = {cur.mult:.0f}× the low.")
    say(f"Prior falls (n={len(pf)}): peak→trough {fq(pf.dd, '{:.0%}')} → from ₩{peak_raw / 1e6:.2f}M: "
        f"₩{peak_raw * (1 - dq[4]) / 1e6:.2f}M–₩{peak_raw * (1 - dq[0]) / 1e6:.2f}M, median ₩{peak_raw * (1 - dq[2]) / 1e6:.2f}M.")
    big = prior[prior.mult >= 7]
    say("Up-legs of 7× or more and what followed: " + "; ".join(
        f"{r.t} {r.end.date()} {r.mult:.1f}× → -{falls[(falls.t == r.t) & (falls.start == r.end)].dd.iloc[0]:.0%}"
        for r in big.itertuples() if len(falls[(falls.t == r.t) & (falls.start == r.end)])))
    res["memory"] = dict(n=len(prior), mult_q=mq, mult_max=float(prior.mult.max()), dd_q=dq, cycle_low=low22,
                         hynix_mult=float(cur.mult))

    # ---------------------------------------------------------------- 7. validation
    say("\n## 7. Validation")
    for g in MAIN:
        bits = []
        for name, (y, feats, grp, side) in TARGETS.items():
            df = (peak_side if side == "peak" else trough_side)(E, g, today).dropna(subset=feats + [y])
            cvu = loyo(df, y, [], grp)
            cvc = loyo(df, y, feats, grp)
            bits.append(f"{name}: plain {cvu['cover_raw']:.0%} (width {cvu['width'] - 2 * cvu['qhat']:.2f}) / "
                        f"conditioned {cvc['cover_raw']:.0%} (width {cvc['width'] - 2 * cvc['qhat']:.2f})")
        say(f"- {g} — leave-one-year-out coverage of the 10–90 band: " + "; ".join(bits))
    say("- Widths are in log units: 1.4 means the top of the range is 4× the bottom.")
    say("- Remaining upside is not explained by speed, extension or volatility (rank correlations within ±0.16); "
        "time-to-peak is partly explained by volatility and last-month speed (about -0.3 to -0.4).")
    cluster = E[(E.gate == g10) & (E.gate_date >= "2026-01-01") & (E.gate_date <= "2026-06-30")]
    say(f"- Not used for calibration: the {len(cluster)} assets that hit the 10x gate in H1 2026 (same event as Hynix).")
    say("- Bias: delisted names before 2003 are mostly missing (FMP history starts 2003 for many), so single-stock "
        "worst cases from the dot-com bust are under-represented.")

    # ---------------------------------------------------------------- 8. earlier brand (6-month gain)
    say("\n## 8. Branding it earlier: gain over the last six months (at a 3-year high)")
    say("| gate | n | peak ÷ gate price | weeks to peak | top already in (peak < +10%) | doubles again | P(trough < gate px) | SK Hynix: date, price → actual |")
    say("|---|---|---|---|---|---|---|---|")
    res["six_month"] = {}
    for g in SIX + ["12m>=5x", "12m>=10x"]:
        a, b = peak_side(E, g, today), trough_side(E, g, today)
        h = E[(E.ticker == HYNIX) & (E.gate == g) & (E.gate_year >= 2025)]
        hs = "—"
        if len(h):
            h = h.iloc[0]
            hs = f"{h.gate_date.date()}, ₩{float(hc.loc[h.gate_date]):,.0f} → ×{peak_raw / float(hc.loc[h.gate_date]):.2f} in {h.bars_to_peak / 5:.1f} weeks"
        res["six_month"][g] = dict(n=len(a), up=lib.wq(a.up, QS), weeks=lib.wq(a.bars_to_peak / 5, QS),
                                   p_top_in=float((a.up < 1.1).mean()), p_double=float((a.up >= 2).mean()),
                                   p_trough_below_gate=float((b.trough_vs_gate < 1).mean()))
        say(f"| {g} | {len(a)} | {fq(a.up)} | {fq(a.bars_to_peak / 5, '{:.1f}')} | {(a.up < 1.1).mean():.0%} | "
            f"{(a.up >= 2).mean():.0%} | {(b.trough_vs_gate < 1).mean():.0%} | {hs} |")
    res["hynix_six"] = {}
    for g in ("6m>=3x", "6m>=4x"):
        h = E[(E.ticker == HYNIX) & (E.gate == g) & (E.gate_year >= 2025)].iloc[0]
        gd = h.gate_date
        px = float(hc.loc[gd])
        E_gd = build(as_of(S, gd), meta)
        r = ranges_for(E_gd, g, gd, h)
        u, w, tp, tg = r["up"], r["weeks"], r["trough_vs_peak"], r["trough_vs_gate"]
        say(f"\n### SK Hynix at {g}: {gd.date()}, ₩{px:,.0f} (fitted on data cut that day)")
        say(f"- Peak level: 80% range ₩{px * u['lo80'] / 1e6:.2f}M–₩{px * u['hi80'] / 1e6:.2f}M (×{u['lo80']:.2f}–×{u['hi80']:.2f}); "
            f"median ₩{px * u['q'][2] / 1e6:.2f}M; middle half ₩{px * u['q'][1] / 1e6:.2f}M–₩{px * u['q'][3] / 1e6:.2f}M. "
            f"ACTUAL ₩{peak_raw / 1e6:.2f}M (×{peak_raw / px:.2f}). [n={u['n']}, held-out coverage {u['loyo_cover']:.0%}]")
        say(f"- Time to peak: 80% range {w['lo80']:.1f}–{w['hi80']:.1f} weeks; median {w['q'][2]:.1f}; middle half "
            f"{w['q'][1]:.1f}–{w['q'][3]:.1f}; 80% within {w['one_sided']['p80']:.0f}. ACTUAL {h.bars_to_peak / 5:.1f} weeks. [n={w['n']}]")
        say(f"- Trough vs the gate price: 80% range ₩{px * tg['lo80'] / 1e6:.2f}M–₩{px * tg['hi80'] / 1e6:.2f}M; median "
            f"₩{px * tg['q'][2] / 1e6:.2f}M. ACTUAL low so far ₩{low_raw / 1e6:.2f}M. [n={tg['n']}]")
        res["hynix_six"][g] = dict(date=str(gd.date()), px=px, ex_ante=r, actual_up=peak_raw / px,
                                   actual_weeks=float(h.bars_to_peak / 5))
    # conversion: after the take-off brand, how often does the run reach a blow-off gate before its peak
    g4 = "6m>=4x"
    a4 = peak_side(E, g4, today)
    for key, nm in (("r252", "10× in 12 months"), ("r126", "5× in six months")):
        thr = 10 if key == "r252" else 5
        rows = []
        for r in a4.itertuples():
            v = S[r.ticker][1]
            ar = lib.base_arrays(v)
            hit = np.flatnonzero(((ar[key] >= thr) & (v >= 0.95 * ar["hi3"]))[r.t0:r.pk + 1])
            rows.append((hit[0], v[r.t0 + hit[0]] / v[r.t0], r.pk - r.t0 - hit[0]) if len(hit) else (np.nan,) * 3)
        o = pd.DataFrame(rows, columns=["bars", "mult", "left"])
        hit = o.dropna()
        say(f"- After {g4}, {len(hit) / len(o):.0%} of {len(o)} runs went on to {nm} before peaking: median {hit.bars.median() / 5:.1f} weeks later, "
            f"at ×{hit.mult.median():.2f} the brand price, with a median {hit.left.median() / 5:.1f} weeks then left to the peak.")
        res["six_month"][f"conversion_{key}"] = dict(share=float(len(hit) / len(o)), weeks_later=float(hit.bars.median() / 5),
                                                    mult=float(hit.mult.median()), weeks_left=float(hit.left.median() / 5))
    sh = peak_side(E, "12m>=5x", today).copy()
    sh["share6"] = sh.ln_r126 / sh.ln_r252
    hi, lo_ = sh[sh.share6 >= 0.8], sh[sh.share6 < 0.8]
    say(f"- Share of the 12-month move earned in the last six months (tested at 12m>=5x): when it is 80% or more, the median time to peak is "
        f"{hi.bars_to_peak.median() / 5:.0f} weeks against {lo_.bars_to_peak.median() / 5:.0f}; remaining upside is the same "
        f"(median ×{hi.up.median():.2f} against ×{lo_.up.median():.2f}).")
    h4 = E[(E.ticker == HYNIX) & (E.gate == g4) & (E.gate_year >= 2025)].iloc[0]
    gd4, px4 = h4.gate_date, float(hc.loc[h4.gate_date])
    S4 = as_of(S, gd4)
    c4 = cone(S4, build(S4, meta), g4, gd4)
    p4 = hc.loc[gd4:]
    c4["hynix"] = [float(p4.iloc[5 * w] / px4) if 5 * w < len(p4) else np.nan for w in c4.week]
    c4.round(4).to_csv(OUT / "cone_6m4x.csv", index=False)
    in4 = c4.dropna(subset=["hynix"])
    say(f"- Week-by-week cone after {g4} (n={int(c4.n.iloc[0])}): Hynix inside the 80% band in "
        f"{((in4.hynix >= in4.p10) & (in4.hynix <= in4.p90)).mean():.0%} of {len(in4)} weeks (see cone_6m4x.csv).")

    E.drop(columns=["y_up", "y_wk", "y_tp", "y_tg"]).to_csv(OUT / "episodes.csv", index=False)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    (OUT / "summary.json").write_text(json.dumps(res, indent=1, default=float))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=130)
        ax.fill_between(c.week, c.p10 * px10 / 1e6, c.p90 * px10 / 1e6, color="#9db7d5", alpha=0.45, label="80% of past cases")
        ax.fill_between(c.week, c.p25 * px10 / 1e6, c.p75 * px10 / 1e6, color="#5f8fc4", alpha=0.45, label="middle half")
        ax.plot(c.week, c.p50 * px10 / 1e6, color="#1f4e8c", lw=1.5, label="median")
        ax.plot(c.week, c.hynix * px10 / 1e6, color="#c0392b", lw=2, label="SK Hynix actual")
        ax.axhline(px10 / 1e6, color="#666", lw=0.8, ls="--")
        ax.set_xlabel("weeks after the 10x-in-12-months gate (11 May 2026)")
        ax.set_ylabel("₩ million per share")
        ax.set_title("What past 10x-in-a-year runs did next, scaled to SK Hynix's gate price")
        ax.legend(frameon=False, fontsize=8)
        ax.grid(alpha=0.2)
        fig.tight_layout()
        fig.savefig(OUT / "cone_10x.png")
    except Exception as e:  # noqa: BLE001
        print(f"chart skipped: {e}")


if __name__ == "__main__":
    main()
