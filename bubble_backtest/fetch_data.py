#!/usr/bin/env python3
"""Stage 1 — fetch daily closes for the bubble-backtest universe and snapshot them.

Writes (under bubble_backtest/data/):
  prices.npz        one entry per ticker: "<t>|d" = int32 day-diffs, "<t>|c" = float32 adj closes
  meta.csv          ticker, class, source, rows, first, last, dead (series ended = delisted)
  hynix_raw.csv     000660.KS unadjusted OHLC (price levels as seen on screen)

Sources: Yahoo (yfinance, split+dividend adjusted). FMP for (a) US tickers Yahoo no longer
serves and (b) a curated list of DELISTED bubble casualties, so the sample is not
survivors-only. A delisted series is accepted only if its last bar is old (ticker-reuse guard).
"""
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
DATA.mkdir(parents=True, exist_ok=True)

UNIVERSE = {
    "index": """^IXIC ^GSPC ^DJI ^NDX ^RUT ^SOX ^N225 ^HSI 000001.SS 399001.SZ ^TWII ^KS11 ^KQ11
        ^BSESN ^BVSP ^MXX ^GDAXI ^FTSE ^FCHI ^STOXX50E ^NBI ^HUI ^JKSE ^MERV ^TA125.TA ^NSEI
        ARKK XBI KWEB TAN ICLN LIT URA GDX GDXJ XHB XLE XLF EWZ EWJ EWY EWT FXI REMX JETS
        ^TECDAX ^SSMI ^AEX ^OMX ^ATX ^IBEX ^KLSE ^STI ^SET.BK ^AXJO ^GSPTSE ^VNINDEX.VN
        QQQ SMH IBB XME XOP OIH KRE ITB PBW QCLN BOTZ ARKG ARKW IPO BLOK MJ SIL COPX SLX""",
    "commodity": """GC=F SI=F CL=F NG=F HG=F PL=F PA=F ZW=F ZC=F ZS=F KC=F CC=F SB=F CT=F OJ=F
        HO=F RB=F ZO=F ZR=F LE=F HE=F BZ=F ZL=F ZM=F""",
    "crypto": """BTC-USD ETH-USD XRP-USD LTC-USD DOGE-USD SOL-USD ADA-USD BNB-USD LINK-USD
        DOT-USD AVAX-USD XLM-USD XMR-USD ETC-USD BCH-USD TRX-USD""",
    "memory": """MU 000660.KS 005930.KS WDC STX SNDK 2408.TW 285A.T RMBS SIMO 2344.TW 042700.KS
        2337.TW 3260.TWO 8299.TWO 6239.TW 4967.TW 3006.TW""",
    "semis": """NVDA AMD INTC TXN AMAT LRCX KLAC ASML TSM QCOM AVGO MRVL SMCI ON MCHP ADI NXPI
        TER ENTG AMKR COHR LSCC SWKS QRVO CRUS 2330.TW 8035.T 6857.T 6146.T ARM ALAB CRDO
        IFX.DE STM ASML.AS UMC ASX MPWR AXTI ACLS FORM ONTO CAMT NVMI AEHR WOLF
        2454.TW 2303.TW 3711.TW 3034.TW 3443.TW 3661.TW 5274.TWO 3529.TWO 2379.TW 6415.TW
        6920.T 7735.T 6723.T 4062.T 6526.T 6963.T 6323.T 7729.T 3436.T 4063.T
        BESI.AS ASM.AS SOI.PA AIXA.DE SMHN.DE WAF.DE MELE.BR NOD.OL
        000990.KS 058470.KS 403870.KQ 240810.KQ 036930.KQ 095340.KQ 039030.KQ 357780.KQ
        PLAB KLIC UCTT ICHR COHU VECO PDFS POWI SLAB SITM MTSI SMTC DIOD VSH AMBA LITE CIEN
        MXL NVTS INDI IPGP HIMX SYNA RMBS CEVA DSPG NVEC IMOS GFS TSEM""",
    "tech": """CSCO ORCL MSFT AMZN EBAY GLW NOK ERIC VIAV NTAP AKAM VRSN ADBE AAPL IBM INTU
        SANM JBL FLEX CLS EXTR LUMN BKNG CHKP SAP SONY 9984.T 6758.T DELL HPQ GOOGL META NFLX
        BB GRMN BIDU SOHU NTES JD 0700.HK BABA PDD SE MELI SHOP ZM PTON ROKU DOCU TDOC SNOW
        PLTR UPST AFRM TWLO OKTA NET CRWD DDOG PINS SNAP ETSY W CVNA APP HOOD COIN MSTR RIOT
        MARA AI SOUN BBAI IONQ RGTI QBTS CRWV NBIS ANET FFIV YELP GPRO FSLY
        NOKIA.HE DTE.DE SAP.DE 4755.T 7974.T 035720.KS 035420.KS
        CRM NOW WDAY ADSK ANSS CDNS SNPS TEAM ZS PANW FTNT MDB ESTC HUBS VEEV TTD RBLX U
        ABNB DASH LMND OPEN SOFI CHWY FVRR SPOT PYPL FUBO SKLZ CLOV KOSS GRAB CPNG BMBL PATH
        DOCS DUOL RDDT HIMS CAVA ONON BILI IQ TME FUTU TIGR NIU DQ GDS EH XYZ TOST SMAR BOX
        STX T VZ S CMCSA DIS SIRI TZOO AXON MSI TXT LPL AUO
        3008.TW 2498.TW 2317.TW 2382.TW 3231.TW 6669.TW 2376.TW 2377.TW 2357.TW
        6861.T 6098.T 4385.T 3659.T 2413.T 4478.T 6594.T 6981.T 6762.T 6954.T 6501.T 9983.T
        5803.T 5801.T 7011.T 7012.T 7013.T
        ADYEN.AS UBI.PA ZAL.DE TMV.DE HFG.DE DHER.DE SOW.DE OCDO.L AUTO.L
        300059.SZ 002415.SZ 000725.SZ 600030.SS 601318.SS 600036.SS 000002.SZ 300750.SZ
        1810.HK 3690.HK 9988.HK 0981.HK 1347.HK 2382.HK 0992.HK
        RELIANCE.NS INFY.NS TCS.NS WIPRO.NS ADANIENT.NS YESBANK.NS SUZLON.NS DLF.NS RPOWER.NS""",
    "ev_clean": """TSLA NIO XPEV LI LCID RIVN QS PLUG FCEL BLDP BE ENPH SEDG RUN FSLR CSIQ JKS
        BLNK CHPT 1211.HK 002594.SZ 086520.KQ 247540.KQ ALB SQM MP OKLO SMR
        VST CEG CCJ UEC DNN NNE ARRY STEM HYLN WKHS
        051910.KS 006400.KS 373220.KS 003670.KS 066970.KQ
        VWS.CO ORSTED.CO NDX1.DE S92.DE VAR1.DE ITM.L CWR.L NEL.OL REC.OL SGL.DE ENR.DE
        601012.SS 002459.SZ 300274.SZ 002460.SZ 002466.SZ PLS.AX LTR.AX LYC.AX""",
    "bio_consumer": """MRNA BNTX NVAX 068270.KS 028300.KQ BYND TLRY CGC ACB CROX DECK CELH GME AMC
        SPCE RKLB ASTS DDD SSYS MNKD BHC ISRG LULU CMG MNST HLF ELF
        AMGN BIIB GILD VRTX REGN ILMN INCY EXEL NKTR SRPT BLUE CRSP NTLA EDIT BEAM SAVA VXRT
        INO OCGN SHAK DJT HKD 196170.KQ 087010.KQ 000100.KS 207940.KS
        NOVO-B.CO LLY NVO 4568.T 4519.T WING TPR CPRI FOSL UA UAA SKX NKE SBUX""",
    "cyclical": """LEN DHI PHM TOL KBH HOV BZH XOM PBR VALE RIO BHP FCX CLF AA MOS CF NEM GOLD
        AEM KGC PAAS WPM CDE HL 601857.SS 600519.SS 005490.KS VOW.DE 0388.HK ZIM
        DAC GSL SBLK BTU AR RRC
        010140.KS 009540.KS 010620.KS 042660.KS 034020.KS 000720.KS 011200.KS 012450.KS
        267260.KS 298040.KS 005380.KS 000270.KS 329180.KS 064350.KS 079550.KS
        2603.TW 2609.TW 2615.TW RHM.DE CBK.DE DBK.DE VOW3.DE SIE.DE NAS.OL FRO GOGL
        C BAC GS MS AIG GE BA CAT DE F GM UAL DAL AAL CCL RCL NCLH MGM WYNN LVS
        OXY DVN APA HAL SLB RIG VAL NE TDW FANG CTRA EQT CHK LNG
        9101.T 9104.T 9107.T 8306.T 8411.T 7203.T 8058.T 8031.T
        TECK CCO.TO NTR SCCO MT NUE STLD ATI CENX ACH HBM""",
}

