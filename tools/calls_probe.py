"""Temporary, only on this branch: which news searches bring the steps of analyst houses?

Every search is sent for single weeks of 2026 in which the steps are known. No AI, no email, no secrets.
"""
import csv
import time
import urllib.parse
from pathlib import Path

import feedparser
import requests

OUT = Path("out")
OUT.mkdir(exist_ok=True)
WEEKS = [("2026-06-26", "2026-07-04"), ("2026-07-24", "2026-08-01"), ("2026-11-06", "2026-11-14"), ("2026-11-20", "2026-11-28"),
         ("2026-12-04", "2026-12-12"), ("2026-12-11", "2026-12-19"), ("2026-12-18", "2026-12-26")]
SEARCHES = [
    ("Micron price target", "en"), ("Micron price target cut", "en"), ("Micron price target by analysts at", "en"),
    ("Micron downgrade", "en"), ("Micron analyst", "en"), ("SK Hynix target price", "en"), ("SK Hynix price target cut", "en"),
    ("Samsung Electronics price target", "en"), ("memory analyst upgrade downgrade", "en"),
    ("Morgan Stanley memory semiconductor", "en"), ("Goldman Sachs SK Hynix Micron", "en"), ("JPMorgan memory DRAM analyst", "en"),
    ("SK하이닉스 목표주가", "ko"), ("SK하이닉스 목표주가 하향", "ko"), ("삼성전자 목표주가 하향", "ko"),
    ("모건스탠리 SK하이닉스 목표주가", "ko"), ("골드만삭스 SK하이닉스 목표주가", "ko"), ("외국계 IB 삼성전자 SK하이닉스 목표가", "ko"),
    ("마이크론 목표주가", "ko"),
]
PLACE = {"en": "hl=en&gl=US&ceid=US:en", "ko": "hl=ko&gl=KR&ceid=KR:ko"}

rows, asked, refused = [], 0, 0
for begin, end in WEEKS:
    for query, language in SEARCHES:
        q = urllib.parse.quote(f"{query} after:{begin} before:{end}")
        for attempt in range(3):
            asked += 1
            try:
                answer = requests.get(f"https://news.google.com/rss/search?q={q}&{PLACE[language]}", timeout=20,
                                      headers={"User-Agent": "Mozilla/5.0"})
            except requests.RequestException as e:
                print(query, begin, type(e).__name__, flush=True)
                time.sleep(5)
                continue
            if answer.status_code == 200:
                for n, e in enumerate(feedparser.parse(answer.content).entries, 1):
                    day = time.strftime("%Y-%m-%d", e.published_parsed) if e.get("published_parsed") else ""
                    rows.append([begin, query, language, n, day, e.title, (e.get("source") or {}).get("title", "")])
                break
            refused += 1
            time.sleep(8)
        time.sleep(1)
with open(OUT / "calls.tsv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["week", "query", "language", "place", "day", "title", "source"])
    w.writerows(rows)
print(f"{len(rows)} headlines from {asked} searches, {refused} refused")
