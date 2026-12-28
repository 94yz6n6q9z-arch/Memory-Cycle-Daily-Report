"""Temporary, only on this branch: raw material for testing two rules of the weekly report against history.

Prices since 2009, what Yahoo knows about analyst actions, and headlines about price targets since May 2026.
No AI, no email, no secrets. Everything is written to out/.
"""
import csv
import json
import sys
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import feedparser
import requests
import yfinance as yf

OUT = Path("out")
OUT.mkdir(exist_ok=True)
notes = []


def note(text):
    print(text, flush=True)
    notes.append(text)


def prices():
    for symbol in ("000660.KS", "005930.KS", "MU", "^GSPC", "^SOX", "SKHY"):
        try:
            f = yf.download(symbol, start="2009-01-01", interval="1d", auto_adjust=False, progress=False)
            if hasattr(f.columns, "levels"):
                f.columns = f.columns.get_level_values(0)
            name = symbol.replace("^", "").replace(".", "_")
            f = f[["Open", "High", "Low", "Close", "Adj Close", "Volume"]].round(4)
            f.to_csv(OUT / f"prices_{name}.csv")
            note(f"prices {symbol}: {len(f)} days, {f.index[0].date()} to {f.index[-1].date()}")
        except Exception as e:
            note(f"prices {symbol}: {type(e).__name__} {str(e)[:120]}")


def table(frame):
    if frame is None or not hasattr(frame, "reset_index"):
        return frame if isinstance(frame, dict) else None
    return json.loads(frame.reset_index().to_json(orient="records", date_format="iso"))


def analysts():
    for symbol in ("MU", "SKHY", "000660.KS", "005930.KS", "SNDK", "WDC"):
        t, found = yf.Ticker(symbol), {}
        for what in ("upgrades_downgrades", "eps_trend", "eps_revisions", "earnings_estimate", "analyst_price_targets",
                     "recommendations"):
            try:
                found[what] = table(getattr(t, what))
            except Exception as e:
                found[what] = None
                note(f"{symbol} {what}: {type(e).__name__} {str(e)[:100]}")
            size = len(found[what]) if found[what] else 0
            note(f"{symbol} {what}: {size} entries")
            time.sleep(0.5)
        (OUT / f"analysts_{symbol.replace('.', '_')}.json").write_text(
            json.dumps(found, ensure_ascii=False, indent=0), encoding="utf-8")


SEARCHES = [        # query, language
    ("SK하이닉스 목표주가 하향", "ko"), ("모건스탠리 SK하이닉스 목표주가", "ko"), ("골드만삭스 SK하이닉스 목표주가", "ko"),
    ("외국계 IB 삼성전자 SK하이닉스 목표가", "ko"), ("SK하이닉스 목표주가 상향", "ko"),
    ("SK Hynix price target cut", "en"), ("Micron price target lowered", "en"), ("Morgan Stanley memory semiconductor", "en"),
    ("Goldman Sachs SK Hynix Micron", "en"), ("memory analyst downgrade", "en"),
]


def headlines():
    rows, asked, refused = {}, 0, 0
    for query, language in SEARCHES:
        start = date(2026, 5, 1)
        while start < date(2026, 12, 29):
            end = min(start + timedelta(days=16), date(2026, 12, 30))
            place = "hl=ko&gl=KR&ceid=KR:ko" if language == "ko" else "hl=en-US&gl=US&ceid=US:en"
            q = urllib.parse.quote(f"{query} after:{start} before:{end}")
            asked += 1
            try:
                answer = requests.get(f"https://news.google.com/rss/search?q={q}&{place}", timeout=20,
                                      headers={"User-Agent": "Mozilla/5.0"})
                if answer.status_code != 200:
                    refused += 1
                    time.sleep(8)
                else:
                    for e in feedparser.parse(answer.content).entries:
                        day = time.strftime("%Y-%m-%d", e.published_parsed) if e.get("published_parsed") else ""
                        source = (e.get("source") or {}).get("title", "")
                        rows.setdefault((e.title, source), (day, query))
            except Exception as e:
                refused += 1
                note(f"{query} {start}: {type(e).__name__}")
            time.sleep(1.2)
            start = end
    with open(OUT / "headlines.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["day", "title", "source", "query"])
        for (title, source), (day, query) in sorted(rows.items(), key=lambda x: x[1][0]):
            w.writerow([day, title, source, query])
    note(f"headlines: {len(rows)} from {asked} searches, {refused} refused")


for step in (prices, analysts, headlines):
    begun = time.monotonic()
    try:
        step()
    except Exception as e:
        note(f"{step.__name__}: {type(e).__name__} {str(e)[:200]}")
    note(f"{step.__name__}: {time.monotonic() - begun:.0f} s")
(OUT / "notes.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