# Delisted bubble casualties (FMP only). Accepted only when the series is genuinely dead.
DELISTED = """YHOO JAVA EMC NT WCOM GBLX EXDS INKT ARBA CMRC ICGE BVSN VIGN ITWO VERT ETYS DCLK
    CNET ELNK RNWK OPWV PHCM SCMR ONIS SDLI FDRY BRCD EMLX QLGC VRTS SEBL PSFT BEAS RBAK NSM LSI
    AMCC PMCS VTSS TQNT RFMD CNXT ANAD AVNX OCLR FNSR TLAB ADCT CMVT PWAV PALM HAND NOVL CPQ GTW
    TWX BRCM XLNX ATML FCS IDTI CY MXIM ISIL IRF OVTI SIMG STEC FIO LEXR SSTI MOLX LLTC ZRAN
    WFR SUNE LDK STP TSL YGE HSOL JASO ESLR ENER SPWR NOVA ANR WLT PCX JRCC DRYS EXM OCNF TBSI
    EGLE MCP GMCR LNKD TWTR FIT ZNGA SCTY NTRI XMSR PRST IOM USRX ETFC CELG ALXN ICPT SRNE DNDN
    PCYC MDVN KITE JUNO BBBY EXPR WISH NKLA FSR RIDE GOEV SIVB FRC ATVI SGEN LEH BSC WM FNM FRE
    CFC MER SD SWN X ARCH JNPR CTXS RHT VMW SPLK NXTL LVLT Q WIN FTR CMGI LCOS KANA AGIL MERQ
    BOBJ COGN HYSL SYBS CPWR SGI RIMM MOT ALA SONS AFCI NUFO CORV ARMH ERTS AMLN IMCL MEDI GENZ
    DNA CEPH HGSI MLNM SEPR ABGX PDLI AFFX CRA INCY ENZN ICOS TRMS VPHM ONXX QI SPSN ELPDF
    CHINA SINA YOKU RENN DANG QIHU SFUN WUBA MOMO HTHT CTRP NTES PTR ACH SNP LFC CHU CHL CEO
    MNK ENDP VRX TEVA AKRX CNC APC DNR HK OAS WLL SN XEC ECA LINE BBEP PVA UPL CHKR FST XCO
    AKS MTL FMCN ASIA UTSI NTE LONG JRJC GA PWRD SHANDA SNDA NCTY GIGM TOMO"""

