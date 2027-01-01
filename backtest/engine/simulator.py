"""Daily event-loop simulator implementing RULEBOOK v1.1 verbatim.

Clock:  Rules 1 & 4 on DAILY closes; Rules 2 & 3 + regime gate on FRIDAY
closes; ranking entries/exits at MONTHLY month-end scores.
Execution: signals computed on close t, filled at close t+1, costs per side.
Tax: German Abgeltungsteuer on realized gains, Aktien loss pot, settled
annually. Phase: INITIAL (<+150% since entry) vs RIDER (>=+150%).
Anchor: max daily close since entry / fast-lane re-entry / last trim.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from config import Config


@dataclass
class Position:
    shares: float
    entry_px: float           # avg fill (incl. nothing; costs tracked in basis)
    basis_px: float           # avg fill incl. buy costs (tax basis)
    entry_date: pd.Timestamp
    entry_qqq: float
    anchor: float
    max_px: float = np.nan        # high-water close since ENTRY (never reset)
    trim_armed: bool = True
    missing_days: int = 0
    last_px: float = np.nan


@dataclass
class ExitRecord:
    exec_date: pd.Timestamp
    trigger_px: float
    weight_at_exit: float
    reason: str
    streak: int = 0


def _month_end_set(scores: dict) -> set:
    return set(scores.keys())


def run_backtest(w_adj: pd.DataFrame, qqq: pd.Series, scores: dict,
                 cfg: Config, start=None, end=None, label="run",
                 rulebook: bool = True) -> dict:
    """w_adj: daily adjusted closes (date x symbol). qqq: adjusted series.
    scores: {month_end -> df[score, rank_pct, eligible, screen_ok, sector,
    ann_vol, *_z]}. rulebook=False ablates rules 1-5 (pure monthly ranking)."""
    idx = w_adj.index
    if start:
        idx = idx[idx >= pd.Timestamp(start)]
    if end:
        idx = idx[idx <= pd.Timestamp(end)]
    qqq = qqq.reindex(w_adj.index).ffill()
    qqq_ma = qqq.rolling(cfg.gate_ma_window).mean()
    qqq_runmax = qqq.cummax()

    score_dates = sorted(scores.keys())
    me_set = _month_end_set(scores)

    cash = 1_000_000.0
    positions: dict[str, Position] = {}
    pending: list[dict] = []          # orders to execute next trading day
    exit_watch: dict[str, ExitRecord] = {}
    fastlane_log: dict[str, list] = {}
    gate_scale = 1.0
    year_realized = 0.0
    loss_carry = 0.0
    tax_paid = 0.0

    eq_dates, eq_vals, eq_scale = [], [], []
    eq_expo, eq_npos, snapshots = [], [], {}
    trades = []
    latest_scores = None

    def equity_mark(d):
        v = cash
        for t, p in positions.items():
            px = w_adj.at[d, t] if t in w_adj.columns else np.nan
            if not np.isfinite(px):
                px = p.last_px
            v += p.shares * (px if np.isfinite(px) else 0.0)
        return v

    def queue(symbol, kind, reason, frac=None, weight=None):
        pending.append(dict(symbol=symbol, kind=kind, reason=reason,
                            frac=frac, weight=weight))

    cost = cfg.cost_bps_side / 1e4
    prev_year = idx[0].year if len(idx) else None

    for d in idx:
        row_has = w_adj.columns  # column presence
        # ---------- 1) execute pending orders at today's close ----------
        nonlocal_eq = equity_mark(d)
        still = []
        for o in pending:
            t = o["symbol"]
            px = w_adj.at[d, t] if t in row_has else np.nan
            if not np.isfinite(px):
                # cannot fill today; retry up to 5 days then drop/force
                o["age"] = o.get("age", 0) + 1
                if o["age"] <= 5:
                    still.append(o)
                elif o["kind"] == "sell" and t in positions:
                    p = positions[t]
                    fill = p.last_px if np.isfinite(p.last_px) else 0.0
                    proceeds = p.shares * fill * (1 - cost)
                    realized = proceeds - p.shares * p.basis_px
                    cash += proceeds
                    year_realized += realized
                    trades.append((d, t, "sell", p.shares, fill,
                                   proceeds, o["reason"] + "_stale", realized))
                    del positions[t]
                continue
            if o["kind"] == "sell" and t in positions:
                p = positions[t]
                sh = p.shares * (o["frac"] if o["frac"] else 1.0)
                proceeds = sh * px * (1 - cost)
                realized = proceeds - sh * p.basis_px
                cash += proceeds
                year_realized += realized
                trades.append((d, t, "sell", sh, px, proceeds,
                               o["reason"], realized))
                if o["frac"] and o["frac"] < 1.0:
                    p.shares -= sh
                    if cfg.anchor_reset_on_trim and o["reason"] == "trim":
                        p.anchor = px
                        p.trim_armed = False
                else:
                    wex = (p.shares * px) / max(nonlocal_eq, 1e-9)
                    if o["reason"] in ("rule1_abs", "rule2_rot", "rule3_alpha") \
                            and rulebook:
                        trig = o.get("trigger_px", px)
                        exit_watch[t] = ExitRecord(d, trig, min(wex, cfg.entry_cap),
                                                   o["reason"])
                    del positions[t]
            elif o["kind"] == "buy":
                wgt = o["weight"]
                val = wgt * nonlocal_eq
                val = min(val, cash)
                if val <= 0:
                    continue
                sh = val / (px * (1 + cost))
                cash -= val
                if t in positions:
                    p = positions[t]
                    tot = p.shares + sh
                    p.basis_px = (p.shares * p.basis_px + sh * px * (1 + cost)) / tot
                    p.entry_px = (p.shares * p.entry_px + sh * px) / tot
                    p.shares = tot
                else:
                    positions[t] = Position(
                        shares=sh, entry_px=px, basis_px=px * (1 + cost),
                        entry_date=d, entry_qqq=qqq.at[d],
                        anchor=px, max_px=px, trim_armed=True, last_px=px)
                trades.append((d, t, "buy", sh, px, val, o["reason"], 0.0))
                if o["reason"] == "fastlane":
                    fastlane_log.setdefault(t, []).append(d)
                    exit_watch.pop(t, None)
        pending = still

        # ---------- 2) daily rule evaluation (signals for t+1) ----------
        eq = equity_mark(d)
        is_friday = d.weekday() == 4
        q = qqq.at[d]
        q_ok = np.isfinite(q) and np.isfinite(qqq_ma.at[d]) and q >= qqq_ma.at[d]

        if not rulebook:
            # price bookkeeping only (ablation): keep last price / delisting
            for t, p in list(positions.items()):
                px = w_adj.at[d, t] if t in row_has else np.nan
                if not np.isfinite(px):
                    p.missing_days += 1
                    if p.missing_days == 5:
                        queue(t, "sell", "delisted", frac=1.0)
                    continue
                p.missing_days = 0
                p.last_px = px
                if not np.isfinite(p.max_px) or px > p.max_px:
                    p.max_px = px
        if rulebook:
            for t, p in list(positions.items()):
                px = w_adj.at[d, t] if t in row_has else np.nan
                if not np.isfinite(px):
                    p.missing_days += 1
                    if p.missing_days == 5:
                        queue(t, "sell", "delisted", frac=1.0)
                    continue
                p.missing_days = 0
                p.last_px = px
                if px > p.anchor:
                    p.anchor = px
                    p.trim_armed = True
                if not np.isfinite(p.max_px) or px > p.max_px:
                    p.max_px = px
                ret = px / p.entry_px - 1.0
                # RIDER latches at the high-water mark: "won +150% already"
                rider = (p.max_px / p.entry_px - 1.0) >= cfg.rider_gain
                dd_own = px / p.anchor - 1.0
                # Rule 1 — absolute, daily
                if dd_own <= -cfg.exit_dd:
                    queue(t, "sell", "rule1_abs", frac=1.0)
                    pending[-1]["trigger_px"] = p.anchor * (1 - cfg.exit_dd)
                    continue
                # Rule 4 — trim, daily, riders only
                wgt = p.shares * px / max(eq, 1e-9)
                if rider and wgt >= cfg.trim_weight_gate and p.trim_armed \
                        and dd_own <= -cfg.trim_dd:
                    queue(t, "sell", "trim", frac=cfg.trim_fraction)
                    p.trim_armed = False      # disarm at signal; reset at fill
                    continue
                if is_friday:
                    qdd = q / qqq_runmax.at[d] - 1.0
                    excess = (qdd - dd_own) * 100.0
                    # Rule 2 — rot, Friday, any phase
                    if excess >= cfg.excess_exit:
                        queue(t, "sell", "rule2_rot", frac=1.0)
                        pending[-1]["trigger_px"] = px
                        continue
                    # Rule 3 — alpha stop, Friday, initial phase only
                    if not rider and ret < 0:
                        alpha = (ret - (q / p.entry_qqq - 1.0)) * 100.0
                        if alpha <= -cfg.alpha_stop:
                            queue(t, "sell", "rule3_alpha", frac=1.0)
                            pending[-1]["trigger_px"] = px

            # ---------- 3) fast-lane watch (daily) ----------
            drop = []
            for t, rec in exit_watch.items():
                age = (d - rec.exec_date).days
                if age > cfg.fastlane_days:
                    drop.append(t)
                    continue
                if t in positions:
                    continue
                n12m = sum(1 for x in fastlane_log.get(t, [])
                           if (d - x).days <= 365)
                if n12m >= cfg.fastlane_max_per_year:
                    drop.append(t)
                    continue
                px = w_adj.at[d, t] if t in row_has else np.nan
                if not np.isfinite(px):
                    continue
                rec.streak = rec.streak + 1 if px > rec.trigger_px else 0
                if rec.streak >= cfg.fastlane_hold_closes:
                    if cfg.fastlane_requires_market and not q_ok:
                        continue
                    pill_ok = True
                    if latest_scores is not None and t in latest_scores.index:
                        rz = latest_scores.at[t, "revisions_z"]
                        qz = latest_scores.at[t, "quality_z"]
                        pill_ok = (not np.isfinite(rz) or rz >= 0) and \
                                  (not np.isfinite(qz) or qz >= 0)
                    elif latest_scores is not None:
                        pill_ok = False     # dropped out of universe = no
                    if pill_ok:
                        queue(t, "buy", "fastlane",
                              weight=rec.weight_at_exit * gate_scale)
            for t in drop:
                exit_watch.pop(t, None)

        # ---------- 4) regime gate (Friday) ----------
        if cfg.gate_enabled and is_friday and np.isfinite(qqq_ma.at[d]):
            target = 1.0 if q_ok else cfg.risk_off_scale
            if target != gate_scale:
                ratio = target / gate_scale
                for t in positions:
                    if ratio < 1.0:
                        queue(t, "sell", "gate", frac=1.0 - ratio)
                    else:
                        px = w_adj.at[d, t] if t in row_has else np.nan
                        if np.isfinite(px):
                            wgt = positions[t].shares * px / max(eq, 1e-9)
                            queue(t, "buy", "gate", weight=wgt * (ratio - 1.0))
                gate_scale = target

        # ---------- 5) monthly rebalance ----------
        if d in me_set:
            sc = scores[d]
            latest_scores = sc
            held = set(positions)
            # hold-band exits (initial phase only)
            for t in held:
                p = positions[t]
                px = p.last_px
                hw = p.max_px if np.isfinite(p.max_px) else p.last_px
                hw_ret = hw / p.entry_px - 1.0 if np.isfinite(hw) else 0.0
                if rulebook and hw_ret >= cfg.rider_gain:
                    continue                      # riders exempt from rank exits
                in_band = (t in sc.index and np.isfinite(sc.at[t, "rank_pct"])
                           and sc.at[t, "rank_pct"] <= cfg.hold_percentile)
                if not in_band:
                    queue(t, "sell", "rank_exit", frac=1.0)
            queued_sells = {o["symbol"] for o in pending
                            if o["kind"] == "sell" and (o["frac"] or 1.0) >= 1.0}
            queued_buys = {o["symbol"] for o in pending if o["kind"] == "buy"}
            n_after = len(held - queued_sells) + len(queued_buys - held)
            slots = cfg.top_n - n_after
            if slots > 0:
                cand = sc[(sc["eligible"]) & (sc["screen_ok"])
                          & (sc["rank_pct"] <= cfg.entry_percentile)]
                cand = cand.sort_values("rank_pct")
                # current sector weights
                secw = {}
                for t, p in positions.items():
                    if t in queued_sells or not np.isfinite(p.last_px):
                        continue
                    s = sc.at[t, "sector"] if t in sc.index else "Unknown"
                    secw[s] = secw.get(s, 0.0) + p.shares * p.last_px / max(eq, 1e-9)
                for t in cand.index:
                    if slots <= 0:
                        break
                    if t in held or t in queued_buys:
                        continue
                    s = cand.at[t, "sector"]
                    if secw.get(s, 0.0) + cfg.entry_weight > cfg.sector_soft_cap:
                        continue
                    queue(t, "buy", "entry",
                          weight=min(cfg.entry_weight, cfg.entry_cap) * gate_scale)
                    secw[s] = secw.get(s, 0.0) + cfg.entry_weight
                    slots -= 1

        # ---------- 6) year-end tax settlement ----------
        if cfg.tax_enabled and d.year != prev_year:
            taxable = year_realized + loss_carry
            if taxable > 0:
                tax = cfg.tax_rate * taxable
                cash -= tax
                tax_paid += tax
                loss_carry = 0.0
            else:
                loss_carry = taxable
            year_realized = 0.0
            prev_year = d.year

        eq_dates.append(d)
        ev = equity_mark(d)
        eq_vals.append(ev)
        eq_scale.append(gate_scale)
        eq_expo.append(1.0 - cash / ev if ev > 0 else 0.0)
        eq_npos.append(len(positions))
        if d in me_set and ev > 0:
            snapshots[d] = sorted(
                ((t, p.shares * (p.last_px if np.isfinite(p.last_px) else 0.0)
                  / ev) for t, p in positions.items()),
                key=lambda x: -x[1])

    equity = pd.Series(eq_vals, index=pd.DatetimeIndex(eq_dates), name=label)
    tr = pd.DataFrame(trades, columns=["date", "symbol", "side", "shares",
                                       "px", "value", "reason", "realized"])
    return dict(equity=equity, trades=tr, tax_paid=tax_paid,
                gate=pd.Series(eq_scale, index=equity.index),
                exposure=pd.Series(eq_expo, index=equity.index),
                npos=pd.Series(eq_npos, index=equity.index),
                snapshots=snapshots,
                positions=positions, label=label)


# ---------------------------------------------------------------- metrics

def metrics(equity: pd.Series, bench: pd.Series, label="") -> dict:
    e = equity.dropna()
    if len(e) < 60:
        return {}
    r = e.pct_change().dropna()
    b = bench.reindex(e.index).ffill().pct_change().reindex(r.index).fillna(0)
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    cagr = (e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1
    bcagr = ((1 + b).prod()) ** (1 / yrs) - 1
    dd = (e / e.cummax() - 1).min()
    alpha_d = r - b
    ir = alpha_d.mean() / alpha_d.std(ddof=0) * np.sqrt(252) \
        if alpha_d.std(ddof=0) > 0 else np.nan
    return dict(label=label, years=round(yrs, 1),
                cagr=round(cagr * 100, 1), bench_cagr=round(bcagr * 100, 1),
                alpha_pa=round((cagr - bcagr) * 100, 1),
                vol=round(r.std(ddof=0) * np.sqrt(252) * 100, 1),
                sharpe=round(r.mean() / r.std(ddof=0) * np.sqrt(252), 2)
                if r.std(ddof=0) > 0 else np.nan,
                max_dd=round(dd * 100, 1), ir_vs_bench=round(ir, 2))
