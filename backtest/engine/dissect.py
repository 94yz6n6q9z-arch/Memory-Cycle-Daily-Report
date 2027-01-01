"""Performance dissection: where does the strategy win or lose vs QQQ?

All functions return printable text blocks. Nothing here changes the
strategy; it only reads equity curves, trade logs and score panels.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def dd(e: pd.Series) -> pd.Series:
    return e / e.cummax() - 1.0


def basic(e: pd.Series, bench: pd.Series, label: str,
          exposure: pd.Series | None = None) -> dict:
    e = e.dropna()
    r = e.pct_change().dropna()
    b = bench.reindex(e.index).ffill().pct_change().reindex(r.index).fillna(0)
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    cagr = (e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1
    a = r - b
    out = dict(variant=label, cagr=round(cagr * 100, 1),
               vol=round(r.std(ddof=0) * np.sqrt(252) * 100, 1),
               max_dd=round(dd(e).min() * 100, 1),
               ir_vs_qqq=round(a.mean() / a.std(ddof=0) * np.sqrt(252), 2)
               if a.std(ddof=0) > 0 else np.nan)
    if exposure is not None:
        out["avg_invested"] = round(float(exposure.mean()) * 100, 0)
    return out


def episodes(bench: pd.Series, n: int = 7, min_depth: float = 0.12):
    """Peak-to-trough drawdown episodes of a series, deepest first."""
    d = dd(bench)
    v = bench.values
    peak = np.maximum.accumulate(v)
    is_high = v >= peak - 1e-12
    idx = bench.index
    eps, start = [], None
    for i in range(len(v)):
        if is_high[i]:
            if start is not None and i - start > 1:
                seg = d.iloc[start:i + 1]
                eps.append((idx[start], seg.idxmin(), idx[i], seg.min()))
            start = i
    if start is not None and start < len(v) - 1:
        seg = d.iloc[start:]
        eps.append((idx[start], seg.idxmin(), None, seg.min()))
    eps = [e for e in eps if e[3] <= -min_depth]
    return sorted(eps, key=lambda x: x[3])[:n]


def drawdown_compare(strat: pd.Series, bench: pd.Series) -> str:
    bench = bench.reindex(strat.index).ffill()
    rows = []
    for peak, trough, rec, depth in episodes(bench):
        s_pt = strat.loc[trough] / strat.loc[peak] - 1
        end = rec if rec is not None else strat.index[-1]
        s_win = strat.loc[peak:end]
        rows.append({"QQQ peak": peak.date(), "QQQ trough": trough.date(),
                     "QQQ_dd_%": round(depth * 100, 1),
                     "strat_same_dates_%": round(s_pt * 100, 1),
                     "strat_worst_dd_in_window_%":
                         round((s_win / s_win.cummax() - 1).min() * 100, 1)})
    a = pd.DataFrame(rows)
    a = a.sort_values("QQQ peak") if len(a) else a
    rows = []
    for peak, trough, rec, depth in episodes(strat):
        b_pt = bench.loc[trough] / bench.loc[peak] - 1
        rows.append({"strat peak": peak.date(), "strat trough": trough.date(),
                     "strat_dd_%": round(depth * 100, 1),
                     "QQQ_same_dates_%": round(b_pt * 100, 1),
                     "recovered": rec.date() if rec is not None else "not yet"})
    b = pd.DataFrame(rows)
    b = b.sort_values("strat peak") if len(b) else b
    und_s = (dd(strat) < -0.10).mean() * 100
    und_b = (dd(bench) < -0.10).mean() * 100
    return ("QQQ's deepest drawdowns, and what the strategy did:\n"
            + a.to_string(index=False)
            + "\n\nStrategy's deepest drawdowns, and what QQQ did:\n"
            + b.to_string(index=False)
            + f"\n\nshare of days more than 10% below own high: "
              f"strategy {und_s:.0f}%, QQQ {und_b:.0f}%")


def capture(strat: pd.Series, bench: pd.Series) -> str:
    m = pd.DataFrame({"s": strat, "b": bench.reindex(strat.index).ffill()})
    m = m.resample("ME").last().pct_change().dropna()
    up, dn = m[m["b"] > 0], m[m["b"] <= 0]
    lines = [f"months QQQ up: {len(up)}  avg QQQ {up['b'].mean()*100:.2f}%  "
             f"avg strategy {up['s'].mean()*100:.2f}%  "
             f"up-capture {up['s'].mean()/up['b'].mean()*100:.0f}%",
             f"months QQQ down: {len(dn)}  avg QQQ {dn['b'].mean()*100:.2f}%  "
             f"avg strategy {dn['s'].mean()*100:.2f}%  "
             f"down-capture {dn['s'].mean()/dn['b'].mean()*100:.0f}%"]
    big = m[m["b"] > m["b"].quantile(0.8)]
    lines.append(f"QQQ's best 20% of months: avg QQQ {big['b'].mean()*100:.2f}%"
                 f", avg strategy {big['s'].mean()*100:.2f}%")
    return "\n".join(lines)


def gate_split(strat: pd.Series, bench: pd.Series, gate: pd.Series) -> str:
    r = strat.pct_change()
    b = bench.reindex(strat.index).ffill().pct_change()
    g = gate.shift(1).reindex(strat.index)
    lines = []
    for name, mask in (("risk-on (full exposure)", g >= 0.999),
                       ("risk-off (gate at 50%)", g < 0.999)):
        n = int(mask.sum())
        if n < 20:
            continue
        sa = (1 + r[mask]).prod() ** (252 / n) - 1
        ba = (1 + b[mask]).prod() ** (252 / n) - 1
        lines.append(f"{name}: {n / len(g) * 100:.0f}% of days, strategy "
                     f"{sa*100:.1f}%/yr annualised, QQQ {ba*100:.1f}%/yr")
    return "\n".join(lines)


def round_trips(tr: pd.DataFrame) -> pd.DataFrame:
    out = []
    for sym, g in tr.sort_values("date").groupby("symbol", sort=False):
        sh = cost = real = bought = 0.0
        start, px0 = None, np.nan
        for r in g.itertuples():
            if r.side == "buy":
                if sh <= 1e-9:
                    start, cost, real, bought = r.date, 0.0, 0.0, 0.0
                    px0 = r.px
                sh += r.shares
                bought += r.shares
                cost += r.value
            else:
                sh -= r.shares
                real += r.realized
                if sh <= 1e-6 * max(bought, 1e-9):
                    if start is not None and cost > 0:
                        # price return first-entry -> final exit: independent
                        # of gate resizing (pnl keeps the money view)
                        out.append((sym, start, r.date, r.reason, cost,
                                    real, r.px / px0 - 1.0))
                    sh = 0.0
    return pd.DataFrame(out, columns=["symbol", "entry", "exit", "reason",
                                      "cost", "pnl", "ret"])


def trade_stats(tr: pd.DataFrame, w_ff: pd.DataFrame, qqq: pd.Series,
                start_cap: float = 1e6) -> str:
    rt = round_trips(tr)
    if rt.empty:
        return "no closed round trips"
    rt["days"] = (rt["exit"] - rt["entry"]).dt.days
    g = rt.groupby("reason").agg(
        n=("ret", "size"), win_pct=("ret", lambda s: (s > 0).mean() * 100),
        avg_ret_pct=("ret", lambda s: s.mean() * 100),
        median_ret_pct=("ret", lambda s: s.median() * 100),
        median_days=("days", "median"),
        pnl_pct_start=("pnl", lambda s: s.sum() / start_cap * 100)).round(1)
    lines = ["closed positions by exit reason (return = price change from "
             "first entry to final exit; pnl = money made, % of start capital):",
             g.sort_values("pnl_pct_start").to_string(),
             f"\nall closed positions: {len(rt)}, win rate "
             f"{(rt['ret'] > 0).mean()*100:.0f}%, avg {rt['ret'].mean()*100:.1f}%, "
             f"median {rt['ret'].median()*100:.1f}%, median hold "
             f"{rt['days'].median():.0f} days",
             f"positions closed at +100% or more: {(rt['ret'] >= 1.0).sum()}; "
             f"at +150% or more: {(rt['ret'] >= 1.5).sum()}"]
    tot = rt["pnl"].sum()
    top = rt.nlargest(10, "pnl")
    lines.append(f"total closed P&L {tot / start_cap * 100:.0f}% of start; "
                 f"top 10 trades contribute {top['pnl'].sum() / start_cap * 100:.0f}%")
    lines.append("top 10 trades:\n" + top.assign(
        ret_pct=(top["ret"] * 100).round(0),
        pnl_pct_start=(top["pnl"] / start_cap * 100).round(1),
        entry=top["entry"].dt.date, exit=top["exit"].dt.date)[
        ["symbol", "entry", "exit", "reason", "ret_pct", "pnl_pct_start"]]
        .to_string(index=False))

    # what the stock did AFTER we sold it (6 months), vs QQQ
    idx = w_ff.index
    pos = {d: i for i, d in enumerate(idx)}
    q = qqq.reindex(idx).ffill()
    rows = []
    for r in rt.itertuples():
        i = pos.get(r.exit)
        if i is None or r.symbol not in w_ff.columns:
            continue
        for h in (63, 126):
            if i + h < len(idx):
                p0, p1 = w_ff.iat[i, w_ff.columns.get_loc(r.symbol)], \
                    w_ff.iat[i + h, w_ff.columns.get_loc(r.symbol)]
                if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                    rows.append((r.reason, h, p1 / p0 - 1,
                                 q.iat[i + h] / q.iat[i] - 1))
    if rows:
        a = pd.DataFrame(rows, columns=["reason", "h", "stock", "qqq"])
        a["excess"] = a["stock"] - a["qqq"]
        t = a.groupby(["reason", "h"]).agg(
            n=("stock", "size"),
            stock_after_pct=("stock", lambda s: s.mean() * 100),
            qqq_after_pct=("qqq", lambda s: s.mean() * 100),
            beat_qqq_pct=("excess", lambda s: (s > 0).mean() * 100)).round(1)
        lines.append("\nafter we sold: the stock's average move over the next "
                     "63 / 126 trading days vs QQQ:\n" + t.to_string())
    return "\n".join(lines)


def selection_test(scores: dict, w_ff: pd.DataFrame, qqq: pd.Series) -> str:
    """Does the ranking pick winners? Next-month return of the top bucket,
    before any portfolio rules, costs, gate or tax."""
    dates = sorted(scores)
    cols = [("composite", "score"), ("momentum", "momentum_z"),
            ("revisions", "revisions_z"), ("growth", "growth_z"),
            ("quality", "quality_z"), ("value", "value_z")]
    q = qqq.reindex(w_ff.index).ffill()
    rec = []
    for d0, d1 in zip(dates[:-1], dates[1:]):
        sc = scores[d0]
        sc = sc[sc["eligible"]]
        if len(sc) < 50:
            continue
        fwd = (w_ff.loc[d1] / w_ff.loc[d0] - 1).reindex(sc.index)
        row = {"date": d1, "universe_avg": fwd.mean(),
               "QQQ": q.loc[d1] / q.loc[d0] - 1}
        for name, c in cols:
            s = sc[c].dropna()
            if len(s) < 50:
                continue
            k3 = max(int(len(s) * 0.03), 5)
            row[f"{name}_top3%"] = fwd.reindex(s.nlargest(k3).index).mean()
            if name == "composite":
                k10 = max(int(len(s) * 0.10), 10)
                row["composite_top10%"] = fwd.reindex(s.nlargest(k10).index).mean()
                row["composite_bottom10%"] = fwd.reindex(s.nsmallest(k10).index).mean()
        rec.append(row)
    if not rec:
        return "not enough data for the selection test"
    m = pd.DataFrame(rec).set_index("date")

    def ann(x):
        x = x.dropna()
        return ((1 + x).prod() ** (12 / len(x)) - 1) * 100 if len(x) else np.nan

    spans = [("full", m.index.min(), m.index.max()),
             ("2001-2011", "2001-01-01", "2011-12-31"),
             ("2012-2019", "2012-01-01", "2019-12-31"),
             ("2020-2026", "2020-01-01", "2026-12-31")]
    out = {}
    for name, a, b in spans:
        sub = m.loc[a:b]
        if len(sub) >= 12:
            out[name] = sub.apply(ann).round(1)
    t = pd.DataFrame(out)
    hit = (m["composite_top3%"] > m["QQQ"]).mean() * 100
    return ("annualised next-month return of each bucket, % per year "
            "(equal-weight, monthly rebalanced, no costs/tax/rules):\n"
            + t.to_string()
            + f"\n\ncomposite top-3% beat QQQ in {hit:.0f}% of months "
              f"({len(m)} months)")


def holdings(snapshots: dict, when: list[str], k: int = 12) -> str:
    dates = sorted(snapshots)
    lines = []
    for w in when:
        cand = [d for d in dates if d <= pd.Timestamp(w)]
        if not cand:
            continue
        d = cand[-1]
        if lines and lines[-1].startswith(str(d.date())):
            continue
        snap = snapshots[d]
        lines.append(f"{d.date()} ({len(snap)} positions): " + ", ".join(
            f"{t} {wt*100:.0f}%" for t, wt in snap[:k]))
    return "\n".join(lines)