TICKERS = {}
for cls, s in UNIVERSE.items():
    for t in s.split():
        TICKERS.setdefault(t, cls)
DELISTED_LIST = [t for t in dict.fromkeys(DELISTED.split()) if t not in TICKERS]
DEAD_BEFORE = pd.Timestamp("2025-06-01")
FMP = "https://financialmodelingprep.com/stable"


def fetch_yahoo(tickers):
    import yfinance as yf
    out = {}
    for i in range(0, len(tickers), 25):
        batch = tickers[i:i + 25]
        df = None
        for attempt in range(3):
            try:
                df = yf.download(batch, period="max", interval="1d", auto_adjust=True,
                                 progress=False, threads=True, group_by="ticker")
                break
            except Exception as e:  # noqa: BLE001
                print(f"  batch {i} attempt {attempt} failed: {e}", flush=True)
                time.sleep(10)
        if df is None or df.empty:
            continue
        for t in batch:
            try:
                s = df[t]["Close"].dropna()
                if len(s) > 0:
                    out[t] = s
            except Exception:  # noqa: BLE001
                pass
        print(f"  yahoo {min(i + 25, len(tickers))}/{len(tickers)} ok={len(out)}", flush=True)
        time.sleep(1.5)
    return out


_last = [0.0]


def fmp_get(path, key, **params):
    import requests
    params["apikey"] = key
    for attempt in range(4):
        wait = 0.25 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = requests.get(f"{FMP}/{path}", params=params, timeout=60)
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code != 200:
            return None
        try:
            js = r.json()
        except Exception:  # noqa: BLE001
            return None
        if isinstance(js, dict) and "Error Message" in js:
            return None
        return js
    return None


def fetch_fmp(t, key, start="1980-01-01"):
    """Dividend-adjusted EOD (fallback: full), paginated backwards past the page cap."""
    for variant in ("dividend-adjusted", "full"):
        frames, to = [], None
        for _ in range(12):
            p = {"symbol": t, "from": start}
            if to:
                p["to"] = to
            js = fmp_get(f"historical-price-eod/{variant}", key, **p)
            rows = js.get("historical", js) if isinstance(js, dict) else js
            if not isinstance(rows, list) or not rows:
                break
            df = pd.DataFrame(rows)
            if "date" not in df.columns:
                break
            frames.append(df)
            if len(rows) < 4999:
                break
            to = (pd.to_datetime(df["date"]).min() - pd.Timedelta(days=1)).date().isoformat()
        if frames:
            df = pd.concat(frames, ignore_index=True).drop_duplicates("date")
            col = next((c for c in ("adjClose", "close") if c in df.columns), None)
            if col is None:
                continue
            s = pd.Series(pd.to_numeric(df[col], errors="coerce").values,
                          index=pd.to_datetime(df["date"])).sort_index().dropna()
            if len(s) > 0:
                return s, variant
    return None, ""


