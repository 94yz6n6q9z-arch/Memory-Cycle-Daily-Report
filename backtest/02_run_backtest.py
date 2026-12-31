"""STAGE 2 — run the walk-forward backtest against the local cache.

    !python 02_run_backtest.py --cache /content/drive/MyDrive/growth-engine-data

Runs the full engine (monthly 5-pillar ranking + Rulebook v1.1 daily rules)
plus ablations, reports metrics split by validation window, and writes
results/ (summary.txt to paste back, equity curves, trade log).

    --synthetic        validate plumbing on generated data (no API needed)
    --no-gate          ablation: regime gate off
    --no-tax           pre-tax only
    --start/--end      override window
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import Config  # noqa: E402
from engine.panel import build_scores, prepare_fundamentals, prepare_grades  # noqa: E402
from engine.simulator import metrics, run_backtest  # noqa: E402


def read_shards(cache, name, symbols=None, columns=None):
    d = os.path.join(cache, name)
    if not os.path.isdir(d):
        return None
    files = sorted(f for f in os.listdir(d) if f.endswith(".parquet"))
    if not files:
        return None
    parts = []
    for f in files:
        df = pd.read_parquet(os.path.join(d, f), columns=columns)
        if symbols is not None and "symbol" in df.columns:
            df = df[df["symbol"].isin(symbols)]
        if len(df):
            parts.append(df)
    return pd.concat(parts, ignore_index=True) if parts else None


def load_cache(cache, cfg):
    sp = os.path.join(cache, "survivors.parquet")
    surv = set(pd.read_parquet(sp)["symbol"]) if os.path.exists(sp) else None
    px_full = read_shards(cache, "prices_full", symbols=surv,
                          columns=["symbol", "date", "close", "volume"])
    px_adj = read_shards(cache, "prices_adj", symbols=surv)
    inc = read_shards(cache, "inc_q")
    bs = read_shards(cache, "bs_q")
    cf = read_shards(cache, "cf_q")
    splits = read_shards(cache, "splits")
    grades = read_shards(cache, "grades")
    profiles = pd.read_parquet(os.path.join(cache, "profiles.parquet")) \
        if os.path.exists(os.path.join(cache, "profiles.parquet")) else None
    bench = {}
    for b in (cfg.benchmark, cfg.secondary_benchmark):
        p = os.path.join(cache, f"bench_{b}.parquet")
        if os.path.exists(p):
            df = pd.read_parquet(p)
            col = "adjClose" if "adjClose" in df.columns else "close"
            bench[b] = (df.assign(date=pd.to_datetime(df["date"]))
                        .set_index("date")[col].astype(float).sort_index())
    for df in (px_full, px_adj):
        if df is not None:
            df["date"] = pd.to_datetime(df["date"])
    # (full-price panel already restricted to survivors at shard read)
    missing = [n for n, v in [("prices_full", px_full), ("prices_adj", px_adj),
                              ("inc_q", inc), ("bs_q", bs), ("cf_q", cf)]
               if v is None]
    if missing:
        sys.exit(f"cache incomplete, missing: {missing} — run 01_build_cache.py")
    return px_full, px_adj, inc, bs, cf, splits, grades, profiles, bench


def yearly_table(equity, bench):
    r = equity.pct_change()
    b = bench.reindex(equity.index).ffill().pct_change()
    ye = ((1 + r).groupby(equity.index.year).prod() - 1) * 100
    yb = ((1 + b).groupby(equity.index.year).prod() - 1) * 100
    out = pd.DataFrame({"strategy_%": ye.round(1), "qqq_%": yb.round(1)})
    out["alpha_%"] = (out["strategy_%"] - out["qqq_%"]).round(1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=Config.cache_dir)
    ap.add_argument("--out", default="results")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--no-tax", action="store_true")
    ap.add_argument("--no-rulebook", action="store_true",
                    help="ablation: monthly ranking only, rules 1-5 off")
    ap.add_argument("--start", default=None)
    ap.add_argument("--end", default=None)
    ap.add_argument("--min-universe", type=int, default=None)
    args = ap.parse_args()

    cfg = Config(cache_dir=args.cache)
    if args.min_universe:
        cfg.min_universe = args.min_universe
    if args.no_gate:
        cfg.gate_enabled = False
    if args.no_tax:
        cfg.tax_enabled = False

    if args.synthetic:
        from tests.synthetic_cache import make_synthetic_cache
        args.cache = make_synthetic_cache("/tmp/ge_syn_cache")
        cfg.min_adv_usd, cfg.survivor_adv_usd = 1e5, 1e5
        cfg.min_price = 1.0

    px_full, px_adj, inc, bs, cf, splits, grades, profiles, bench = \
        load_cache(args.cache, cfg)

    print("preparing fundamentals (PIT, TTM, split-adjusted)...")
    fund = prepare_fundamentals(inc, bs, cf, splits, cfg)
    gl = prepare_grades(grades, cfg)

    print("building monthly score panels...")
    scores = build_scores(px_full, px_adj, fund, gl, profiles, cfg,
                          start=args.start, end=args.end)
    if not scores:
        sys.exit("no score dates produced — check cache coverage")
    sd = sorted(scores)
    print(f"  {len(sd)} monthly panels: {sd[0].date()} -> {sd[-1].date()}; "
          f"median universe {int(np.median([len(v) for v in scores.values()]))}")

    col = next((c for c in ("adjClose", "close", "price", "adjclose")
                if c in px_adj.columns), None)
    if col is None:
        sys.exit(f"no price column in prices_adj (have {list(px_adj.columns)[:8]})")
    w_adj = px_adj.pivot_table(index="date", columns="symbol", values=col,
                               aggfunc="last").sort_index()
    qqq = bench.get(cfg.benchmark)
    if qqq is None:
        sys.exit("QQQ benchmark missing from cache")
    qqq = qqq.reindex(w_adj.index).ffill()

    start = args.start or (sd[0] + pd.Timedelta(days=1))
    end = args.end or w_adj.index[-1]

    print("running simulator (rulebook v1.1)...")
    res = run_backtest(w_adj, qqq, scores, cfg, start, end, "rulebook",
                       rulebook=not args.no_rulebook)
    print("running ablation (ranking only, no rules)...")
    abl = run_backtest(w_adj, qqq, scores, cfg, start, end, "no_rules",
                       rulebook=False)

    os.makedirs(args.out, exist_ok=True)
    lines = ["GROWTH ENGINE BACKTEST — summary (paste back into chat)",
             f"period: {res['equity'].index[0].date()} -> "
             f"{res['equity'].index[-1].date()}   tax={'on' if cfg.tax_enabled else 'off'}"
             f"  gate={'on' if cfg.gate_enabled else 'off'}"]

    windows = [("FULL", None, None), ("develop", *cfg.develop),
               ("validate", *cfg.validate), ("final(2023+)", *cfg.final_test)]
    rows = []
    for name, a, b in windows:
        e = res["equity"]
        if a:
            e = e[(e.index >= a) & (e.index <= b)]
        q = qqq
        m = metrics(e, q, name)
        if m:
            rows.append(m)
    lines.append("\n" + pd.DataFrame(rows).to_string(index=False))

    m_abl = metrics(abl["equity"], qqq, "ablation_no_rules")
    if m_abl:
        lines.append("\nablation (no rulebook): "
                     + ", ".join(f"{k}={v}" for k, v in m_abl.items()
                                 if k != "label"))

    tr = res["trades"]
    if len(tr):
        att = (tr[tr["side"] == "sell"].groupby("reason")
               .agg(n=("realized", "size"), pnl=("realized", "sum"))
               .sort_values("pnl"))
        att["pnl"] = (att["pnl"] / 1e4).round(1)
        lines.append("\nexit/trim attribution (pnl in % of 1M start):\n"
                     + att.to_string())
        lines.append(f"\ntrades: {len(tr)}  tax paid: "
                     f"{res['tax_paid'] / 1e4:.1f}% of start capital")
    lines.append("\nyearly (strategy vs QQQ):\n"
                 + yearly_table(res["equity"], qqq).to_string())

    txt = "\n".join(lines)
    print("\n" + "=" * 70 + "\n" + txt)
    with open(os.path.join(args.out, "summary.txt"), "w") as f:
        f.write(txt)
    res["equity"].to_frame().join(abl["equity"]).to_csv(
        os.path.join(args.out, "equity_curves.csv"))
    tr.to_csv(os.path.join(args.out, "trades.csv"), index=False)
    print(f"\nwrote {args.out}/summary.txt, equity_curves.csv, trades.csv")


if __name__ == "__main__":
    main()
