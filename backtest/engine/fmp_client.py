"""Rate-limited, resilient FMP /stable client (audited endpoints only)."""
from __future__ import annotations

import time

import pandas as pd
import requests

BASE = "https://financialmodelingprep.com/stable"


class FMP:
    def __init__(self, api_key: str, calls_per_min: int = 250):
        self.key = api_key
        self.min_interval = 60.0 / calls_per_min
        self._last = 0.0
        self.n_calls = 0
        self.n_errors = 0

    def get(self, path: str, **params):
        params["apikey"] = self.key
        for attempt in range(5):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            self.n_calls += 1
            try:
                r = requests.get(f"{BASE}/{path}", params=params, timeout=60)
            except Exception:
                time.sleep(2.0 * (attempt + 1))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(6.0 * (attempt + 1))
                continue
            if r.status_code != 200:
                self.n_errors += 1
                return None
            try:
                js = r.json()
            except Exception:
                self.n_errors += 1
                return None
            if isinstance(js, dict) and "Error Message" in js:
                self.n_errors += 1
                return None
            return js
        self.n_errors += 1
        return None

    # ---------------- endpoint wrappers ----------------

    def eod(self, symbol: str, variant: str, start: str) -> pd.DataFrame | None:
        """historical-price-eod/{full|dividend-adjusted|light}, paginated
        past the ~5000-row page cap by stepping `to` backwards."""
        frames, to = [], None
        for _ in range(12):
            p = {"symbol": symbol, "from": start}
            if to:
                p["to"] = to
            js = self.get(f"historical-price-eod/{variant}", **p)
            rows = js.get("historical", js) if isinstance(js, dict) else js
            if not isinstance(rows, list) or not rows:
                break
            df = pd.DataFrame(rows)
            if "date" not in df.columns:
                break
            frames.append(df)
            if len(rows) < 4999:
                break
            to = (pd.to_datetime(df["date"]).min()
                  - pd.Timedelta(days=1)).date().isoformat()
        if not frames:
            return None
        out = pd.concat(frames, ignore_index=True).drop_duplicates("date")
        out["symbol"] = symbol
        out["date"] = pd.to_datetime(out["date"])
        return out.sort_values("date")

    def statements(self, symbol: str, kind: str, limit: int = 400):
        """kind in {income-statement, balance-sheet-statement,
        cash-flow-statement}; period=quarter; as-reported w/ filing dates."""
        js = self.get(kind, symbol=symbol, period="quarter", limit=limit)
        if not isinstance(js, list) or not js:
            return None
        df = pd.DataFrame(js)
        df["symbol"] = symbol
        return df

    def splits(self, symbol: str):
        js = self.get("splits", symbol=symbol)
        if not isinstance(js, list) or not js:
            return None
        df = pd.DataFrame(js)
        df["symbol"] = symbol
        return df

    def profile(self, symbol: str):
        js = self.get("profile", symbol=symbol)
        if isinstance(js, list) and js:
            return js[0]
        return None

    def grades_historical(self, symbol: str):
        js = self.get("grades-historical", symbol=symbol, limit=500)
        if not isinstance(js, list) or not js:
            return None
        df = pd.DataFrame(js)
        df["symbol"] = symbol
        return df

    def stock_list(self):
        js = self.get("stock-list", limit=50000)
        return pd.DataFrame(js) if isinstance(js, list) and js else None

    def screener(self, exchange: str):
        """company-screener: active names on one exchange, with sector/
        marketCap/isEtf flags. Returns None if the plan lacks it."""
        js = self.get("company-screener", exchange=exchange, limit=10000)
        return pd.DataFrame(js) if isinstance(js, list) and js else None

    def delisted(self, max_pages: int = 1500, page_size: int = 100,
                 log: list | None = None):
        frames = []
        for page in range(max_pages):
            js = self.get("delisted-companies", page=page, limit=page_size)
            if js is None:                      # one retry per page
                js = self.get("delisted-companies", page=page,
                              limit=page_size)
            if not isinstance(js, list) or not js:
                if log is not None:
                    log.append(f"delisted page {page}: "
                               f"{'error' if js is None else 'empty'} -> stop")
                break
            frames.append(pd.DataFrame(js))
            if len(js) < page_size:
                if log is not None:
                    log.append(f"delisted pages fetched: {page + 1} "
                               f"(last page {len(js)} rows)")
                break
        return pd.concat(frames, ignore_index=True) if frames else None
