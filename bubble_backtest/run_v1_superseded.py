#!/usr/bin/env python3
"""Parabolic-bubble backtest (research only — not part of the brief pipeline).

Question: once an asset goes parabolic, what do 80% intervals look like for
(a) remaining upside / time to the peak, (b) the fall, (c) which "geometric"
anchor (price N months before the peak) best locates the trough?

Episodes are detected by rule, not hand-picked:
  trigger  close / close[-252 trading days] >= K  AND close within 5% of its
           3-year high (filters rebound-from-crash triples)
  peak     running maximum after the trigger
  burst    close <= 50% of the running max
  faded    running max not renewed for 756 days without a -50% breach
  trough   minimum close from the peak until price recovers above the peak,
           capped at 1260 trading days after the peak
  resolved recovered above peak, or >= 504 trading days since the peak

Data: Yahoo (yfinance, split/dividend adjusted), FMP fallback for US tickers.
Known bias: delisted names (most dot-com casualties) are not on Yahoo, so the
sample under-states the worst outcomes for single stocks.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent / "results"
OUT.mkdir(parents=True, exist_ok=True)

UNIVERSE = {
    "index": """^IXIC ^GSPC ^DJI ^NDX ^RUT ^SOX ^N225 ^HSI 000001.SS 399001.SZ ^TWII ^KS11 ^KQ11
        ^BSESN ^BVSP ^MXX ^GDAXI ^FTSE ^FCHI ^STOXX50E ^NBI ^HUI ^JKSE ^MERV ^TA125.TA ^NSEI
        ARKK XBI KWEB TAN ICLN LIT URA GDX GDXJ XHB XLE XLF EWZ EWJ EWY EWT FXI REMX JETS""",
    "commodity": """GC=F SI=F CL=F NG=F HG=F PL=F PA=F ZW=F ZC=F ZS=F KC=F CC=F SB=F CT=F OJ=F
        LBS=F HO=F RB=F ZO=F ZR=F LE=F HE=F""",
    "crypto": """BTC-USD ETH-USD XRP-USD LTC-USD DOGE-USD SOL-USD ADA-USD BNB-USD LINK-USD
        DOT-USD AVAX-USD XLM-USD XMR-USD ETC-USD BCH-USD TRX-USD""",
    "memory": """MU 000660.KS 005930.KS WDC STX SNDK 2408.TW 285A.T RMBS SIMO 2344.TW 042700.KS""",
    "semis": """NVDA AMD INTC TXN AMAT LRCX KLAC ASML TSM QCOM AVGO MRVL SMCI ON MCHP ADI NXPI
        TER ENTG AMKR COHR LSCC SWKS QRVO CRUS 2330.TW 8035.T 6857.T 6146.T ARM ALAB CRDO
        IFX.DE STM ASML.AS UMC ASX MPWR AXTI ACLS FORM ONTO CAMT NVMI AEHR WOLF""",
    "tech": """CSCO ORCL MSFT AMZN EBAY GLW NOK ERIC VIAV CIEN NTAP AKAM VRSN ADBE AAPL IBM INTU
        SANM JBL FLEX CLS EXTR LUMN BKNG CHKP SAP SONY 9984.T 6758.T DELL HPQ GOOGL META NFLX
        BB GRMN BIDU SOHU NTES JD 0700.HK BABA PDD SE MELI SHOP ZM PTON ROKU DOCU TDOC SNOW
        PLTR UPST AFRM TWLO OKTA NET CRWD DDOG PINS SNAP ETSY W CVNA APP HOOD COIN MSTR RIOT
        MARA AI SOUN BBAI IONQ RGTI QBTS CRWV NBIS ANET FFIV JNPR RHT CTXS YELP GPRO FSLY
        NOKIA.HE DTE.DE SAP.DE 4755.T 7974.T 035720.KS 035420.KS""",
    "ev_clean": """TSLA NIO XPEV LI LCID RIVN QS PLUG FCEL BLDP BE ENPH SEDG RUN FSLR CSIQ JKS
        SPWR BLNK CHPT 1211.HK 002594.SZ 300750.SZ 086520.KQ 247540.KQ ALB SQM MP OKLO SMR
        VST CEG CCJ UEC DNN NNE""",
    "bio_consumer": """MRNA BNTX NVAX 068270.KS 028300.KQ BYND TLRY CGC ACB CROX DECK CELH GME AMC
        SPCE RKLB ASTS DDD SSYS MNKD BHC ISRG LULU CMG MNST HLF ELF""",
    "cyclical": """LEN DHI PHM TOL KBH HOV BZH XOM PBR VALE RIO BHP FCX X CLF AA MOS CF NEM GOLD
        AEM KGC PAAS WPM CDE HL 601857.SS 600519.SS 005490.KS VOW.DE 3333.HK 0388.HK ZIM
        DAC GSL SBLK BTU ARCH AR RRC SWN""",
}
TICKERS = {}
for cls, s in UNIVERSE.items():
    for t in s.split():
        TICKERS.setdefault(t, cls)

KS = [2.0, 3.0, 5.0, 10.0]
PRIMARY_K = 3.0
BURST = 0.50


# ---------------------------------------------------------------- data
def fetch_yahoo(tickers):
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), 25):
        batch = tickers[i:i + 25]
        for attempt in range(3):
            try:
                df = yf.download(batch, period="max", interval="1d", auto_adjust=True,
                                 progress=False, threads=True, group_by="ticker")
                break
            except Exception as e:  # noqa: BLE001
                print(f"  batch {i} attempt {attempt} failed: {e}", flush=True)
                df = None
                time.sleep(10)
        if df is None or df.empty:
            continue
        for t in batch:
            try:
                s = df[t]["Close"].dropna() if len(batch) > 1 else df["Close"].squeeze().dropna()
                if len(s) > 0:
                    out[t] = s
            except Exception:  # noqa: BLE001
                pass
        print(f"  yahoo {min(i + 25, len(tickers))}/{len(tickers)} ok={len(out)}", flush=True)
        time.sleep(2)
    return out


def fetch_fmp(t, key):
    import requests
    urls = [
        f"https://financialmodelingprep.com/stable/historical-price-eod/dividend-adjusted?symbol={t}&from=1980-01-01&apikey={key}",
        f"https://financialmodelingprep.com/stable/historical-price-eod/full?symbol={t}&from=1980-01-01&apikey={key}",
    ]
    for u in urls:
        try:
            r = requests.get(u, timeout=60)
            if r.status_code != 200:
                continue
            js = r.json()
            if isinstance(js, dict):
                js = js.get("historical", [])
            if not js:
                continue
            df = pd.DataFrame(js)
            col = "adjClose" if "adjClose" in df.columns else "close"
            s = pd.Series(df[col].values, index=pd.to_datetime(df["date"])).sort_index().dropna()
            if len(s) > 0:
                return s
        except Exception:  # noqa: BLE001
            continue
    return None


def clean(s):
    s = s[~s.index.duplicated()].sort_index()
    s.index = pd.DatetimeIndex(s.index).tz_localize(None)
    s = s[s.index.dayofweek < 5]          # crypto -> weekday rows, ~260/yr like equities
    s = s[s > 0].astype(float)
    if len(s) < 5:
        return s
    v = s.values
    prev, nxt = np.roll(v, 1), np.roll(v, -1)
    bad = ((v > 3 * prev) & (v > 3 * nxt)) | ((v < prev / 3) & (v < nxt / 3))
    bad[0] = bad[-1] = False
    return s[~bad]


# ------------------------------------------------------------ episodes
def find_episodes(s, K):
    v = s.values
    d = s.index
    n = len(v)
    if n < 300:
        return []
    r = np.full(n, np.nan)
    r[252:] = v[252:] / v[:-252]
    hi3 = pd.Series(v).rolling(756, min_periods=252).max().values
    eps = []
    i = 252
    while i < n:
        if not (r[i] >= K and v[i] >= 0.95 * hi3[i]):
            i += 1
            continue
        t0 = i
        pk = i
        status = "open"
        j = i + 1
        while j < n:
            if v[j] > v[pk]:
                pk = j
            elif v[j] <= BURST * v[pk]:
                status = "burst"
                break
            elif j - pk >= 756:
                status = "faded"
                break
            j += 1
        end = min(n - 1, pk + 1260)
        rec = None
        for k in range(pk + 1, end + 1):
            if v[k] > v[pk]:
                rec = k
                break
        stop = rec if rec is not None else end
        seg = v[pk:stop + 1]
        tr = pk + int(np.argmin(seg))
        resolved = (rec is not None) or (n - 1 - pk >= 504)

        def back(m):
            return float(v[pk - m]) if pk - m >= 0 else np.nan

        peak, trough = float(v[pk]), float(v[tr])
        p3, p6, p12, p24 = back(63), back(126), back(252), back(504)
        l6 = float(v[pk:min(n, pk + 127)].min())
        l12 = float(v[pk:min(n, pk + 253)].min())
        t50 = next((k - pk for k in range(pk, stop + 1) if v[k] <= 0.5 * peak), np.nan)
        eps.append(dict(
            K=K, status=status, resolved=resolved,
            trigger_date=d[t0].date().isoformat(), trigger_px=float(v[t0]),
            peak_date=d[pk].date().isoformat(), peak_px=peak,
            trough_date=d[tr].date().isoformat(), trough_px=trough,
            recovered=rec is not None,
            up_after_trigger=peak / float(v[t0]), days_trigger_to_peak=pk - t0,
            run3=peak / p3, run6=peak / p6, run12=peak / p12, run24=peak / p24,
            drawdown=1 - trough / peak, days_peak_to_trough=tr - pk, days_to_m50=t50,
            dd_6m=1 - l6 / peak, dd_12m=1 - l12 / peak,
            giveback12=(peak - trough) / (peak - p12) if peak > 1.2 * p12 else np.nan,
            trough_vs_p3=trough / p3, trough_vs_p6=trough / p6, trough_vs_p12=trough / p12,
            trough_vs_p24=trough / p24, trough_vs_trigger=trough / float(v[t0]),
            final_vs_6m_low=trough / l6,
        ))
        i = max(tr, j if status != "open" else n) + 1
        if status == "open":
            break
    return eps


# --------------------------------------------------------------- stats
QS = [0.10, 0.25, 0.50, 0.75, 0.90]


def q(x):
    x = pd.Series(x).replace([np.inf, -np.inf], np.nan).dropna()
    if len(x) == 0:
        return dict(n=0)
    o = dict(n=int(len(x)))
    for p in QS:
        o[f"p{int(p * 100)}"] = round(float(x.quantile(p)), 4)
    return o


METRICS = ["up_after_trigger", "days_trigger_to_peak", "run12", "drawdown", "days_peak_to_trough",
           "days_to_m50", "dd_6m", "dd_12m", "giveback12", "trough_vs_p3", "trough_vs_p6",
           "trough_vs_p12", "trough_vs_p24", "trough_vs_trigger", "final_vs_6m_low"]


def block(df):
    return {m: q(df[m]) for m in METRICS}


def fmt(name, st, pct=False, days=False):
    if st.get("n", 0) == 0:
        return f"  {name:<24} n=0"
    f = (lambda z: f"{z * 100:6.0f}%") if pct else ((lambda z: f"{z / 21:6.1f}m") if days else (lambda z: f"{z:7.2f}"))
    return (f"  {name:<24} n={st['n']:<4} p10={f(st['p10'])} p25={f(st['p25'])} "
            f"p50={f(st['p50'])} p75={f(st['p75'])} p90={f(st['p90'])}")


PCT = {"drawdown", "dd_6m", "dd_12m"}
DAYS = {"days_trigger_to_peak", "days_peak_to_trough", "days_to_m50"}


def render(title, df, lines):
    lines.append(f"\n== {title} (episodes={len(df)})")
    st = block(df)
    for m in METRICS:
        lines.append(fmt(m, st[m], m in PCT, m in DAYS))
    return st


def main():
    key = os.environ.get("FMP_API_KEY", "")
    tickers = list(TICKERS)
    print(f"universe: {len(tickers)} tickers", flush=True)
    raw = fetch_yahoo(tickers)
    status = []
    series = {}
    for t in tickers:
        src, s = "yahoo", raw.get(t)
        if s is None and key and t.isalpha():
            s = fetch_fmp(t, key)
            src = "fmp"
            time.sleep(0.3)
        if s is None:
            status.append(dict(ticker=t, cls=TICKERS[t], status="fetch_failed", source="", rows=0, first="", last=""))
            continue
        s = clean(s)
        if len(s) < 300:
            status.append(dict(ticker=t, cls=TICKERS[t], status="no_content", source=src, rows=len(s), first="", last=""))
            continue
        series[t] = s
        status.append(dict(ticker=t, cls=TICKERS[t], status="data_extracted", source=src, rows=len(s),
                           first=s.index[0].date().isoformat(), last=s.index[-1].date().isoformat()))
    pd.DataFrame(status).to_csv(OUT / "fetch_status.csv", index=False)
    print(f"series ok: {len(series)} / {len(tickers)}", flush=True)
    if len(series) < 30:
        print("too few series — aborting", flush=True)
        sys.exit(1)

    rows = []
    for t, s in series.items():
        for K in KS:
            for e in find_episodes(s, K):
                e.update(ticker=t, cls=TICKERS[t])
                rows.append(e)
    ep = pd.DataFrame(rows)
    ep["peak_year"] = ep["peak_date"].str[:4].astype(int)
    ep.to_csv(OUT / "episodes.csv", index=False)

    lines, summary = [], {}
    lines.append(f"Parabolic-bubble backtest — data through {max(s.index[-1] for s in series.values()).date()}")
    lines.append(f"series={len(series)}  burst threshold=-{int(BURST * 100)}%  quantiles p10..p90 (80% interval = p10-p90)")
    for K in KS:
        a = ep[ep.K == K]
        res = a[a.resolved]
        b = res[res.status == "burst"]
        f = res[res.status == "faded"]
        o = a[~a.resolved | (a.status == "open")]
        lines.append(f"\n######## TRIGGER K={K:g}x in 12 months ########")
        lines.append(f"triggers={len(a)}  resolved burst={len(b)}  faded(no -50%)={len(f)}  open/unresolved={len(o)}"
                     f"  P(burst|resolved)={len(b) / max(1, len(b) + len(f)):.0%}")
        summary[f"K{K:g}"] = dict(counts=dict(triggers=len(a), burst=len(b), faded=len(f), open=len(o)))
        summary[f"K{K:g}"]["burst_all"] = render(f"K={K:g} BURST, all classes", b, lines)
        if K == PRIMARY_K:
            summary["K3_ex_crypto"] = render("K=3 BURST ex-crypto", b[b.cls != "crypto"], lines)
            for c in sorted(b.cls.unique()):
                summary[f"K3_cls_{c}"] = render(f"K=3 BURST class={c}", b[b.cls == c], lines)
            for lo, hi in [(1, 3), (3, 5), (5, 10), (10, 1e9)]:
                g = b[(b.run12 >= lo) & (b.run12 < hi)]
                summary[f"K3_run12_{lo}_{hi:g}"] = render(f"K=3 BURST final-12m run {lo}x-{hi:g}x", g, lines)
            for lo, hi in [(1900, 1999), (2000, 2003), (2004, 2012), (2013, 2019), (2020, 2030)]:
                g = b[(b.peak_year >= lo) & (b.peak_year <= hi)]
                summary[f"K3_years_{lo}_{hi}"] = render(f"K=3 BURST peak years {lo}-{hi}", g, lines)
            # one observation per peak-year cluster (median), to damp correlated episodes
            cl = b.groupby("peak_year")[METRICS].median()
            summary["K3_year_cluster_medians"] = render("K=3 BURST — peak-year cluster medians", cl, lines)
            # analogue to the current case: big run AND already -50% within 6 months
            g = b[(b.run12 >= 5) & (b.dd_6m >= 0.5)]
            summary["K3_analog_run5_dd6m50"] = render("K=3 BURST analogue: run12>=5x AND -50% inside 6 months", g, lines)
            if len(g):
                lines.append(f"  share where final low was <10% below the 6-month low: {(g.final_vs_6m_low >= 0.9).mean():.0%}")
                lines.append(f"  share recovered above peak within 5y: {g.recovered.mean():.0%}")
            g = b[b.dd_6m >= 0.5]
            summary["K3_analog_dd6m50"] = render("K=3 BURST analogue: -50% inside 6 months (any run)", g, lines)
            if len(g):
                lines.append(f"  share where final low was <10% below the 6-month low: {(g.final_vs_6m_low >= 0.9).mean():.0%}")
            # anchor tightness: p90/p10 of trough relative to each anchor
            lines.append("\n== K=3 anchor tightness (p90/p10 of trough ÷ anchor; lower = tighter geometry)")
            for m in ["trough_vs_p3", "trough_vs_p6", "trough_vs_p12", "trough_vs_p24", "trough_vs_trigger"]:
                x = b[m].replace([np.inf, -np.inf], np.nan).dropna()
                if len(x) > 5:
                    lines.append(f"  {m:<20} n={len(x):<4} p10={x.quantile(.1):.2f} p50={x.quantile(.5):.2f} "
                                 f"p90={x.quantile(.9):.2f} spread={x.quantile(.9) / x.quantile(.1):.1f}x")
            x = (1 - b["drawdown"]).dropna()
            lines.append(f"  {'trough_vs_peak':<20} n={len(x):<4} p10={x.quantile(.1):.2f} p50={x.quantile(.5):.2f} "
                         f"p90={x.quantile(.9):.2f} spread={x.quantile(.9) / x.quantile(.1):.1f}x")
            lines.append(f"\n  share of bursts whose trough fell below the price 12m before peak: {(b.trough_vs_p12 < 1).mean():.0%}")
            lines.append(f"  share below price 6m before peak: {(b.trough_vs_p6 < 1).mean():.0%}")
            lines.append(f"  share below price 3m before peak: {(b.trough_vs_p3 < 1).mean():.0%}")
            lines.append(f"  share below the trigger price: {(b.trough_vs_trigger < 1).mean():.0%}")

    cols = ["ticker", "K", "status", "resolved", "trigger_date", "peak_date", "peak_px", "trough_date",
            "trough_px", "run12", "drawdown", "giveback12", "trough_vs_p12", "days_peak_to_trough"]
    lines.append("\n== memory names, all K=3 episodes")
    lines.append(ep[(ep.K == 3) & (ep.cls == "memory")][cols].round(3).to_string(index=False))
    lines.append("\n== K=3 episodes still open / unresolved")
    lines.append(ep[(ep.K == 3) & (~ep.resolved | (ep.status == "open"))][cols].round(3).to_string(index=False))
    lines.append("\n== K=5 resolved bursts (full list)")
    lines.append(ep[(ep.K == 5) & ep.resolved & (ep.status == "burst")][cols].sort_values("peak_date").round(3).to_string(index=False))

    txt = "\n".join(lines)
    (OUT / "summary.txt").write_text(txt)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    print(txt, flush=True)


if __name__ == "__main__":
    main()
