"""Parabola Circuit Breaker (PCB) — exit rule for a parabola candidate in a known cyclical (chips).

Self-contained: needs only pandas / numpy, the stock's daily closes and the S&P 500's daily
closes. Daily closes only, no look-ahead: every value on a day uses closes up to that day.

THE RULE
  1. Brand (entry).  First day the close is up 4x in six months (126 sessions) while within
     5% of its 3-year high. Entry = that close.
  2. First stop.  30% below entry.
  3. Stop.  Every session the stop moves toward the highest close since the brand:
         stop = stop + speed * (highest_close - stop)
     and is never above the lower of the two previous closes.
  4. Speed.  0.015 on the brand day, +0.001 at every new closing high, capped at 0.075.
     Once the highest close has doubled the entry, the speed is 0.10.
  5. Exit.  Close below the stop.
  6. Excused days.  On a market-wide shock day a close below the stop does not count, unless
     the close is at or below a floor: the first stop, or 35% below the highest close.
     Market-wide shock day = the S&P 500's drawdown from its 250-session high is 4 or more of
     its own 60-session daily sigmas, or one S&P day falls 2 sigmas (worst of the last two S&P
     sessions). Same test as the Tape Circuit Breaker. Only S&P sessions that had closed before
     the stock's own close count (sp_lag_days): for a listing outside the US those of earlier
     dates (1), because New York closes after Asia and Europe; for a US listing the same day (0).
     So what is said about a day never changes when New York closes later.
  7. Lapse.  The brand lapses after 126 sessions without a new closing high.
  8. Next brand.  Only after the old run has ended: the close has fallen 50% from the run's
     high, or the run has gone 126 sessions without a new high.

CHECK VALUES (SK Hynix, 000660.KS, unadjusted closes)
  brand 26 Feb 2026 at 1,099,000 -> first stop 769,300
  31 Mar 2026: close 807,000 below the stop 862,563, excused (market-wide shock day)
  27 May 2026: highest close doubles the entry -> speed 0.10
  22 Jun 2026: peak 2,919,000, stop 2,251,692
  1 Jul 2026: close 2,560,000 below the stop 2,599,829 -> EXIT (87.7% of the peak, 2.33x entry)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CONFIG = dict(
    brand_gain=4.0,          # close / close 126 sessions earlier
    brand_window=126,        # six months of sessions
    near_high=0.95,          # close within 5% of its 3-year high
    high_window=756,         # three years of sessions (at least 252 needed)
    first_stop=0.30,         # first stop, below entry
    start_speed=0.015,       # speed on the brand day
    step=0.001,              # added at every new closing high
    max_speed=0.075,         # cap before the price has doubled
    doubled_multiple=2.0,    # highest close / entry that switches the speed
    doubled_speed=0.10,      # speed once doubled (None = never switch)
    excuse_market_shock=True,
    floor_from_high=0.35,    # floor that always acts, below the highest close
    lapse_sessions=126,      # brand lapses after this many sessions without a new closing high
    run_end_fall=0.50,       # old run has ended once the close is this far below its high
    # market-wide shock day: same constants as src/analysis/tape_circuit_breaker.py
    sp_vol_win=60, sp_dd_sigma=-4.0, sp_day_sigma=-2.0, sp_peak_window=250,
    sp_lag_days=1,           # S&P sessions that count for a day: those of earlier dates (1, a listing
                             # outside the US) or also the same day (0, a US listing)
)


def market_shock_days(sp_close: pd.Series, index, cfg: dict = CONFIG) -> np.ndarray:
    """True on sessions where the S&P 500 is in its own stress state."""
    ret = sp_close.pct_change()
    vol = ret.rolling(cfg["sp_vol_win"]).std()
    dd = sp_close / sp_close.rolling(cfg["sp_peak_window"], min_periods=20).max() - 1
    worst = lambda s: pd.concat([s, s.shift(1)], axis=1).min(axis=1)   # noqa: E731  the last two S&P sessions
    known = pd.DatetimeIndex(index) - pd.Timedelta(days=cfg.get("sp_lag_days", 1))    # closed before the stock's close
    day = worst(ret / vol).reindex(known, method="ffill").values
    dds = worst(dd / vol).reindex(known, method="ffill").values
    return np.nan_to_num((dds <= cfg["sp_dd_sigma"]) | (day <= cfg["sp_day_sigma"])).astype(bool)


def brand_days(close: pd.Series, cfg: dict = CONFIG) -> np.ndarray:
    """True on sessions that qualify as a brand day."""
    gain = close / close.shift(cfg["brand_window"])
    high = close.rolling(cfg["high_window"], min_periods=252).max()
    return ((gain >= cfg["brand_gain"]) & (close >= cfg["near_high"] * high)).fillna(False).values


def pcb_run(c: np.ndarray, shock: np.ndarray, cfg: dict = CONFIG, path: bool = False):
    """Run the breaker from a brand day. c[0] is the entry close; shock[i] flags session i.
    Returns (exit_index or None, lapsed: bool, rows). rows = (i, stop, speed, note) per session."""
    entry = float(c[0])
    stop = first = entry * (1 - cfg["first_stop"])
    speed, high, high_i, doubled = cfg["start_speed"], entry, 0, False
    rows = [(0, stop, speed, "brand")] if path else None
    for i in range(1, len(c)):
        # 1. move the stop toward the highest close; never above the two previous closes
        stop = stop + speed * (high - stop)
        stop = min(stop, c[i - 1], c[i - 2] if i >= 2 else c[i - 1])
        # 2. exit test on today's close, unless the day is excused
        below, note = c[i] < stop, ""
        if (below and cfg["excuse_market_shock"] and shock[i]
                and c[i] > max(first, high * (1 - cfg["floor_from_high"]))):
            below, note = False, "excused"
        if below:
            if path:
                rows.append((i, stop, speed, "exit"))
            return i, False, rows
        # 3. a new closing high speeds the stop up; doubling the entry switches the speed
        if c[i] > high:
            high, high_i = float(c[i]), i
            if not doubled:
                speed = min(speed + cfg["step"], cfg["max_speed"])
        if cfg["doubled_speed"] is not None and not doubled and high / entry >= cfg["doubled_multiple"]:
            doubled, speed = True, max(speed, cfg["doubled_speed"])
            note = note or "doubled"
        if path:
            rows.append((i, stop, speed, note))
        # 4. the brand lapses after too long without a new high
        if i - high_i >= cfg["lapse_sessions"]:
            return None, True, rows
    return None, False, rows


def parabola_circuit_breaker(close: pd.Series, sp_close: pd.Series, cfg: dict = CONFIG) -> list:
    """Every brand in the price history, in order, each with its outcome.
    status: 'live' (stop still below the price), 'exited', or 'lapsed'."""
    close = close.dropna()
    c, dates = close.values.astype(float), close.index
    brand, shock = brand_days(close, cfg), market_shock_days(sp_close, dates, cfg)
    out, i, n = [], 0, len(c)
    while i < n:
        if not brand[i]:
            i += 1
            continue
        e, lapsed, rows = pcb_run(c[i:], shock[i:], cfg, path=True)
        last = rows[-1]
        seg_end = i + (e if e is not None else last[0])
        high_i = i + int(np.argmax(c[i:seg_end + 1]))
        rec = dict(brand_date=dates[i], entry=c[i], first_stop=c[i] * (1 - cfg["first_stop"]),
                   status="exited" if e is not None else ("lapsed" if lapsed else "live"),
                   exit_date=dates[seg_end] if (e is not None or lapsed) else None,
                   exit_price=c[seg_end] if (e is not None or lapsed) else None,
                   high=c[high_i], high_date=dates[high_i], stop=last[1], speed=last[2],
                   excused=[dates[i + k] for k, _, _, note in rows if note == "excused"],
                   doubled_date=next((dates[i + k] for k, _, _, note in rows if note == "doubled"), None))
        out.append(rec)
        if rec["status"] == "live":
            break
        # a new brand is allowed only after the old run has ended
        k, high, hi_k = seg_end, c[high_i], high_i
        while k < n:
            if c[k] > high:
                high, hi_k = c[k], k
            if c[k] <= high * (1 - cfg["run_end_fall"]) or k - hi_k >= cfg["lapse_sessions"]:
                break
            k += 1
        i = k + 1
    return out