def clean(s):
    s = s[~s.index.duplicated()].sort_index()
    s.index = pd.DatetimeIndex(s.index).tz_localize(None)
    s = s[s.index.dayofweek < 5]      # crypto -> weekday rows (~260/yr like equities)
    s = s[s > 0].astype(float)
    if len(s) < 5:
        return s
    v = s.values
    prev, nxt = np.roll(v, 1), np.roll(v, -1)
    bad = ((v > 3 * prev) & (v > 3 * nxt)) | ((v < prev / 3) & (v < nxt / 3))
    bad[0] = bad[-1] = False
    return s[~bad]


def main():
    key = os.environ.get("FMP_API_KEY", "")
    tickers = list(TICKERS)
    print(f"universe: {len(tickers)} live + {len(DELISTED_LIST)} delisted candidates", flush=True)
    raw = fetch_yahoo(tickers)
    meta, series = [], {}

    def add(t, cls, src, s):
        s = clean(s)
        if len(s) < 300:
            meta.append(dict(ticker=t, cls=cls, status="no_content", source=src, rows=len(s)))
            return
        dead = bool(s.index[-1] < DEAD_BEFORE)
        series[t] = s
        meta.append(dict(ticker=t, cls=cls, status="data_extracted", source=src, rows=len(s),
                         first=s.index[0].date().isoformat(), last=s.index[-1].date().isoformat(),
                         dead=dead))

    for t in tickers:
        s, src = raw.get(t), "yahoo"
        if s is None and key and t.replace("-", "").isalpha():
            s, v = fetch_fmp(t, key)
            src = f"fmp:{v}"
        if s is None:
            meta.append(dict(ticker=t, cls=TICKERS[t], status="fetch_failed", source="", rows=0))
            continue
        add(t, TICKERS[t], src, s)
    print(f"live series ok: {len(series)}", flush=True)

    n_dead = 0
    if key:
        for i, t in enumerate(DELISTED_LIST):
            s, v = fetch_fmp(t, key)
            if s is None:
                meta.append(dict(ticker=t, cls="delisted", status="fetch_failed", source="fmp", rows=0))
                continue
            if s.index[-1] >= DEAD_BEFORE:      # ticker re-used by a live company -> reject
                meta.append(dict(ticker=t, cls="delisted", status="rejected_alive", source=f"fmp:{v}",
                                 rows=len(s), last=s.index[-1].date().isoformat()))
                continue
            add(t + "~", "delisted", f"fmp:{v}", s)
            n_dead += 1
            if (i + 1) % 25 == 0:
                print(f"  fmp delisted {i + 1}/{len(DELISTED_LIST)} accepted={n_dead}", flush=True)
    print(f"delisted accepted: {n_dead}", flush=True)

    arrs = {}
    for t, s in series.items():
        days = (s.index.values.astype("datetime64[D]").astype(np.int64)).astype(np.int32)
        arrs[f"{t}|d"] = np.diff(days, prepend=0).astype(np.int32)
        arrs[f"{t}|c"] = s.values.astype(np.float32)
    np.savez_compressed(DATA / "prices.npz", **arrs)
    pd.DataFrame(meta).to_csv(DATA / "meta.csv", index=False)

    try:
        import yfinance as yf
        h = yf.download("000660.KS", period="max", interval="1d", auto_adjust=False, progress=False)
        if isinstance(h.columns, pd.MultiIndex):
            h.columns = h.columns.get_level_values(0)
        h[h.index >= "2023-01-01"].round(1).to_csv(DATA / "hynix_raw.csv")
        print(f"hynix raw rows: {len(h)} last={h.index[-1].date()} close={float(h['Close'].iloc[-1]):,.0f}")
    except Exception as e:  # noqa: BLE001
        print(f"hynix raw fetch failed: {e}")

    m = pd.DataFrame(meta)
    print(m.groupby(["cls", "status"]).size().to_string(), flush=True)
    sz = (DATA / "prices.npz").stat().st_size / 1e6
    print(f"prices.npz {sz:.1f} MB, series={len(series)}", flush=True)
    if len(series) < 100:
        sys.exit(1)


if __name__ == "__main__":
    main()
