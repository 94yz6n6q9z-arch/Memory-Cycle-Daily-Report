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
    ap.add_argument("--three-tests", action="store_true",
                    help="pre-declared tests, judged on 2001-2022 only")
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
    os.makedirs(args.out, exist_ok=True)

    from dataclasses import replace
    from engine import dissect as D

    if args.three_tests:
        # Pre-declared tests. Judged on 2001-2022 ONLY (end fixed below);
        # 2023+ is not computed. No capital-gains tax, no gate.
        t_end = "2022-12-31"
        no_growth = {"momentum": 0.25, "revisions": 0.25, "quality": 0.20,
                     "value": 0.10, "growth": 0.0}
        off = dict(tax_enabled=False, gate_enabled=False)
        print("building scores without the growth pillar ...")
        sc_ng = build_scores(px_full, px_adj, fund, gl, profiles, cfg,
                             end=t_end, weights=no_growth)
        cfg300 = replace(cfg, max_universe=300)
        print("building scores for the 300 most liquid stocks ...")
        sc_300 = build_scores(px_full, px_adj, fund, gl, profiles, cfg300,
                              end=t_end, weights=no_growth)
        stop50 = dict(exit_dd=0.50, excess_exit=1e9, alpha_stop=1e9,
                      rider_gain=1e9, fastlane_days=-1, trim_weight_gate=9.0)
        tests = [
            ("0 reference: ranking only, all five pillars",
             scores, replace(cfg, **off), False),
            ("1 ranking only, no growth pillar",
             sc_ng, replace(cfg, **off), False),
            ("2 same, 300 most liquid (entry top 10%, hold top 20%)",
             sc_300, replace(cfg300, entry_percentile=0.10,
                             hold_percentile=0.20, **off), False),
            ("3 test 1 + stop at -50% from peak",
             sc_ng, replace(cfg, **off, **stop50), True),
        ]
        w_ff = w_adj.ffill(limit=25)
        rows, notes = [], []
        for name, sc, c, rb in tests:
            print(f"running: {name} ...")
            r = run_backtest(w_adj, qqq, sc, c, start, t_end, name, rulebook=rb)
            e = r["equity"]
            q = qqq.reindex(e.index).ffill()
            for wn, a, b in [("2001-2022", "2001-01-01", t_end),
                             ("2001-2011", "2001-01-01", "2011-12-31"),
                             ("2012-2022", "2012-01-01", t_end)]:
                es = e[(e.index >= a) & (e.index <= b)]
                m = D.basic(es, qqq, name)
                qb = D.basic(q.loc[es.index], q.loc[es.index], "q")
                rows.append({"test": name[:1], "window": wn,
                             "cagr": m["cagr"], "qqq_cagr": qb["cagr"],
                             "gap": round(m["cagr"] - qb["cagr"], 1),
                             "max_dd": m["max_dd"], "qqq_max_dd": qb["max_dd"],
                             "vol": m["vol"]})
            rt = D.round_trips(r["trades"])
            top = rt.nlargest(10, "pnl") if len(rt) else rt
            notes.append(
                f"{name}: avg invested {r['exposure'].mean()*100:.0f}%, avg "
                f"positions {r['npos'].mean():.1f}, closed trades {len(rt)}, "
                f"win rate {(rt['ret'] > 0).mean()*100:.0f}%, top-10 trades = "
                f"{top['pnl'].sum() / max(rt['pnl'].sum(), 1e-9) * 100:.0f}% of "
                f"closed profit; biggest: " + ", ".join(
                    f"{x.symbol} {x.ret*100:.0f}%" for x in top.head(5).itertuples())
                + f"; stop exits: {(rt['reason'] == 'rule1_abs').sum()}")
        txt = ("GROWTH ENGINE — THREE TESTS (2001-2022 only; no tax, no gate; "
               f"costs {cfg.cost_bps_side:.0f} bps/side)\n"
               + pd.DataFrame(rows).to_string(index=False) + "\n\n"
               + "\n".join(notes) + "\n\nselection check, no-growth scores:\n"
               + D.selection_test(sc_ng, w_ff, qqq)
               + "\n\nselection check, 300 most liquid:\n"
               + D.selection_test(sc_300, w_ff, qqq))
        print("\n" + "=" * 70 + "\n" + txt + "\n" + "=" * 70 + " END")
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "three_tests.txt"), "w") as f:
            f.write(txt)
        return

    # ---- variants: Swiss private investor = no capital-gains tax ----
    base_cfg = replace(cfg, tax_enabled=False)
    variants = [
        ("A rulebook + gate (base)", base_cfg, True),
        ("B rulebook, no gate", replace(base_cfg, gate_enabled=False), True),
        ("C ranking only + gate", base_cfg, False),
        ("D ranking only, no gate", replace(base_cfg, gate_enabled=False), False),
        ("E base with German tax", replace(base_cfg, tax_enabled=True), True),
    ]
    runs = {}
    for name, c, rb in variants:
        print(f"running variant: {name} ...")
        runs[name] = run_backtest(w_adj, qqq, scores, c, start, end, name,
                                  rulebook=rb)
    res = runs["A rulebook + gate (base)"]
    eq = res["equity"]
    qq = qqq.reindex(eq.index).ffill()
    w_ff = w_adj.ffill(limit=25)

    L = ["GROWTH ENGINE — PERFORMANCE DISSECTION",
         f"period: {eq.index[0].date()} -> {eq.index[-1].date()}  "
         f"(no capital-gains tax = Swiss private investor; costs "
         f"{cfg.cost_bps_side:.0f} bps/side)"]

    rows = [D.basic(r["equity"], qqq, n, r["exposure"]) for n, r in runs.items()]
    qrow = D.basic(qq, qq, "QQQ buy & hold")
    qrow["ir_vs_qqq"] = np.nan
    rows.append(qrow)
    L.append("\n[1] VARIANTS (what each layer adds or costs)\n"
             + pd.DataFrame(rows).to_string(index=False))
    L.append("tax paid in variant E: "
             f"{runs['E base with German tax']['tax_paid'] / 1e4:.0f}% of start capital")

    wrows = []
    for name, a, b in [("develop 2007-2017", *cfg.develop),
                       ("validate 2018-2022", *cfg.validate),
                       ("final 2023+", *cfg.final_test)]:
        e = eq[(eq.index >= a) & (eq.index <= b)]
        if len(e) > 60:
            m = D.basic(e, qqq, name)
            qb = D.basic(qq.loc[e.index], qq.loc[e.index], "q")
            m["qqq_cagr"], m["qqq_max_dd"] = qb["cagr"], qb["max_dd"]
            wrows.append(m)
    L.append("\n[2] BASE VARIANT BY WINDOW\n"
             + pd.DataFrame(wrows).to_string(index=False))

    L.append("\n[3] DRAWDOWNS vs QQQ (base variant)\n"
             + D.drawdown_compare(eq, qqq))
    L.append("\n[4] UP / DOWN CAPTURE (monthly, base variant)\n"
             + D.capture(eq, qqq))
    L.append("\n[5] EXPOSURE (base variant)\n"
             f"average invested share {res['exposure'].mean()*100:.0f}%, "
             f"average positions {res['npos'].mean():.1f} of {cfg.top_n}, "
             f"days with a full book {(res['npos'] >= cfg.top_n).mean()*100:.0f}%\n"
             + D.gate_split(eq, qqq, res["gate"]))
    yr = res["exposure"].groupby(res["exposure"].index.year).mean() * 100
    L.append("invested share by year: " + ", ".join(
        f"{y}:{v:.0f}" for y, v in yr.items()))

    L.append("\n[6] DOES THE RANKING PICK WINNERS? (before any rules)\n"
             + D.selection_test(scores, w_ff, qqq))

    L.append("\n[7] TRADES (base variant)\n"
             + D.trade_stats(res["trades"], w_ff, qqq))
    L.append("\n[7b] TRADES (variant D: ranking only, no gate)\n"
             + D.trade_stats(runs["D ranking only, no gate"]["trades"],
                             w_ff, qqq))

    L.append("\n[8] HOLDINGS SNAPSHOTS (base variant)\n"
             + D.holdings(res["snapshots"],
                          ["2008-06-30", "2012-12-31", "2017-12-31",
                           "2020-12-31", "2022-12-31", "2023-06-30",
                           "2023-12-31", "2024-12-31", "2026-12-31"]))

    L.append("\n[9] YEARLY (base variant vs QQQ)\n"
             + yearly_table(eq, qqq).to_string())

    txt = "\n".join(L)
    print("\n" + "=" * 70 + "\n" + txt + "\n" + "=" * 70 + " END")
    with open(os.path.join(args.out, "summary.txt"), "w") as f:
        f.write(txt)
    pd.DataFrame({n: r["equity"] for n, r in runs.items()}).join(
        qq.rename("QQQ")).to_csv(os.path.join(args.out, "equity_curves.csv"))
    res["trades"].to_csv(os.path.join(args.out, "trades.csv"), index=False)
    print(f"\nwrote {args.out}/summary.txt, equity_curves.csv, trades.csv")


if __name__ == "__main__":
    main()
