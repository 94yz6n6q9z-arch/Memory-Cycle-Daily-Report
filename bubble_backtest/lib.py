"""Shared code for the parabolic-bubble study: data loading, gates, episodes, features.

Everything here is point-in-time: a gate and its features use only bars up to the gate day.
Outcomes (final peak, post-peak trough) are attached afterwards for calibration.

Vocabulary
  gate      the first day a run qualifies as parabolic (several definitions, see GATES)
  episode   gate -> running peak -> burst (close <= 50% of the running max) -> trough
  faded     running max not renewed for 756 bars and never -50% (no burst)
  trough    lowest close from the peak until price recovers above the peak, capped at
            1260 bars (5y) after the peak
  complete  trough window closed: recovered above peak, or 1260 bars elapsed, or the
            series is dead (delisted)
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
DATA = HERE / "data"
BURST = 0.50
FADE = 756
TROUGH_WIN = 1260


# second listings / ETF twins of something already in the universe (avoid double-counting)
DUPLICATES = {"ASML.AS", "NOKIA.HE", "VOW.DE", "TSM", "UMC", "ASX", "9988.HK", "QQQ", "SMH",
              "IBB", "GDX", "UA", "SAP", "002594.SZ", "NVO", "SONY"}


def load():
    z = np.load(DATA / "prices.npz")
    meta = pd.read_csv(DATA / "meta.csv")
    meta = meta[meta.status == "data_extracted"].set_index("ticker")
    out = {}
    for t in meta.index:
        if t in DUPLICATES:
            continue
        days = np.cumsum(z[f"{t}|d"].astype(np.int64))
        idx = pd.DatetimeIndex(days.astype("datetime64[D]"))
        c = z[f"{t}|c"].astype(np.float64)
        span = np.busday_count(idx[0].date(), idx[-1].date()) + 1
        if meta.loc[t, "cls"] == "delisted":
            gaps = np.diff(days)
            if len(c) < 0.85 * span or gaps.max() > 45:   # gappy / re-used ticker -> drop
                continue
        out[t] = (idx, c)
    return out, meta


def roll_max(v, w, minp):
    return pd.Series(v).rolling(w, min_periods=minp).max().values


def roll_min(v, w, minp):
    return pd.Series(v).rolling(w, min_periods=minp).min().values


def roll_mean(v, w, minp):
    return pd.Series(v).rolling(w, min_periods=minp).mean().values


def base_arrays(v):
    n = len(v)
    a = {}
    for k in (21, 63, 126, 252, 504):
        r = np.full(n, np.nan)
        if n > k:
            r[k:] = v[k:] / v[:-k]
        a[f"r{k}"] = r
    a["hi3"] = roll_max(v, 756, 252)
    a["ma200"] = roll_mean(v, 200, 200)
    a["ma1000"] = roll_mean(v, 1000, 500)
    a["lo2y"] = roll_min(v, 504, 252)
    lr = np.diff(np.log(v), prepend=np.nan)
    a["vol60"] = pd.Series(lr).rolling(60, min_periods=40).std().values * np.sqrt(252)
    a["vol250"] = pd.Series(lr).rolling(250, min_periods=120).std().values * np.sqrt(252)
    # all-time high as it stood one year earlier (breakout reference)
    ath = np.maximum.accumulate(v)
    p = np.full(n, np.nan)
    if n > 252:
        p[252:] = ath[:-252]
    a["ath_1y_ago"] = p
    return a


# name -> boolean mask builder. All require the price to be within 5% of its 3-year high.
def gate_masks(v, a):
    near_hi = v >= 0.95 * a["hi3"]
    ext = v / a["ma200"]
    return {
        "12m>=2x": (a["r252"] >= 2) & near_hi,
        "12m>=3x": (a["r252"] >= 3) & near_hi,
        "12m>=5x": (a["r252"] >= 5) & near_hi,
        "12m>=10x": (a["r252"] >= 10) & near_hi,
        "3m>=2x": (a["r63"] >= 2) & near_hi,
        "1m>=1.5x": (a["r21"] >= 1.5) & near_hi,
        "px>=2x200d": (ext >= 2) & near_hi,
        "px>=2.5x200d": (ext >= 2.5) & near_hi,
        "px>=3x200d": (ext >= 3) & near_hi,
        "12m>=10x&px>=3x200d": (a["r252"] >= 10) & (ext >= 3) & near_hi,
        "12m>=10x&1m>=1.5x": (a["r252"] >= 10) & (a["r21"] >= 1.5) & near_hi,
        "12m>=5x&1m>=1.5x": (a["r252"] >= 5) & (a["r21"] >= 1.5) & near_hi,
        "px>=3x200d&1m>=1.5x": (ext >= 3) & (a["r21"] >= 1.5) & near_hi,
        "1m>=2x": (a["r21"] >= 2) & near_hi,
        "12m>=20x": (a["r252"] >= 20) & near_hi,
        "12m>=7x": (a["r252"] >= 7) & near_hi,
        "12m>=4x": (a["r252"] >= 4) & near_hi,
        # speed over the last 6 months (the "how much of it happened recently" family)
        "6m>=2x": (a["r126"] >= 2) & near_hi,
        "6m>=2.5x": (a["r126"] >= 2.5) & near_hi,
        "6m>=3x": (a["r126"] >= 3) & near_hi,
        "6m>=3.5x": (a["r126"] >= 3.5) & near_hi,
        "6m>=4x": (a["r126"] >= 4) & near_hi,
        "6m>=5x": (a["r126"] >= 5) & near_hi,
    }


# Strict "parabola shape" rules (used for the real-parabola class):
#   a run ends at the first fall of FALL from its high (FALL_CYCLICAL for cyclicals),
#   or after STALL bars without a new high.
CYCLICAL = {"memory", "semis", "cyclical", "commodity"}
FALL, FALL_CYCLICAL, STALL = 0.35, 0.50, 126


def run_episode(v, t0, fall=1 - BURST, fade=FADE):
    """From gate bar t0: running peak, burst/fade, trough. Returns dict of indices."""
    n = len(v)
    seg = v[t0:]
    rm = np.maximum.accumulate(seg)
    is_new = seg >= rm
    last_hi = np.maximum.accumulate(np.where(is_new, np.arange(len(seg)), 0))
    burst = np.flatnonzero(seg <= (1 - fall) * rm)
    fade = np.flatnonzero(np.arange(len(seg)) - last_hi >= fade)
    jb = burst[0] if len(burst) else None
    jf = fade[0] if len(fade) else None
    if jb is not None and (jf is None or jb <= jf):
        status, conf = "burst", t0 + jb
        pk = t0 + last_hi[jb]
    elif jf is not None:
        status, conf = "faded", t0 + jf
        pk = t0 + last_hi[jf]
    else:
        status, conf = "open", n - 1
        pk = t0 + last_hi[-1]
    end = min(n - 1, pk + TROUGH_WIN)
    post = v[pk + 1:end + 1]
    rec_rel = np.flatnonzero(post > v[pk])
    rec = pk + 1 + rec_rel[0] if len(rec_rel) else None
    stop = rec if rec is not None else end
    tr = pk + int(np.argmin(v[pk:stop + 1]))
    return dict(t0=t0, pk=pk, tr=tr, conf=conf, status=status, rec=rec, stop=stop)


def features_at(v, a, i):
    f = dict(
        px=v[i],
        ln_r21=np.log(a["r21"][i]), ln_r63=np.log(a["r63"][i]), ln_r126=np.log(a["r126"][i]),
        ln_r252=np.log(a["r252"][i]),
        ln_r504=np.log(a["r504"][i]) if np.isfinite(a["r504"][i]) else np.nan,
        ln_ext200=np.log(v[i] / a["ma200"][i]) if np.isfinite(a["ma200"][i]) else np.nan,
        ln_ext1000=np.log(v[i] / a["ma1000"][i]) if np.isfinite(a["ma1000"][i]) else np.nan,
        ln_off_lo2y=np.log(v[i] / a["lo2y"][i]) if np.isfinite(a["lo2y"][i]) else np.nan,
        ln_vs_ath=np.log(v[i] / a["ath_1y_ago"][i]) if np.isfinite(a["ath_1y_ago"][i]) else np.nan,
        vol60=a["vol60"][i], vol250=a["vol250"][i], hist_bars=i,
        ma200=a["ma200"][i], ma1000=a["ma1000"][i],
    )
    return f


def extract(series, meta, gates=None, strict=False):
    """One row per (ticker, gate, episode).

    strict=False: a run ends at -50% from its high or after 3 years without a new high.
    strict=True:  parabola-shape rules above (35% / 50% for cyclicals, 6-month stall).
    """
    rows = []
    for t, (idx, v) in series.items():
        n = len(v)
        if n < 320:
            continue
        a = base_arrays(v)
        masks = gate_masks(v, a)
        dead = bool(meta.loc[t, "dead"]) if "dead" in meta.columns else False
        cls_t = meta.loc[t, "cls"]
        fall_t = (FALL_CYCLICAL if cls_t in CYCLICAL else FALL) if strict else 1 - BURST
        fade_t = STALL if strict else FADE
        for g, m in masks.items():
            if gates and g not in gates:
                continue
            cand = np.flatnonzero(m)
            cur = 252
            while True:
                k = np.searchsorted(cand, cur)
                if k >= len(cand):
                    break
                t0 = int(cand[k])
                e = run_episode(v, t0, fall_t, fade_t)
                pk, tr, conf = e["pk"], e["tr"], e["conf"]
                run = v[t0:pk + 1]
                interim = float((1 - run / np.maximum.accumulate(run)).max())
                aft = v[pk:e["stop"] + 1]
                f35 = np.flatnonzero(aft <= 0.65 * v[pk])
                f50 = np.flatnonzero(aft <= 0.50 * v[pk])
                complete = (e["rec"] is not None) or dead or (n - 1 - pk >= TROUGH_WIN)
                peak, trough, p0 = v[pk], v[tr], v[t0]
                f = features_at(v, a, t0)
                fp = features_at(v, a, pk)
                post = v[pk:e["stop"] + 1]
                t50 = np.flatnonzero(post <= 0.5 * peak)
                below_gate = np.flatnonzero(v[pk:e["stop"] + 1] < p0)

                def lo(m_):
                    return float(v[pk:min(n, pk + m_ + 1)].min())

                row = dict(
                    ticker=t, cls=meta.loc[t, "cls"], gate=g, status=e["status"], complete=complete,
                    dead=dead, gate_date=idx[t0], peak_date=idx[pk], trough_date=idx[tr],
                    conf_date=idx[conf], last_date=idx[-1],
                    known_date=idx[min(n - 1, e["stop"])] if complete else pd.NaT,
                    gate_px=p0, peak_px=peak, trough_px=trough,
                    up=peak / p0, bars_to_peak=pk - t0, dd=1 - trough / peak,
                    bars_peak_to_trough=tr - pk, trough_vs_gate=trough / p0,
                    bars_to_m50=float(t50[0]) if len(t50) else np.nan,
                    bars_peak_to_below_gate=float(below_gate[0]) if len(below_gate) else np.nan,
                    recovered=e["rec"] is not None, fall_rule=fall_t, interim_dd=interim,
                    bars_to_m35=float(f35[0]) if len(f35) else np.nan,
                    bars_to_fall50=float(f50[0]) if len(f50) else np.nan,
                    run12_at_peak=fp["ln_r252"], ext200_at_peak=fp["ln_ext200"],
                    ext1000_at_peak=fp["ln_ext1000"],
                    trough_vs_ma200_gate=trough / f["ma200"] if np.isfinite(f["ma200"]) else np.nan,
                    trough_vs_ma1000_gate=trough / f["ma1000"] if np.isfinite(f["ma1000"]) else np.nan,
                    trough_vs_ma200_peak=trough / fp["ma200"] if np.isfinite(fp["ma200"]) else np.nan,
                    trough_vs_ma1000_peak=trough / fp["ma1000"] if np.isfinite(fp["ma1000"]) else np.nan,
                    peak_vs_ma200_gate=peak / f["ma200"] if np.isfinite(f["ma200"]) else np.nan,
                    low_6m=lo(126) / peak, low_12m=lo(252) / peak,
                    t0=t0, pk=pk, tr=tr, conf=conf, stop=e["stop"], n=n,
                )
                row.update({k_: v_ for k_, v_ in f.items() if k_ not in ("ma200", "ma1000")})
                rows.append(row)
                if e["status"] == "open":
                    break
                cur = max(tr, conf) + 1
    df = pd.DataFrame(rows)
    df["peak_year"] = pd.DatetimeIndex(df.peak_date).year
    df["gate_year"] = pd.DatetimeIndex(df.gate_date).year
    return df


def wq(x, qs=(0.1, 0.25, 0.5, 0.75, 0.9)):
    x = pd.Series(x).replace([np.inf, -np.inf], np.nan).dropna()
    if len(x) == 0:
        return [np.nan] * len(qs)
    return [float(x.quantile(q)) for q in qs]
