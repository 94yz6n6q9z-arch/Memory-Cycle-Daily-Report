"""v3.50.0 — Parabola Circuit Breaker (PCB). v3.51.0: market-wide shock days by what New York had closed.

The Tape Circuit Breaker is the general breaker. It was never built to ride a
parabola: its −30% stop gives back a third of the peak, and any tighter stop
is knocked out by the setbacks a real parabola has on the way up. The PCB is
the exit rule for the time a chip name is a parabola candidate. Raul's ruling
of 2027-01-01: once the stock is branded a parabola candidate the PCB decides;
outside of that the Tape Circuit Breaker decides.

Deterministic, daily closes only, no LLM, no look-ahead. Frame-derived and
stateless like BREAKING: every run recomputes the whole path from the price
frame, so a missed day cannot lose the brand.

THE RULE
  1. Brand (entry).  First day the close is up 4x in six months (126
     sessions) while within 5% of its 3-year high. Entry = that close.
  2. First stop.  30% below entry.
  3. Stop.  Every session the stop moves toward the highest close since the
     brand:  stop = stop + speed * (highest_close - stop)
     and is never above the lower of the two previous closes.
  4. Speed.  0.015 on the brand day, +0.001 at every new closing high, capped
     at 0.075. Once the highest close has doubled the entry, the speed is 0.10.
  5. Exit.  Close below the stop.
  6. Excused days.  On a market-wide shock day a close below the stop does not
     count, unless the close is at or below a floor: the first stop, or 35%
     below the highest close. Market-wide shock day = the Tape Circuit
     Breaker's own test (benchmark_stress: S&P drawdown ≤ −4σ or day ≤ −2σ),
     on the S&P sessions before that day. Seoul closes 14 hours before New
     York, so the S&P close of the same date is not known at the Korean close
     and does not count (v3.51.0). What a run says about a day therefore never
     changes when New York closes later: a SELL is not taken back overnight.
  7. Lapse.  The brand lapses after 126 sessions without a new closing high.
  8. Next brand.  Only after the old run is over: the close has fallen 50%
     from the run's high, or the run has gone 126 sessions without a new high.

REGIMES (what the brief shows)
  live    a brand is live and the stop holds      → the PCB decides: hold
  exited  the stop was hit, the run is not over   → the PCB decides: SELL
  none    no brand, or the run is over            → the Tape Circuit Breaker

CHECK VALUES (SK Hynix, unadjusted closes; pinned in the tests)
  brand 2026-02-26 at 1,099,000 → first stop 769,300
  2026-03-31 close 807,000 below the stop 862,563: excused (Iran, market-wide)
  2026-05-27 highest close doubles the entry → speed 0.10
  2026-06-22 peak 2,919,000, stop 2,251,692
  2026-07-01 close 2,560,000 below the stop 2,599,829 → EXIT (87.7% of peak)
  2026-07-29 close 1,401,000, 52% below the high → run over, a real parabola

Evidence and the choice of parameters: research branch claude/bubble-backtest
(bubble_backtest/parabola_circuit_breaker.py, pcb.py, results/pcb_summary.md).
On 18 chip parabolas it kept 64.5% of the peak on average.
"""
from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.analysis import tape_circuit_breaker as T

logger = logging.getLogger(__name__)

PCB_STATE_FILE = Path("state/pcb_state.json")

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
    doubled_speed=0.10,      # speed once doubled
    excuse_market_shock=True,
    floor_from_high=0.35,    # floor that always acts, below the highest close
    lapse_sessions=126,      # brand lapses after this many sessions without a new closing high
    run_end_fall=0.50,       # the run is over once the close is this far below its high
)
MIN_ROWS = 260               # a brand needs 252 sessions of history
SP_KNOWN_BEFORE = pd.Timedelta(days=1)   # S&P sessions that count for a Korean session: those of earlier dates

ACTION_LIVE = "PARABOLA RUN — holding above the stop"
ACTION_EXITED = "SELL — parabola stopped out"


# ------------------------------ pure rule --------------------------------

def market_shock_days(sp_close: Optional[pd.Series], index) -> np.ndarray:
    """True on sessions where the S&P 500 is in its own stress state. This is
    the Tape Circuit Breaker's test, not a copy of it, asked for the day before
    each session: only S&P sessions that had closed before the Korean close
    count (see rule 6). Without a benchmark nothing is excused (fail-safe = the
    stricter behaviour)."""
    if sp_close is None or len(sp_close) < T.SP_VOL_WIN + 20:
        return np.zeros(len(index), dtype=bool)
    stress = T.benchmark_stress(sp_close, pd.DatetimeIndex(index) - SP_KNOWN_BEFORE)
    return ((stress["dd_sig"] <= T.SP_DD_SIGMA) |
            (stress["day_sig"] <= T.SP_DAY_SIGMA)).fillna(False).values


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


def _iso(ts) -> str:
    return str(pd.Timestamp(ts).date())


