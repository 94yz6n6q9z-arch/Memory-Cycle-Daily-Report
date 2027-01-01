"""Scoring panel: cache -> monthly cross-sectional scores (point-in-time).

Implements the five-pillar model of RULEBOOK v1.1:
momentum/revisions/growth scored GLOBALLY, quality/value SECTOR-relative.
All fundamentals keyed by acceptedDate (+lag): nothing is used before the
market could have known it. Per-share series are split-adjusted to the
current basis so SUE/EPS-growth don't break on NVDA-style splits.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import (Config, PILLAR_SCOPE, PILLAR_SIGNALS, PILLAR_WEIGHTS,
                    LEVERAGE_EXEMPT_SECTORS)


# ------------------------------------------------------------------ loaders

def wide_closes(px: pd.DataFrame, value_col: str) -> pd.DataFrame:
    w = px.pivot_table(index="date", columns="symbol", values=value_col,
                       aggfunc="last").sort_index()
    return w.astype("float32")


def month_ends(index: pd.DatetimeIndex, start=None, end=None) -> list:
    s = pd.Series(index, index=index)
    me = s.groupby(index.to_period("M")).max().tolist()
    if start:
        me = [d for d in me if d >= pd.Timestamp(start)]
    if end:
        me = [d for d in me if d <= pd.Timestamp(end)]
    return me


# ------------------------------------------------ fundamentals preparation

def _split_factor(splits: pd.DataFrame | None) -> dict:
    """Per ticker: list of (date, ratio) with ratio = numerator/denominator
    (10:1 split -> 10). Old per-share values divided by the product of
    ratios AFTER their fiscal date are on the current basis."""
    out = {}
    if splits is None or splits.empty:
        return out
    s = splits.copy()
    num = next((c for c in ("numerator", "splitNumerator") if c in s.columns), None)
    den = next((c for c in ("denominator", "splitDenominator") if c in s.columns), None)
    if num is None or den is None:
        return out
    s["date"] = pd.to_datetime(s["date"])
    s["ratio"] = pd.to_numeric(s[num], errors="coerce") / \
        pd.to_numeric(s[den], errors="coerce")
    s = s.dropna(subset=["ratio"])
    s = s[(s["ratio"] > 0) & (s["ratio"] != 1)]
    for t, g in s.groupby("symbol"):
        out[t] = list(zip(g["date"], g["ratio"]))
    return out


FIELD_ALIASES = {
    # canonical -> candidates in order of preference (v3 and /stable names)
    "epsdiluted": ["epsdiluted", "epsDiluted", "dilutedEPS", "eps"],
    "weightedAverageShsOutDil": [
        "weightedAverageShsOutDil", "weightedAverageDilutedSharesOutstanding",
        "weightedAverageShsOut", "weightedAverageSharesOutstanding"],
    "grossProfit": ["grossProfit"],
    "operatingIncome": ["operatingIncome"],
    "netIncome": ["netIncome"],
    "revenue": ["revenue"],
    "totalAssets": ["totalAssets"],
    "totalDebt": ["totalDebt"],
    "cashAndShortTermInvestments": [
        "cashAndShortTermInvestments", "cashAndCashEquivalents"],
    "operatingCashFlow": [
        "operatingCashFlow", "netCashProvidedByOperatingActivities"],
    "freeCashFlow": ["freeCashFlow"],
    "depreciationAndAmortization": [
        "depreciationAndAmortization", "depreciationAmortization"],
    "filingDate": ["filingDate", "fillingDate"],
    "acceptedDate": ["acceptedDate"],
    "reportedCurrency": ["reportedCurrency"],
}


def _canonicalize(df: pd.DataFrame) -> pd.DataFrame:
    ren = {}
    for canon, cands in FIELD_ALIASES.items():
        if canon in df.columns:
            continue
        for c in cands[1:]:
            if c in df.columns:
                ren[c] = canon
                break
    df = df.rename(columns=ren)
    for canon in FIELD_ALIASES:
        if canon not in df.columns:
            df[canon] = np.nan
    return df


def prepare_fundamentals(inc: pd.DataFrame, bs: pd.DataFrame,
                         cf: pd.DataFrame, splits: pd.DataFrame | None,
                         cfg: Config) -> pd.DataFrame:
    inc, bs, cf = _canonicalize(inc), _canonicalize(bs), _canonicalize(cf)
    inc = inc[["symbol", "date", "filingDate", "acceptedDate",
               "reportedCurrency", "revenue", "grossProfit",
               "operatingIncome", "netIncome", "epsdiluted",
               "weightedAverageShsOutDil"]]
    bs = bs[["symbol", "date", "acceptedDate", "totalAssets", "totalDebt",
             "cashAndShortTermInvestments"]]
    cf = cf[["symbol", "date", "acceptedDate", "operatingCashFlow",
             "freeCashFlow", "depreciationAndAmortization"]]
    """Merge quarterly statements, compute TTM / YoY / SUE / screens.
    Returns long frame with one row per (symbol, fiscal quarter) and a
    `known` timestamp = max acceptedDate of merged statements + lag."""
    for df in (inc, bs, cf):
        df["date"] = pd.to_datetime(df["date"])
        for c in ("acceptedDate", "filingDate"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], errors="coerce")

    f = inc.merge(bs, on=["symbol", "date"], how="left",
                  suffixes=("", "_bs"))
    f = f.merge(cf, on=["symbol", "date"], how="left", suffixes=("", "_cf"))

    acc = f[["acceptedDate"]].copy()
    for c in ("acceptedDate_bs", "acceptedDate_cf"):
        if c in f.columns:
            acc[c] = f[c]
    f["known"] = acc.max(axis=1)
    # fallback: filingDate, else fiscal date + 75d (conservative)
    fb = f["filingDate"] if "filingDate" in f.columns else pd.NaT
    f["known"] = f["known"].fillna(fb)
    f["known"] = f["known"].fillna(f["date"] + pd.Timedelta(days=75))
    f["known"] = f["known"].dt.normalize() + pd.Timedelta(days=cfg.pit_lag_days)

    f = f.sort_values(["symbol", "date"]).drop_duplicates(["symbol", "date"])

    # split-adjust per-share series to current basis
    fac = _split_factor(splits)
    f["eps_adj"] = pd.to_numeric(f["epsdiluted"], errors="coerce")
    if fac:
        parts = []
        for t, g in f.groupby("symbol", sort=False):
            if t in fac:
                adj = np.ones(len(g))
                for d, r in fac[t]:
                    adj = np.where(g["date"].values < np.datetime64(d),
                                   adj * r, adj)
                g = g.copy()
                g["eps_adj"] = g["eps_adj"] / adj
            parts.append(g)
        f = pd.concat(parts, ignore_index=True)

    num_cols = ["revenue", "grossProfit", "operatingIncome", "netIncome",
                "operatingCashFlow", "freeCashFlow",
                "depreciationAndAmortization", "totalAssets", "totalDebt",
                "cashAndShortTermInvestments", "weightedAverageShsOutDil"]
    for c in num_cols:
        if c not in f.columns:
            f[c] = np.nan
        f[c] = pd.to_numeric(f[c], errors="coerce")

    g = f.groupby("symbol", sort=False)

    def ttm(col):
        return g[col].transform(lambda s: s.rolling(4, min_periods=4).sum())

    f["rev_ttm"] = ttm("revenue")
    f["gp_ttm"] = ttm("grossProfit")
    f["op_ttm"] = ttm("operatingIncome")
    f["ni_ttm"] = ttm("netIncome")
    f["cfo_ttm"] = ttm("operatingCashFlow")
    f["fcf_ttm"] = ttm("freeCashFlow")
    f["da_ttm"] = ttm("depreciationAndAmortization")
    f["eps_ttm"] = g["eps_adj"].transform(lambda s: s.rolling(4, min_periods=4).sum())

    g = f.groupby("symbol", sort=False)  # refresh after assignment
    rev_ttm_4 = g["rev_ttm"].shift(4)
    op_ttm_4 = g["op_ttm"].shift(4)
    eps_ttm_4 = g["eps_ttm"].shift(4)

    with np.errstate(divide="ignore", invalid="ignore"):
        f["rev_growth"] = np.where(rev_ttm_4 > 0, f["rev_ttm"] / rev_ttm_4 - 1, np.nan)
        opm = np.where(f["rev_ttm"] > 0, f["op_ttm"] / f["rev_ttm"], np.nan)
        opm4 = np.where(rev_ttm_4 > 0, op_ttm_4 / rev_ttm_4, np.nan)
        f["margin_delta"] = opm - opm4
        f["eps_growth"] = np.where(eps_ttm_4 > 0, f["eps_ttm"] / eps_ttm_4 - 1, np.nan)
        f["gpoa"] = np.where(f["totalAssets"] > 0, f["gp_ttm"] / f["totalAssets"], np.nan)
        f["accruals"] = np.where(f["totalAssets"] > 0,
                                 (f["ni_ttm"] - f["cfo_ttm"]) / f["totalAssets"], np.nan)
        f["fcf_margin"] = np.where(f["rev_ttm"] > 0, f["fcf_ttm"] / f["rev_ttm"], np.nan)
        ebitda_ttm = f["op_ttm"] + f["da_ttm"]
        net_debt = f["totalDebt"] - f["cashAndShortTermInvestments"]
        f["net_debt_ebitda"] = np.where(ebitda_ttm > 0, net_debt / ebitda_ttm, np.nan)
        f["net_cash"] = net_debt <= 0

    # SUE: seasonal diff of split-adjusted quarterly EPS
    g = f.groupby("symbol", sort=False)
    f["seas_diff"] = g["eps_adj"].diff(4)
    f["seas_std"] = (f.groupby("symbol", sort=False)["seas_diff"]
                     .transform(lambda s: s.shift(1)
                                .rolling(cfg.sue_hist_quarters, min_periods=4)
                                .std(ddof=0)))
    with np.errstate(divide="ignore", invalid="ignore"):
        f["sue"] = f["seas_diff"] / f["seas_std"]
    f["sue"] = f["sue"].replace([np.inf, -np.inf], np.nan).clip(-10, 10)

    if "reportedCurrency" not in f.columns:
        f["reportedCurrency"] = "USD"

    keep = ["symbol", "date", "known", "reportedCurrency",
            "rev_growth", "margin_delta", "eps_growth",
            "gpoa", "accruals", "fcf_margin", "sue",
            "eps_ttm", "ni_ttm", "net_debt_ebitda", "net_cash",
            "weightedAverageShsOutDil"]
    return f[keep].sort_values("known")


def prepare_grades(grades: pd.DataFrame | None, cfg: Config) -> pd.DataFrame | None:
    """Rating-count breadth: 3m change in net rating ratio. PIT: known=date."""
    if grades is None or grades.empty:
        return None
    gr = grades.copy()
    gr["date"] = pd.to_datetime(gr["date"])
    for c in ("analystRatingsStrongBuy", "analystRatingsBuy",
              "analystRatingsHold", "analystRatingsSell",
              "analystRatingsStrongSell"):
        if c not in gr.columns:
            gr[c] = np.nan
        gr[c] = pd.to_numeric(gr[c], errors="coerce")
    tot = (gr["analystRatingsStrongBuy"].fillna(0) + gr["analystRatingsBuy"].fillna(0)
           + gr["analystRatingsHold"].fillna(0) + gr["analystRatingsSell"].fillna(0)
           + gr["analystRatingsStrongSell"].fillna(0))
    net = (gr["analystRatingsStrongBuy"].fillna(0) + gr["analystRatingsBuy"].fillna(0)
           - gr["analystRatingsSell"].fillna(0) - gr["analystRatingsStrongSell"].fillna(0))
    gr["net_ratio"] = np.where(tot >= 3, net / tot, np.nan)
    gr = gr.sort_values(["symbol", "date"])
    gr["rev_breadth"] = (gr.groupby("symbol")["net_ratio"]
                         .transform(lambda s: s.diff(cfg.breadth_months)))
    gr["known"] = gr["date"] + pd.Timedelta(days=1)
    return gr[["symbol", "known", "rev_breadth"]].dropna(
        subset=["rev_breadth"]).sort_values("known")


def asof_panel(long: pd.DataFrame, dates: list, cols: list) -> pd.DataFrame:
    """Latest row per (symbol) known on or before each date.
    Returns frame indexed by (date, symbol)."""
    tickers = long["symbol"].unique()
    grid = pd.DataFrame(
        [(d, t) for d in dates for t in tickers], columns=["t", "symbol"])
    grid = grid.sort_values("t")
    right = long.rename(columns={"known": "t_known"}).sort_values("t_known")
    m = pd.merge_asof(grid, right, left_on="t", right_on="t_known",
                      by="symbol", direction="backward")
    return m.set_index(["t", "symbol"])[cols]


# ------------------------------------------------------- cross-sectional z

def _winsor(s, pct):
    if s.notna().sum() < 5:
        return s
    return s.clip(s.quantile(pct), s.quantile(1 - pct))


def _z(s):
    sd = s.std(ddof=0)
    if not np.isfinite(sd) or sd == 0:
        return s * 0.0
    return (s - s.mean()) / sd


def zscore(s: pd.Series, sector: pd.Series, scope: str, cfg: Config) -> pd.Series:
    s = _winsor(s.replace([np.inf, -np.inf], np.nan), cfg.winsor_pct)
    if scope == "sector":
        counts = s.notna().groupby(sector).transform("sum")
        z = s.groupby(sector).transform(_z)
        z = z.where(counts >= cfg.min_sector_n, _z(s))
    else:
        z = _z(s)
    return z.clip(-cfg.z_clip, cfg.z_clip)


# ------------------------------------------------------------- score dates

def build_scores(px_full: pd.DataFrame, px_adj: pd.DataFrame,
                 fund_long: pd.DataFrame, grades_long: pd.DataFrame | None,
                 profiles: pd.DataFrame, cfg: Config,
                 start=None, end=None, weights=None) -> dict:
    """Returns {month_end Timestamp -> DataFrame indexed by symbol} with
    pillar z's, composite score, rank_pct, screens, sector, px, adv."""
    w_adj = wide_closes(px_adj, "adjClose" if "adjClose" in px_adj.columns
                        else "close")
    w_raw = wide_closes(px_full, "close")
    w_vol = wide_closes(px_full, "volume")
    dv = (w_raw * w_vol)
    adv = dv.rolling(cfg.adv_window, min_periods=20).mean()

    dates = month_ends(w_adj.index, start, end)
    fcols = ["rev_growth", "margin_delta", "eps_growth", "gpoa", "accruals",
             "fcf_margin", "sue", "eps_ttm", "net_debt_ebitda", "net_cash",
             "reportedCurrency"]
    fpan = asof_panel(fund_long, dates, fcols)
    gpan = (asof_panel(grades_long, dates, ["rev_breadth"])
            if grades_long is not None and len(grades_long) else None)
    sector = profiles.set_index("symbol")["sector"] if profiles is not None \
        else pd.Series(dtype=object)

    out = {}
    for t in dates:
        upto = w_adj.loc[:t]
        if len(upto) < cfg.min_history_days:
            continue
        p_now = upto.iloc[-1]
        p_skip = upto.iloc[-1 - cfg.mom_skip] if len(upto) > cfg.mom_skip else np.nan
        p_lb = upto.iloc[-1 - cfg.mom_lookback] if len(upto) > cfg.mom_lookback else np.nan
        mom = p_skip / p_lb - 1.0
        hi52 = p_now / upto.iloc[-cfg.hi52_lookback:].max()
        rets = np.log(upto.iloc[-cfg.vol_window - 1:]).diff()
        vol = rets.std(ddof=0) * np.sqrt(252)

        df = pd.DataFrame({
            "px_adj": p_now,
            "px_raw": w_raw.loc[:t].iloc[-1],
            "adv": adv.loc[:t].iloc[-1],
            "mom_12_1": mom, "p52wh": hi52, "ann_vol": vol,
        })
        df.index.name = "symbol"

        fp = fpan.loc[t] if t in fpan.index.get_level_values(0) else None
        if fp is not None:
            df = df.join(fp, how="left")
        if gpan is not None and t in gpan.index.get_level_values(0):
            df = df.join(gpan.loc[t], how="left")
        if "rev_breadth" not in df.columns:
            df["rev_breadth"] = np.nan
        df["sector"] = df.index.map(sector)
        df["sector"] = df["sector"].fillna("Unknown")

        # trailing E/P (value guardrail); FX-mismatched statements -> NaN
        with np.errstate(divide="ignore", invalid="ignore"):
            ep = pd.to_numeric(df.get("eps_ttm"), errors="coerce") / df["px_adj"]
        usd = df.get("reportedCurrency")
        if usd is not None:
            ep = ep.where(usd.fillna("USD").astype(str).str.upper() == "USD")
        df["ep"] = ep

        # universe filter
        uni = (df["px_raw"] >= cfg.min_price) & (df["adv"] >= cfg.min_adv_usd) \
            & df["mom_12_1"].notna()
        df = df[uni]
        if len(df) < cfg.min_universe:
            continue
        df = df.sort_values("adv", ascending=False).head(cfg.max_universe)

        # pillar z's
        pil = {}
        for pillar, members in PILLAR_SIGNALS.items():
            zs = []
            for name, sign in members:
                if name in df.columns:
                    zs.append(sign * zscore(df[name], df["sector"],
                                            PILLAR_SCOPE[pillar], cfg))
            pil[pillar] = (pd.concat(zs, axis=1).mean(axis=1)
                           if zs else pd.Series(np.nan, index=df.index))
        pz = pd.DataFrame(pil)

        w = pd.Series(weights or PILLAR_WEIGHTS).reindex(pz.columns).fillna(0.0)
        avail = pz.notna()
        wm = avail.mul(w, axis=1)
        score = (pz.fillna(0) * wm).sum(axis=1) / wm.sum(axis=1).replace(0, np.nan)
        n_pil = avail.sum(axis=1)
        eligible = n_pil >= cfg.min_pillars
        if cfg.require_momentum:
            eligible &= avail["momentum"]

        res = df[["px_adj", "px_raw", "adv", "ann_vol", "sector"]].copy()
        for p in PILLAR_WEIGHTS:
            res[f"{p}_z"] = pz[p]
        res["score"] = score.where(eligible)
        res["eligible"] = eligible
        res["rank_pct"] = res["score"].rank(ascending=False, pct=True)

        # leverage screen (NaN passes; financials exempt)
        ndte = pd.to_numeric(df.get("net_debt_ebitda"), errors="coerce")
        ncash = df.get("net_cash")
        ncash = ncash.fillna(False).astype(bool) if ncash is not None else False
        lev_ok = (ndte <= cfg.max_net_debt_ebitda) | ndte.isna() | ncash
        lev_ok |= res["sector"].isin(LEVERAGE_EXEMPT_SECTORS)
        res["screen_ok"] = lev_ok
        out[t] = res
    return out
