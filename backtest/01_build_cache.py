"""STAGE 1 — build the local data cache from FMP onto Google Drive.

Run once (resumable — rerun continues where it stopped):

    import os
    os.environ["FMP_API_KEY"] = userdata.get("FMP_API_KEY")   # Colab secret
    !python 01_build_cache.py --cache /content/drive/MyDrive/growth-engine-data

Stage A: symbols (active + delisted, US exchanges) -> full EOD prices for
         all of them -> benchmarks -> DELISTED-HISTORY VERIFICATION.
Stage B: for liquidity survivors only: dividend-adjusted EOD, quarterly
         income/balance/cash-flow (as-reported, filing dates), splits,
         profile (sector), grades-historical (rating counts).

Ends by printing coverage_report.txt — PASTE THAT BACK INTO THE CHAT.
Expect roughly 1.5-3h at 250 calls/min on the first run.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import Config  # noqa: E402
from engine.fmp_client import FMP  # noqa: E402

US_EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "New York Stock Exchange",
                "NASDAQ Global Select", "NASDAQ Global Market",
                "NASDAQ Capital Market", "NYSE American"}

DELISTED_PROBES = ["SIVB", "FRC", "BBBY", "TWTR", "ATVI", "SGEN"]

# store FULL statement rows — /stable renamed fields vs v3 (e.g. epsdiluted),
# so column whitelists silently drop data; panel.py resolves aliases at read
FOREIGN_SUFFIXES = {
    "DE","F","SG","MU","BE","DU","HM","HA","L","PA","AS","BR","MC","MI","VI",
    "SW","ST","OL","CO","HE","IC","T","KS","KQ","HK","SS","SZ","TW","TWO",
    "BK","JK","KL","SI","AX","NZ","TO","V","CN","NE","SA","MX","BA","SN",
    "LM","CR","QA","SR","AD","DB","TA","CA","JO","NS","BO","IR","AT","LS",
    "PR","WA","BD","RG","TL","VS","ME","IS","KA"}


def looks_us(sym: str) -> bool:
    if not sym or any(c in sym for c in "^=/ "):
        return False
    if "." in sym:
        suf = sym.rsplit(".", 1)[-1].upper()
        if suf in FOREIGN_SUFFIXES:
            return False
    return True


# ------------------------------------------------------------------ helpers

def shard_dir(cache, name):
    d = os.path.join(cache, name)
    os.makedirs(d, exist_ok=True)
    return d


def load_progress(cache, name):
    p = os.path.join(cache, f"_progress_{name}.json")
    if os.path.exists(p):
        return set(json.load(open(p)))
    return set()


def save_progress(cache, name, done: set):
    json.dump(sorted(done), open(os.path.join(cache, f"_progress_{name}.json"), "w"))


def fetch_shards(fmp, cache, name, tickers, fetch_one, cfg, cols=None):
    """Generic resumable sharded fetcher. fetch_one(t) -> DataFrame|None."""
    d = shard_dir(cache, name)
    done = load_progress(cache, name)
    todo = [t for t in tickers if t not in done]
    print(f"[{name}] {len(done)} done, {len(todo)} to fetch")
    batch, batch_names = [], []
    shard_idx = len([f for f in os.listdir(d) if f.endswith(".parquet")])
    for i, t in enumerate(todo):
        df = fetch_one(t)
        if df is not None and len(df):
            if cols:
                keep = [c for c in cols if c in df.columns]
                df = df[keep]
            batch.append(df)
        batch_names.append(t)
        if len(batch_names) >= cfg.shard_size or i == len(todo) - 1:
            if batch:
                pd.concat(batch, ignore_index=True).to_parquet(
                    os.path.join(d, f"shard_{shard_idx:05d}.parquet"))
                shard_idx += 1
            done.update(batch_names)
            save_progress(cache, name, done)
            print(f"[{name}] {len(done)}/{len(tickers)} "
                  f"(api calls={fmp.n_calls}, errors={fmp.n_errors})")
            batch, batch_names = [], []


def read_shards(cache, name):
    d = os.path.join(cache, name)
    if not os.path.isdir(d):
        return None
    files = sorted(f for f in os.listdir(d) if f.endswith(".parquet"))
    if not files:
        return None
    return pd.concat((pd.read_parquet(os.path.join(d, f)) for f in files),
                     ignore_index=True)


# ------------------------------------------------------------------ stages

def stage_a(fmp, cache, cfg, report, max_tickers=None):
    # -- symbols
    sym_path = os.path.join(cache, "symbols.parquet")
    prev = pd.read_parquet(sym_path) if os.path.exists(sym_path) else None
    if True:   # always refresh the list; union with the cached one below
        # actives: company-screener per US exchange (has flags), else
        # stock-list (symbol+name only on /stable) with suffix heuristics
        parts = []
        for ex in ("NYSE", "NASDAQ", "AMEX"):
            s = fmp.screener(ex)
            if s is not None:
                for flag in ("isEtf", "isFund"):
                    if flag in s.columns:
                        s = s[~s[flag].astype(bool)]
                parts.append(s[["symbol"]])
                report.append(f"screener {ex}: {len(s)} non-ETF/fund names")
        if parts:
            a = pd.concat(parts, ignore_index=True)
        else:
            active = fmp.stock_list()
            if active is None:
                sys.exit("stock-list failed — check key/plan")
            report.append(f"screener unavailable -> stock-list fallback: "
                          f"{len(active)} raw rows (NO exchange/type info; "
                          f"expect wasted calls on foreign/OTC)")
            a = active[["symbol"]]
        a = a[a["symbol"].astype(str).map(looks_us)]
        report.append(f"active after US filter: {len(a)}")
        a = a.assign(status="active")

        dlog = []
        dl = fmp.delisted(log=dlog)
        report.extend(dlog)
        if dl is not None and "symbol" in dl.columns:
            report.append(f"delisted-companies: {len(dl)} raw rows")
            if "exchange" in dl.columns:
                ex = dl["exchange"].astype(str).str.upper()
                report.append("delisted by exchange: " + ", ".join(
                    f"{k}={v}" for k, v in ex.value_counts().head(8).items()))
                us = ex.str.contains("NYSE|NASDAQ|AMEX|NEW YORK", regex=True)
                if us.sum() > 0:
                    dl = dl[us]
            if "delistedDate" in dl.columns:
                dd = pd.to_datetime(dl["delistedDate"], errors="coerce")
                dl = dl[dd.isna() | (dd >= pd.Timestamp(cfg.price_start))]
            dl = dl[dl["symbol"].astype(str).map(looks_us)]
            report.append(f"delisted kept (US exchange, delisted >= "
                          f"{cfg.price_start}): {len(dl)}")
            dl = dl[["symbol"]].assign(status="delisted")
            symbols = pd.concat([a, dl], ignore_index=True)
        else:
            symbols = a
            report.append("WARNING: delisted-companies list unavailable -> "
                          "historical universe is ACTIVE-ONLY (survivorship "
                          "bias; probes below still verify price depth)")
        if prev is not None:
            symbols = pd.concat([symbols, prev], ignore_index=True)
        symbols = symbols.drop_duplicates("symbol")
        symbols.to_parquet(sym_path)
    report.append(f"symbols: {len(symbols)} total "
                  f"({(symbols['status'] == 'delisted').sum()} delisted)")

    # -- DELISTED HISTORY VERIFICATION (the survivorship-bias question)
    ok, bad = [], []
    for t in DELISTED_PROBES:
        df = fmp.eod(t, "full", cfg.price_start)
        if df is not None and len(df) > 100:
            ok.append(f"{t}({df['date'].min().date()}->{df['date'].max().date()})")
        else:
            bad.append(t)
    verdict = ("PASS — delisted price history available: " + ", ".join(ok)
               if len(ok) >= 3 else
               f"FAIL — delisted history missing for {bad}; backtest will "
               f"carry SURVIVORSHIP BIAS (results overstated; esp. for "
               f"momentum). Decision needed before trusting output.")
    report.append("delisted-history check: " + verdict)
    print("\n*** " + verdict + "\n")

    # -- benchmarks
    for b in (cfg.benchmark, cfg.secondary_benchmark):
        bp = os.path.join(cache, f"bench_{b}.parquet")
        if not os.path.exists(bp):
            df = fmp.eod(b, "dividend-adjusted", "1998-01-01")
            if df is None:
                df = fmp.eod(b, "full", "1998-01-01")
                report.append(f"WARNING: {b} dividend-adjusted unavailable; "
                              f"using full (price return only)")
            if df is None:
                sys.exit(f"benchmark {b} fetch failed")
            df.to_parquet(bp)

    # -- full EOD for every symbol
    tickers = symbols["symbol"].tolist()
    if max_tickers:
        tickers = tickers[:max_tickers]
    fetch_shards(fmp, cache, "prices_full", tickers,
                 lambda t: fmp.eod(t, "full", cfg.price_start), cfg)


def survivors_from_prices(cache, cfg, report):
    d = os.path.join(cache, "prices_full")
    if not os.path.isdir(d):
        sys.exit("no prices_full shards found — run stage A first")
    files = sorted(f for f in os.listdir(d) if f.endswith(".parquet"))
    maxes, first_date, n_tickers = [], None, 0
    for fn in files:          # shards hold whole tickers -> process per shard
        px = pd.read_parquet(os.path.join(d, fn),
                             columns=["symbol", "date", "close", "volume"])
        px = px.dropna(subset=["close", "volume"])
        if not len(px):
            continue
        px["date"] = pd.to_datetime(px["date"])
        px["dv"] = px["close"] * px["volume"]
        g = (px.sort_values("date").groupby("symbol")["dv"]
               .apply(lambda s: s.rolling(cfg.adv_window, min_periods=20)
                      .mean().max()))
        maxes.append(g)
        fd = px["date"].min()
        first_date = fd if first_date is None else min(first_date, fd)
        n_tickers += px["symbol"].nunique()
    g = pd.concat(maxes)
    surv = g[g >= cfg.survivor_adv_usd].index.tolist()
    report.append(f"price depth: overall first date "
                  f"{first_date.date() if first_date is not None else 'n/a'}, "
                  f"tickers with prices: {n_tickers}")
    report.append(f"liquidity survivors (ever ADV>=${cfg.survivor_adv_usd/1e6:.0f}M): "
                  f"{len(surv)}")
    pd.Series(surv, name="symbol").to_frame().to_parquet(
        os.path.join(cache, "survivors.parquet"))
    return surv


def stage_b(fmp, cache, cfg, report, max_tickers=None):
    surv = pd.read_parquet(os.path.join(cache, "survivors.parquet"))["symbol"].tolist()
    if max_tickers:
        surv = surv[:max_tickers]
    fetch_shards(fmp, cache, "prices_adj", surv,
                 lambda t: fmp.eod(t, "dividend-adjusted", cfg.price_start), cfg)
    fetch_shards(fmp, cache, "inc_q", surv,
                 lambda t: fmp.statements(t, "income-statement"), cfg)
    fetch_shards(fmp, cache, "bs_q", surv,
                 lambda t: fmp.statements(t, "balance-sheet-statement"), cfg)
    fetch_shards(fmp, cache, "cf_q", surv,
                 lambda t: fmp.statements(t, "cash-flow-statement"), cfg)
    fetch_shards(fmp, cache, "splits", surv,
                 lambda t: fmp.splits(t), cfg)
    fetch_shards(fmp, cache, "grades", surv,
                 lambda t: fmp.grades_historical(t), cfg)

    # profiles (sector) — small dict-per-ticker, store as one parquet
    prof_path = os.path.join(cache, "profiles.parquet")
    done = load_progress(cache, "profiles")
    todo = [t for t in surv if t not in done]
    rows = []
    if os.path.exists(prof_path):
        rows = [pd.read_parquet(prof_path)]
    buf = []
    for i, t in enumerate(todo):
        p = fmp.profile(t)
        if p:
            buf.append({"symbol": t, "sector": p.get("sector"),
                        "industry": p.get("industry"),
                        "exchange": p.get("exchange"),
                        "currency": p.get("currency"),
                        "isEtf": p.get("isEtf"), "isFund": p.get("isFund")})
        done.add(t)
        if len(buf) >= 500 or i == len(todo) - 1:
            if buf:
                rows.append(pd.DataFrame(buf))
                buf = []
            pd.concat(rows, ignore_index=True).drop_duplicates("symbol") \
                .to_parquet(prof_path)
            save_progress(cache, "profiles", done)
            print(f"[profiles] {len(done)}/{len(surv)}")

    # coverage notes
    inc = read_shards(cache, "inc_q")
    if inc is not None:
        inc["date"] = pd.to_datetime(inc["date"])
        report.append(f"fundamentals: {inc['symbol'].nunique()} tickers, "
                      f"earliest fiscal date {inc['date'].min().date()}, "
                      f"median first fiscal date "
                      f"{inc.groupby('symbol')['date'].min().median().date()}")
        acc = inc["acceptedDate"].notna().mean() \
            if "acceptedDate" in inc.columns else 0.0
        report.append(f"acceptedDate present on {acc:.0%} of income rows "
                      f"(point-in-time keying)")
        eps_alias = [c for c in inc.columns if "eps" in c.lower()]
        report.append(f"eps-like income columns: {eps_alias}")
    gr = read_shards(cache, "grades")
    if gr is not None:
        gr["date"] = pd.to_datetime(gr["date"])
        report.append(f"grades-historical: {gr['symbol'].nunique()} tickers, "
                      f"earliest {gr['date'].min().date()} "
                      f"(revisions = SUE-only before this)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=Config.cache_dir)
    ap.add_argument("--stage", default="all", choices=["a", "b", "all"])
    ap.add_argument("--max-tickers", type=int, default=None,
                    help="smoke-test cap, e.g. 50")
    ap.add_argument("--calls-per-min", type=int, default=None)
    args = ap.parse_args()

    key = os.environ.get("FMP_API_KEY")
    if not key:
        sys.exit("set FMP_API_KEY in the environment (Colab secret)")
    cfg = Config(cache_dir=args.cache)
    if args.calls_per_min:
        cfg.calls_per_min = args.calls_per_min
    os.makedirs(args.cache, exist_ok=True)
    fmp = FMP(key, cfg.calls_per_min)
    report = [f"growth-engine cache coverage report — "
              f"{pd.Timestamp.now():%Y-%m-%d %H:%M}"]

    if args.stage in ("a", "all"):
        stage_a(fmp, args.cache, cfg, report, args.max_tickers)
        survivors_from_prices(args.cache, cfg, report)
    if args.stage in ("b", "all"):
        stage_b(fmp, args.cache, cfg, report, args.max_tickers)

    report.append(f"total API calls this run: {fmp.n_calls} "
                  f"(errors: {fmp.n_errors})")
    txt = "\n".join("- " + r for r in report)
    print("\n" + "=" * 64 + "\nCOVERAGE REPORT — paste this back into the chat"
          + "\n" + "=" * 64 + "\n" + txt)
    with open(os.path.join(args.cache, "coverage_report.txt"), "w") as f:
        f.write(txt)


if __name__ == "__main__":
    main()