def episodes(close: pd.Series, sp_close: Optional[pd.Series], cfg: dict = CONFIG) -> list:
    """Every brand in the frame, in order, each with its outcome and whether the run is over."""
    c, dates = close.values.astype(float), close.index
    brand, shock = brand_days(close, cfg), market_shock_days(sp_close, dates)
    out, i, n = [], 0, len(c)
    while i < n:
        if not brand[i]:
            i += 1
            continue
        e, lapsed, rows = pcb_run(c[i:], shock[i:], cfg, path=True)
        last = rows[-1]
        seg_end = i + (e if e is not None else last[0])
        high_i = i + int(np.argmax(c[i:seg_end + 1]))
        status = "exited" if e is not None else ("lapsed" if lapsed else "live")
        # the run goes on after the exit until it has fallen far enough or gone stale
        k, high, hi_k, run_over, fell = seg_end, c[high_i], high_i, False, False
        if status != "live":
            while k < n:
                if c[k] > high:
                    high, hi_k = c[k], k
                fell = c[k] <= high * (1 - cfg["run_end_fall"])
                if fell or k - hi_k >= cfg["lapse_sessions"]:
                    run_over = True
                    break
                k += 1
        k = min(k, n - 1)
        # the stop tomorrow's close will be tested against (same two steps as pcb_run)
        next_stop = (min(last[1] + last[2] * (c[high_i] - last[1]), c[-1], c[-2] if len(rows) >= 2 else c[-1])
                     if status == "live" else None)
        out.append(dict(
            brand_date=_iso(dates[i]), entry=c[i], first_stop=c[i] * (1 - cfg["first_stop"]),
            status=status,
            exit_date=_iso(dates[seg_end]) if status != "live" else None,
            exit_price=c[seg_end] if status != "live" else None,
            high=c[high_i], high_date=_iso(dates[high_i]),
            stop=last[1], next_stop=next_stop, speed=last[2],
            doubled_date=next((_iso(dates[i + j]) for j, _, _, note in rows if note == "doubled"), None),
            excused=[_iso(dates[i + j]) for j, _, _, note in rows if note == "excused"],
            run_over=run_over, run_end_date=_iso(dates[k]) if run_over else None,
            run_high=high, run_high_date=_iso(dates[hi_k]),
            new_high_since_exit=bool(status == "exited" and high > c[high_i]),
            # "this was a parabola": it doubled after the brand and then lost half
            parabola_confirmed=bool(run_over and fell and high / c[i] >= cfg["doubled_multiple"]),
        ))
        if status == "live" or not run_over:
            break
        i = k + 1
    return out


def evaluate(close: pd.Series, sp_close: Optional[pd.Series] = None, cfg: dict = CONFIG) -> dict:
    """Pure evaluation of a close frame: which regime are we in, and the numbers behind it."""
    close = pd.to_numeric(close, errors="coerce").dropna()
    n = len(close)
    if n < MIN_ROWS:
        return {"regime": "none", "status": "short_frame", "rows": n}
    has_bench = sp_close is not None and len(sp_close) >= T.SP_VOL_WIN + 20
    eps = episodes(close, sp_close if has_bench else None, cfg)
    last_close = float(close.iloc[-1])
    out = {"regime": "none", "status": "data_ok", "rows": n, "benchmark": bool(has_bench),
           "last_close": last_close, "last_date": _iso(close.index[-1]),
           "brands_in_frame": len(eps), "episode": eps[-1] if eps else None}
    if not eps:
        return out
    ep = eps[-1]
    if ep["status"] == "live":
        out["regime"] = "live"
        out["stop_distance_pct"] = round((ep["next_stop"] / last_close - 1) * 100, 1)
    elif ep["status"] == "exited" and not ep["run_over"]:
        out["regime"] = "exited"
    return out


# ------------------------------ state + run ------------------------------

def _read_state() -> dict:
    try:
        return json.loads(PCB_STATE_FILE.read_text())
    except Exception:
        return {}


def _write_state(state: dict) -> None:
    try:
        PCB_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PCB_STATE_FILE.write_text(json.dumps(state, indent=2))
    except Exception as e:
        logger.warning(f"[pcb] state write failed (non-fatal): {e}")


