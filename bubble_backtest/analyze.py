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


def after_multiple(S, r, mult=2.0):
    """First close at `mult` × the brand price, and what the run did from that day."""
    v = S[r.ticker][1]
    hit = np.flatnonzero(v[r.t0:r.pk + 1] >= mult * v[r.t0])
    if not len(hit):
        return None
    t2 = r.t0 + int(hit[0])
    return dict(bars=int(hit[0]), t2=t2, up_after=float(v[r.pk] / v[t2]), bars_after=int(r.pk - t2),
                trough_after=float(v[r.tr] / v[t2]))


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


def build(S, meta, strict=False, gates=None):
    E = lib.extract(S, meta, gates=gates, strict=strict)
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
    E4 = build(S4, meta)
    c4 = cone(S4, E4, g4, gd4)
    p4 = hc.loc[gd4:]
    c4["hynix"] = [float(p4.iloc[5 * w] / px4) if 5 * w < len(p4) else np.nan for w in c4.week]
    c4.round(4).to_csv(OUT / "cone_6m4x.csv", index=False)
    in4 = c4.dropna(subset=["hynix"])
    say(f"- Week-by-week cone after {g4} (n={int(c4.n.iloc[0])}): Hynix inside the 80% band in "
        f"{((in4.hynix >= in4.p10) & (in4.hynix <= in4.p90)).mean():.0%} of {len(in4)} weeks (see cone_6m4x.csv).")

    # ---------------------------------------------------------------- 9. real ones only
    # "Parabolic" = at least doubled after the brand. This is known only afterwards, so the
    # class table describes real ones; the doubling day is the point where it becomes knowable.
    say(f"\n## 9. Real ones only: runs that at least doubled after the {g4} brand (data cut at {gd4.date()})")
    a9 = peak_side(E4, g4, gd4).copy()
    info = [after_multiple(S4, r) for r in a9.itertuples()]
    a9["wk_to_double"] = [i["bars"] / 5 if i else np.nan for i in info]
    d9, n9 = a9[a9.up >= 2], a9[a9.up < 2]
    t9 = trough_side(E4, g4, gd4)
    d9t, n9t = d9[d9.index.isin(t9.index)], n9[n9.index.isin(t9.index)]
    hy_up, hy_wk = peak_raw / px4, h4.bars_to_peak / 5
    uq, wq_, dq9 = lib.wq(d9.up, QS), lib.wq(d9.bars_to_peak / 5, QS), lib.wq(d9.wk_to_double, QS)
    say(f"{len(d9)} of {len(a9)} brands doubled ({len(d9) / len(a9):.0%}).")
    say("| | real ones (doubled) | the rest |")
    say("|---|---|---|")
    say(f"| n | {len(d9)} | {len(n9)} |")
    say(f"| peak ÷ brand price | {fq(d9.up)} | {fq(n9.up)} |")
    say(f"| weeks to peak | {fq(d9.bars_to_peak / 5, '{:.1f}')} | {fq(n9.bars_to_peak / 5, '{:.1f}')} |")
    say(f"| weeks to double | {fq(d9.wk_to_double, '{:.1f}')} | — |")
    say(f"| trough ÷ peak | {fq(1 - d9t.dd)} | {fq(1 - n9t.dd)} |")
    say(f"| trough ÷ brand price | {fq(d9t.trough_vs_gate)} | {fq(n9t.trough_vs_gate)} |")
    say(f"| later traded below the brand price | {(d9t.trough_vs_gate < 1).mean():.0%} | {(n9t.trough_vs_gate < 1).mean():.0%} |")
    say(f"SK Hynix as a real one (brand ₩{px4:,.0f}): peak 80% range ₩{px4 * uq[0] / 1e6:.2f}M–₩{px4 * uq[4] / 1e6:.2f}M, median "
        f"₩{px4 * uq[2] / 1e6:.2f}M, middle half ₩{px4 * uq[1] / 1e6:.2f}M–₩{px4 * uq[3] / 1e6:.2f}M; weeks to peak "
        f"{wq_[0]:.0f}–{wq_[4]:.0f}, median {wq_[2]:.0f}. ACTUAL ₩{peak_raw / 1e6:.2f}M (×{hy_up:.2f}, percentile "
        f"{(d9.up < hy_up).mean():.0%}) in {hy_wk:.1f} weeks (percentile {(d9.bars_to_peak / 5 < hy_wk).mean():.0%}).")
    ladder_odds = {x: float((a9.up >= 2).sum() / max(1, (a9.up >= x).sum())) for x in (1.0, 1.25, 1.5, 1.75)}
    say("Odds of doubling, updated as the run proves itself: " + "; ".join(
        f"once +{(x - 1):.0%} above the brand {v:.0%}" if x > 1 else f"on brand day {v:.0%}" for x, v in ladder_odds.items()) + ".")
    auc = np.nan
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.model_selection import GroupKFold
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        feats = ["vol250", "ln_r21", "ln_r63", "ln_r126", "ln_r252", "ln_ext200", "ln_off_lo2y"]
        X = a9[feats].fillna(a9[feats].median()).values
        yb = (a9.up >= 2).astype(int).values
        pr = np.full(len(a9), np.nan)
        for tr_i, te_i in GroupKFold(n_splits=5).split(X, yb, a9.gate_year.values):
            m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(X[tr_i], yb[tr_i])
            pr[te_i] = m.predict_proba(X[te_i])[:, 1]
        auc = float(roc_auc_score(yb, pr))
        say(f"Can price data pick the real ones on brand day? Out-of-sample AUC {auc:.2f} (0.50 = coin flip) from volatility, "
            f"1/3/6/12-month speed, extension and distance off the low.")
    except Exception as e:  # noqa: BLE001
        say(f"(classifier skipped: {e})")
    c9 = cone(S4, E4, g4, gd4, sub=lambda d: d.up >= 2)
    c9["hynix"] = c4["hynix"]
    c9.round(4).to_csv(OUT / "cone_6m4x_real_ones.csv", index=False)
    pk9 = int(c9.p50.idxmax())
    say(f"Cone of real ones (n={int(c9.n.iloc[0])}): the median now climbs to ×{c9.p50.max():.2f} the brand price by week {pk9}; "
        f"see cone_6m4x_real_ones.csv.")
    # the doubling day = the day a run is known to be a real one
    t2 = after_multiple(S, h4)
    d2 = S[HYNIX][0][t2["t2"]]
    px2 = float(hc.loc[d2])
    S5 = as_of(S, d2)
    E5 = build(S5, meta)
    a5 = peak_side(E5, g4, d2)
    a5 = a5[a5.up >= 2].copy()
    i5 = [after_multiple(S5, r) for r in a5.itertuples()]
    a5["up_after"], a5["wk_after"], a5["tr_after"] = [i["up_after"] for i in i5], [i["bars_after"] / 5 for i in i5], [i["trough_after"] for i in i5]
    a5t = a5[a5.index.isin(trough_side(E5, g4, d2).index)]
    ua, wa, ta = lib.wq(a5.up_after, QS), lib.wq(a5.wk_after, QS), lib.wq(a5t.tr_after, QS)
    hy_after, hy_wk_after = peak_raw / px2, t2["bars_after"] / 5
    say(f"\n### From the doubling day (no hindsight): SK Hynix doubled its brand price on {d2.date()} at ₩{px2:,.0f}")
    say(f"- Peak after that day (n={len(a5)}): ×{fq(a5.up_after)} → 80% range ₩{px2 * ua[0] / 1e6:.2f}M–₩{px2 * ua[4] / 1e6:.2f}M, "
        f"median ₩{px2 * ua[2] / 1e6:.2f}M, middle half ₩{px2 * ua[1] / 1e6:.2f}M–₩{px2 * ua[3] / 1e6:.2f}M. "
        f"ACTUAL ₩{peak_raw / 1e6:.2f}M (×{hy_after:.2f}, percentile {(a5.up_after < hy_after).mean():.0%}).")
    say(f"- Weeks from doubling to peak: {fq(a5.wk_after, '{:.1f}')}. ACTUAL {hy_wk_after:.1f} (percentile {(a5.wk_after < hy_wk_after).mean():.0%}).")
    say(f"- Trough vs the doubling-day price (n={len(a5t)}): {fq(a5t.tr_after)} → ₩{px2 * ta[0] / 1e6:.2f}M–₩{px2 * ta[4] / 1e6:.2f}M, "
        f"median ₩{px2 * ta[2] / 1e6:.2f}M; {(a5t.tr_after < 1).mean():.0%} later traded below the doubling-day price; "
        f"{(a5t.trough_vs_gate < 1).mean():.0%} below the original brand price. ACTUAL low so far ₩{low_raw / 1e6:.2f}M.")
    res["real_ones"] = dict(brand=g4, n=len(a9), n_doubled=len(d9), share=float(len(d9) / len(a9)), up=uq, weeks=wq_,
                            weeks_to_double=dq9, trough_vs_peak=lib.wq(1 - d9t.dd, QS),
                            trough_vs_brand=lib.wq(d9t.trough_vs_gate, QS),
                            p_below_brand=float((d9t.trough_vs_gate < 1).mean()), rest_up=lib.wq(n9.up, QS),
                            rest_weeks=lib.wq(n9.bars_to_peak / 5, QS), hynix_pct_up=float((d9.up < hy_up).mean()),
                            hynix_pct_weeks=float((d9.bars_to_peak / 5 < hy_wk).mean()), odds=ladder_odds, auc=auc,
                            doubling=dict(date=str(d2.date()), px=px2, n=len(a5), up_after=ua, weeks_after=wa,
                                          trough_after=ta, p_below_doubling_px=float((a5t.tr_after < 1).mean()),
                                          hynix_up_after=hy_after, hynix_weeks_after=float(hy_wk_after)))

    # ---------------------------------------------------------------- 10. real parabolas, strict shape
    # Candidate = the brand. Real parabola (known only afterwards) =
    #   (1) at least doubles from the brand price to its peak,
    #   (2) with no setback of 35% on the way (50% for cyclicals) and no six-month stall,
    #   (3) then falls at least 35% from the peak (50% for cyclicals).
    say(f"\n## 10. Real parabolas, strict shape rules ({g4} brand)")
    say(f"A run ends at the first fall of {lib.FALL:.0%} from its high ({lib.FALL_CYCLICAL:.0%} for cyclicals: "
        f"{', '.join(sorted(lib.CYCLICAL))}) or after {lib.STALL // 21} months without a new high. Real parabola = at least "
        f"doubled before that, then fell at least that much. All drops are % below the peak. Quantiles p10 / p25 / p50 / p75 / p90.")

    def classify(Ex, cutoff):
        cand = Ex[(Ex.gate == g4) & (Ex.gate_date <= cutoff - years(COHORT_Y[g4]))]
        done = cand[cand.status != "open"]
        ok = (done.up >= 2) & (done.dd >= done.fall_rule)
        return done, done[ok], done[done.up < 2]

    Es = build(S, meta, strict=True, gates=[g4])
    done, real, fizz = classify(Es, today)
    cyc = real[real.cls.isin(lib.CYCLICAL)]
    old_enough = lambda d: d[(d.peak_date <= today - years(TROUGH_Y)) | (d.dead & (d.last_date < today))]   # noqa: E731
    say(f"Candidates {len(done)}: real parabolas {len(real)} ({len(real) / len(done):.0%}), fizzled before doubling "
        f"{len(fizz)} ({len(fizz) / len(done):.0%}), doubled but never fell enough {len(done) - len(real) - len(fizz)}.")
    say("| | all real parabolas | cyclical real parabolas | fizzled candidates |")
    say("|---|---|---|---|")
    rows10 = [
        ("n", lambda d: str(len(d))),
        ("peak ÷ brand price", lambda d: fq(d.up)),
        ("weeks brand → peak", lambda d: fq(d.bars_to_peak / 5, "{:.0f}")),
        ("deepest setback on the way up", lambda d: fq(d.interim_dd, "{:.0%}")),
        ("weeks peak → -35%", lambda d: fq(d.bars_to_m35 / 5, "{:.0f}")),
        ("weeks peak → -50%", lambda d: fq(d.bars_to_fall50 / 5, "{:.0f}")),
        ("DROP from peak to final low", lambda d: fq(old_enough(d).dd, "{:.0%}") + f" (n={len(old_enough(d))})"),
        ("weeks peak → final low", lambda d: fq(old_enough(d).bars_peak_to_trough / 5, "{:.0f}")),
        ("final low ÷ brand price", lambda d: fq(old_enough(d).trough_vs_gate)),
        ("later traded below the brand price", lambda d: f"{(old_enough(d).trough_vs_gate < 1).mean():.0%}"),
    ]
    for nm, fn in rows10:
        say(f"| {nm} | {fn(real)} | {fn(cyc)} | {fn(fizz)} |")
    say("Cyclical real parabolas: " + "; ".join(
        f"{r.ticker} {r.peak_date.year} ×{r.up:.1f} then -{r.dd:.0%}" for r in cyc.sort_values("peak_date").itertuples()) + ".")
    _, real_b, _ = classify(build(S4, meta, strict=True, gates=[g4]), gd4)
    say(f"Check with data cut at the brand day ({gd4.date()}): {len(real_b)} real parabolas, peak ÷ brand {fq(real_b.up)}, "
        f"weeks to peak {fq(real_b.bars_to_peak / 5, '{:.0f}')}.")
    hs = Es[(Es.ticker == HYNIX) & (Es.gate_year >= 2025)].iloc[0]
    hdrop = 1 - low_raw / peak_raw
    ru, rw = lib.wq(real.up, QS), lib.wq(real.bars_to_peak / 5, QS)
    rd, cd = lib.wq(old_enough(real).dd, QS), lib.wq(old_enough(cyc).dd, QS)
    say(f"\nSK Hynix against a real parabola (brand ₩{px4:,.0f} on {gd4.date()}; deepest setback on the way up {hs.interim_dd:.0%}; "
        f"-35% reached {hs.bars_to_m35 / 5:.0f} weeks after the peak, -50% after {hs.bars_to_fall50 / 5:.0f} weeks):")
    say(f"- Peak: ×{ru[0]:.2f}–×{ru[4]:.2f} (80%), median ×{ru[2]:.2f} → ₩{px4 * ru[0] / 1e6:.2f}M–₩{px4 * ru[4] / 1e6:.2f}M, "
        f"median ₩{px4 * ru[2] / 1e6:.2f}M, middle half ₩{px4 * ru[1] / 1e6:.2f}M–₩{px4 * ru[3] / 1e6:.2f}M. ACTUAL ₩{peak_raw / 1e6:.2f}M "
        f"(×{hy_up:.2f}, percentile {(real.up < hy_up).mean():.0%}; among cyclicals {(cyc.up < hy_up).mean():.0%}).")
    say(f"- Weeks to peak: {rw[0]:.0f}–{rw[4]:.0f} (80%), median {rw[2]:.0f}, middle half {rw[1]:.0f}–{rw[3]:.0f}. ACTUAL {hy_wk:.1f} "
        f"(percentile {(real.bars_to_peak / 5 < hy_wk).mean():.0%}; among cyclicals {(cyc.bars_to_peak / 5 < hy_wk).mean():.0%}).")
    say(f"- Drop from peak to final low: all real -{rd[0]:.0%} to -{rd[4]:.0%} (80%), median -{rd[2]:.0%} → ₩{peak_raw * (1 - rd[4]) / 1e6:.2f}M–"
        f"₩{peak_raw * (1 - rd[0]) / 1e6:.2f}M, median ₩{peak_raw * (1 - rd[2]) / 1e6:.2f}M. Cyclicals -{cd[0]:.0%} to -{cd[4]:.0%}, median "
        f"-{cd[2]:.0%} → ₩{peak_raw * (1 - cd[4]) / 1e6:.2f}M–₩{peak_raw * (1 - cd[0]) / 1e6:.2f}M, median ₩{peak_raw * (1 - cd[2]) / 1e6:.2f}M. "
        f"ACTUAL so far -{hdrop:.0%} (₩{low_raw / 1e6:.2f}M): {(old_enough(real).dd > hdrop).mean():.0%} of real parabolas and "
        f"{(old_enough(cyc).dd > hdrop).mean():.0%} of cyclical ones ended lower than that.")
    wl_all = lib.wq(old_enough(real).bars_peak_to_trough / 5, QS)
    wl = lib.wq(old_enough(cyc).bars_peak_to_trough / 5, QS)
    wk_since = (len(hc.loc[peak_day:last_day]) - 1) / 5
    say(f"- Weeks from peak to final low: all real median {wl_all[2]:.0f} (middle half {wl_all[1]:.0f}–{wl_all[3]:.0f}); cyclicals median "
        f"{wl[2]:.0f} (middle half {wl[1]:.0f}–{wl[3]:.0f}). Hynix is {wk_since:.0f} weeks past its peak.")
    odds10 = {x: float(len(real) / max(1, (done.up >= x).sum())) for x in (1.0, 1.25, 1.5, 1.75, 2.0)}
    say("Odds a candidate turns out a real parabola: " + "; ".join(
        (f"once +{x - 1:.0%} above the brand {v:.0%}" if x > 1 else f"on brand day {v:.0%}") for x, v in odds10.items()) + ".")

    # the shape, aligned on the peak: price as a share of the peak price, week by week
    def aligned(d, w0=-20, w1=104):
        rows = []
        for w in range(w0, w1 + 1):
            vals = []
            for r in d.itertuples():
                v = S[r.ticker][1]
                j = r.pk + 5 * w
                if 0 <= j < len(v):
                    vals.append(v[j] / v[r.pk])
                elif j >= len(v) and r.dead:
                    vals.append(v[-1] / v[r.pk])
            rows.append([w, len(vals)] + [float(np.quantile(vals, q)) for q in QS])
        return pd.DataFrame(rows, columns=["week_from_peak", "n", "p10", "p25", "p50", "p75", "p90"]).set_index("week_from_peak")

    al, alc = aligned(real), aligned(cyc)
    ip = hc.index.get_loc(peak_day)
    al["cyclical_p50"] = alc.p50
    al["hynix"] = pd.Series({w: float(hc.iloc[ip + 5 * w] / peak_raw) for w in al.index if 0 <= ip + 5 * w < len(hc)})
    al.round(4).to_csv(OUT / "shape_real_parabolas.csv")
    say("\nShape aligned on the peak — price as % of the peak price:")
    say("| weeks from peak | real parabolas: p10 | median | p90 | cyclical median | SK Hynix |")
    say("|---|---|---|---|---|---|")
    for w in (-16, -12, -8, -4, 0, 2, 4, 8, 12, 16, 20, 26, 34, 52, 78, 104):
        r = al.loc[w]
        hy = f"{r.hynix:.0%}" if np.isfinite(r.hynix) else "—"
        say(f"| {w:+d} | {r.p10:.0%} | {r.p50:.0%} | {r.p90:.0%} | {r.cyclical_p50:.0%} | {hy} |")
    wk_now = int(max(w for w in al.index if np.isfinite(al.loc[w, "hynix"])))
    now = al.loc[wk_now]
    vals_now = []
    for r in real.itertuples():
        v = S[r.ticker][1]
        j = r.pk + 5 * wk_now
        if j < len(v):
            vals_now.append(v[j] / v[r.pk])
        elif r.dead:
            vals_now.append(v[-1] / v[r.pk])
    say(f"At {wk_now} weeks past the peak Hynix is at {now.hynix:.0%} of its peak; the median real parabola was at {now.p50:.0%} "
        f"(cyclical median {now.cyclical_p50:.0%}); {np.mean(np.array(vals_now) < now.hynix):.0%} of real parabolas were lower at that point.")
    res["real_parabolas"] = dict(brand=g4, candidates=len(done), n=len(real), share=float(len(real) / len(done)),
                                 n_cyclical=len(cyc), up=ru, weeks=rw, drop=rd, drop_cyclical=cd,
                                 cyc_up=lib.wq(cyc.up, QS), cyc_weeks=lib.wq(cyc.bars_to_peak / 5, QS),
                                 weeks_to_low=wl_all, weeks_to_low_cyclical=wl, odds=odds10,
                                 hynix=dict(up=hy_up, weeks=float(hy_wk), drop_so_far=hdrop,
                                            pct_up=float((real.up < hy_up).mean()),
                                            pct_weeks=float((real.bars_to_peak / 5 < hy_wk).mean()),
                                            share_ended_lower=float((old_enough(real).dd > hdrop).mean()),
                                            share_ended_lower_cyclical=float((old_enough(cyc).dd > hdrop).mean())))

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
