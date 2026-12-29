"""Temporary, only on this branch: which news searches bring the steps of analyst houses?

The final searches, for every week since May 2026, to complete the memory. No AI, no email, no secrets.
"""
import csv
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import feedparser
import requests

OUT = Path("out")
OUT.mkdir(exist_ok=True)
FIRST, LAST = date(2026, 5, 1), date(2026, 12, 30)
WEEKS = [(str(FIRST + timedelta(days=7 * n)), str(FIRST + timedelta(days=7 * n + 7))) for n in range((LAST - FIRST).days // 7 + 1)]
SEARCHES = [
    ("Micron price target", "en"), ("Micron price target cut", "en"), ("Samsung Electronics price target", "en"),
    ("SK Hynix target price", "en"),
    ("SK하이닉스 목표주가 하향", "ko"), ("SK하이닉스 목표주가", "ko"), ("마이크론 목표주가", "ko"),
    ("모건스탠리 SK하이닉스 목표주가", "ko"), ("골드만삭스 SK하이닉스 목표주가", "ko"),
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
        time.sleep(0.7)
with open(OUT / "calls_all.tsv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["week", "query", "language", "place", "day", "title", "source"])
    w.writerows(rows)
print(f"{len(rows)} headlines from {asked} searches, {refused} refused")