def run_parabola_circuit_breaker(df: Optional[pd.DataFrame] = None,
                                 sp_close: Optional[pd.Series] = None,
                                 today_iso: Optional[str] = None,
                                 persist: bool = True) -> Optional[dict]:
    """Orchestrator: fetch → evaluate → persist → verdict. Never raises.
    None = the PCB is offline this run and the Tape Circuit Breaker decides alone.
    One exception, same as the Tape Circuit Breaker: if the PCB was deciding at the
    last run (brand live, or stopped out and the run not over) and today's prices
    cannot be fetched, the stored verdict is served with status='stale', so a failed
    fetch cannot silently hand the brief to the other breaker."""
    try:
        today = today_iso or date.today().isoformat()
        if df is None:
            # A brand needs a 3-year high, so the PCB asks for a longer frame than the TCB.
            for period in ("5y", "2y"):
                df = T.fetch_tcb_ohlcv(period=period)
                if df is not None and len(df) >= MIN_ROWS:
                    break
            if df is not None:
                logger.info(f"[pcb] close frame: {len(df)} rows "
                            f"({df.index[0].date()} → {df.index[-1].date()})")
        if df is None or "close" not in df.columns:
            prev = dict(_read_state().get("verdict") or {})
            if prev.get("regime") in ("live", "exited"):
                prev["status"] = "stale"
                logger.warning(f"[pcb] no fresh data — serving the stored verdict as STALE "
                               f"(regime {prev['regime']}, computed on closes to {prev.get('last_date')})")
                return prev
            logger.warning("[pcb] no price data — PCB offline this run (TCB decides alone)")
            return None
        if sp_close is None:
            sp_close = T.fetch_benchmark_closes(period="5y")
        verdict = evaluate(df["close"], sp_close)
        ep = verdict.get("episode") or {}
        prev = _read_state()
        prev_brand = (prev.get("verdict") or {}).get("episode") or {}
        if (verdict["regime"] != "none" and prev_brand.get("brand_date")
                and (prev.get("verdict") or {}).get("regime") != "none"
                and prev_brand.get("brand_date") != ep.get("brand_date")):
            # The brand day is derived from the frame each run. If it moves while a
            # run is in progress the price history itself changed; say so loudly.
            logger.warning(f"[pcb] brand day moved: {prev_brand.get('brand_date')} → "
                           f"{ep.get('brand_date')} (price history revised?)")
        if persist:
            _write_state({"updated": today, "verdict": verdict})
        if verdict["regime"] == "live":
            logger.warning(
                f"[pcb] LIVE — brand {ep['brand_date']} at {ep['entry']:.0f} | "
                f"high {ep['high']:.0f} on {ep['high_date']} | stop for the next close "
                f"{ep['next_stop']:.0f} ({verdict['stop_distance_pct']:+.1f}% vs close "
                f"{verdict['last_close']:.0f}) | speed {ep['speed']:.3f} | "
                f"doubled={ep['doubled_date']} | excused={ep['excused']}")
        elif verdict["regime"] == "exited":
            logger.warning(
                f"[pcb] EXITED — stop hit {ep['exit_date']} at {ep['exit_price']:.0f} "
                f"(brand {ep['brand_date']} at {ep['entry']:.0f}; high {ep['high']:.0f}); "
                f"run not over; new high since exit={ep['new_high_since_exit']}")
        else:
            logger.info(
                f"[pcb] no live brand ({verdict.get('status')}; brands in frame: "
                f"{verdict.get('brands_in_frame')}; last: {ep.get('brand_date')} → "
                f"{ep.get('status')} {ep.get('exit_date')}, parabola confirmed="
                f"{ep.get('parabola_confirmed')}) — TCB decides")
        return verdict
    except Exception as e:
        logger.warning(f"[pcb] failed (non-fatal, TCB decides alone): {e}")
        return None


# ------------------------------ arbitration ------------------------------

def arbitrate(tcb_verdict: Optional[dict], pcb_verdict: Optional[dict]) -> Optional[dict]:
    """One verdict for the brief. While a brand is live or its stop has been hit and
    the run is not over, the PCB decides; otherwise the Tape Circuit Breaker's verdict
    passes through untouched. The result keeps the TCB verdict's shape so every reader
    of it keeps working; what the TCB itself computed is kept under tcb_shadow."""
    regime = (pcb_verdict or {}).get("regime")
    if regime not in ("live", "exited"):
        return tcb_verdict
    base = dict(tcb_verdict or {})
    ep = pcb_verdict["episode"]
    out = dict(base)
    out["governed_by"] = "pcb"
    out["pcb"] = pcb_verdict
    out["tcb_shadow"] = {k: base.get(k) for k in ("level", "action", "level_since", "components_fired")}
    out["last_close"] = pcb_verdict.get("last_close")
    out["last_date"] = pcb_verdict.get("last_date")
    out.setdefault("data_status", "fresh")
    if pcb_verdict.get("status") == "stale":
        out["data_status"] = "stale"
    if regime == "live":
        out.update(level=0, action=ACTION_LIVE, level_since=ep["brand_date"], post_peak=False)
    else:
        high, last = ep["run_high"], pcb_verdict.get("last_close")
        out.update(level=3, action=ACTION_EXITED, level_since=ep["exit_date"],
                   # a new high after the exit means the peak was not behind us after all
                   post_peak=not ep["new_high_since_exit"],
                   peak_price=high, peak_date=ep["run_high_date"],
                   drawdown_pct=round((last / high - 1) * 100, 2) if high and last else None)
    return out
