"""Generate a synthetic cache in the exact schema 01_build_cache.py writes.
Purpose: validate the whole Stage-2 pipeline offline. Numbers are noise —
NEVER interpret synthetic results as strategy performance."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd


def make_synthetic_cache(root, n=60, start="2010-01-01", end="2016-12-31",
                         seed=11):
    rng = np.random.default_rng(seed)
    os.makedirs(root, exist_ok=True)
    dates = pd.bdate_range(start, end)
    nd = len(dates)
    tickers = [f"SYN{i:03d}" for i in range(n)]
    sectors = ["Technology", "Healthcare", "Industrials", "Energy",
               "Consumer Cyclical", "Financial Services"]

    drift = rng.normal(0.0004, 0.0007, n)
    vol = rng.uniform(0.015, 0.04, n)
    rets = rng.normal(drift, vol, size=(nd, n))
    px = 30 * np.exp(np.cumsum(rets, axis=0))
    volume = rng.uniform(3e5, 4e6, n)

    full, adj = [], []
    for j, t in enumerate(tickers):
        full.append(pd.DataFrame({"symbol": t, "date": dates,
                                  "close": px[:, j],
                                  "volume": volume[j] * rng.uniform(0.5, 1.5, nd)}))
        adj.append(pd.DataFrame({"symbol": t, "date": dates,
                                 "adjClose": px[:, j]}))
    os.makedirs(f"{root}/prices_full", exist_ok=True)
    os.makedirs(f"{root}/prices_adj", exist_ok=True)
    pd.concat(full).to_parquet(f"{root}/prices_full/shard_00000.parquet")
    pd.concat(adj).to_parquet(f"{root}/prices_adj/shard_00000.parquet")

    # quarterly fundamentals, filed ~40d after quarter end
    qs = pd.date_range("2008-03-31", end, freq="QE")
    inc, bs, cf, gr = [], [], [], []
    for j, t in enumerate(tickers):
        rev0 = rng.uniform(3e8, 6e9)
        g = rng.normal(0.03, 0.04)
        gm, opm = rng.uniform(0.3, 0.65), rng.uniform(0.05, 0.3)
        eps0 = rng.uniform(0.3, 2.5)
        assets = rev0 * rng.uniform(1.0, 2.5)
        debt, cashq = assets * rng.uniform(0, 0.4), assets * rng.uniform(0.05, 0.3)
        for k, q in enumerate(qs):
            revq = rev0 * (1 + g) ** k * rng.uniform(0.96, 1.04)
            ni = revq * opm * rng.uniform(0.6, 0.9)
            filed = q + pd.Timedelta(days=40)
            inc.append(dict(symbol=t, date=q, filingDate=filed,
                            acceptedDate=filed, reportedCurrency="USD",
                            revenue=revq, grossProfit=revq * gm,
                            operatingIncome=revq * opm, netIncome=ni,
                            epsdiluted=eps0 * (1 + g) ** k * rng.normal(1, 0.1),
                            weightedAverageShsOutDil=1e8))
            bs.append(dict(symbol=t, date=q, filingDate=filed,
                           acceptedDate=filed, totalAssets=assets,
                           totalDebt=debt, cashAndShortTermInvestments=cashq))
            cf.append(dict(symbol=t, date=q, filingDate=filed,
                           acceptedDate=filed, operatingCashFlow=ni * 1.1,
                           freeCashFlow=ni * 0.8,
                           depreciationAndAmortization=revq * 0.04))
        for mdate in pd.date_range("2012-01-31", end, freq="ME"):
            gr.append(dict(symbol=t, date=mdate,
                           analystRatingsStrongBuy=rng.integers(0, 8),
                           analystRatingsBuy=rng.integers(0, 12),
                           analystRatingsHold=rng.integers(1, 10),
                           analystRatingsSell=rng.integers(0, 4),
                           analystRatingsStrongSell=rng.integers(0, 2)))
    for name, rows in (("inc_q", inc), ("bs_q", bs), ("cf_q", cf),
                       ("grades", gr)):
        os.makedirs(f"{root}/{name}", exist_ok=True)
        pd.DataFrame(rows).to_parquet(f"{root}/{name}/shard_00000.parquet")
    os.makedirs(f"{root}/splits", exist_ok=True)
    pd.DataFrame({"symbol": [tickers[0]], "date": ["2013-06-10"],
                  "numerator": [2.0], "denominator": [1.0]}).to_parquet(
        f"{root}/splits/shard_00000.parquet")

    pd.DataFrame({"symbol": tickers,
                  "sector": rng.choice(sectors, n),
                  "industry": "x", "exchange": "NASDAQ",
                  "currency": "USD", "isEtf": False, "isFund": False}
                 ).to_parquet(f"{root}/profiles.parquet")

    qqq = pd.DataFrame({"symbol": "QQQ", "date": dates,
                        "adjClose": 100 * np.exp(np.cumsum(
                            rng.normal(0.0004, 0.011, nd)))})
    qqq.rename(columns={"adjClose": "adjClose"}).assign(
        close=lambda d: d["adjClose"]).to_parquet(f"{root}/bench_QQQ.parquet")
    qqq.assign(close=qqq["adjClose"] * 0.98).to_parquet(
        f"{root}/bench_SPY.parquet")
    return root
