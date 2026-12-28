"""Which pages with the DRAM contract prices can the machines that build the report read? Second round.

Temporary. Uses the headers of the live report. No AI, no email, no secrets. Writes access_check.txt.
"""
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.data.news import HEADERS  # noqa: E402

PRICE = re.compile(r"DDR5[^.]{0,40}16\s*-?\s*(?:Gb|gigabit|기가)|16-gigabit DDR5|고정거래가격|고정가격|fixed (?:transaction )?price", re.I)


def get(url):
    begun = time.monotonic()
    try:
        answer = requests.get(url, headers={**HEADERS, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
                              timeout=(8, 15))
    except Exception as error:
        return None, f"NO ANSWER {type(error).__name__}"
    if (answer.encoding or "").lower() == "iso-8859-1":
        answer.encoding = answer.apparent_encoding
    return answer, f"status {answer.status_code}, {len(answer.content)} bytes, {time.monotonic() - begun:.1f} s"


def plain(answer):
    soup = BeautifulSoup(answer.text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True))


def around(text, pattern, before, after, most):
    out, end = [], 0
    for hit in pattern.finditer(text):
        if hit.start() >= end and len(out) < most:
            end = hit.end() + after
            out.append("  … " + text[max(0, hit.start() - before):end] + " …")
    return out or ["  (nothing found)"]


def release(url):
    """The whole text of a TrendForce release, to compare with the forecasts on file."""
    page, how = get(url)
    out = [f"\n### release {url}", how]
    if page is not None and page.ok:
        text = plain(page)
        start = max(text.find("Says TrendForce"), 0)
        out += around(text, re.compile(r"DRAM[^.]{0,200}(?:QoQ|contract price)|1Q27|4Q26", re.I), 200, 500, 8)
        out.append(f"  length {len(text)}, title at {start}")
    return out


def centre():
    url = "https://www.trendforce.com/presscenter/news"
    page, how = get(url)
    out = [f"\n### press centre, list {url}", how]
    if page is not None and page.ok:
        soup, seen = BeautifulSoup(page.text, "html.parser"), set()
        for a in soup.select("a[href*='/presscenter/news/']"):
            link, title = urljoin(url, a["href"]), re.sub(r"\s+", " ", a.get_text(" ", strip=True))
            if link not in seen and len(title) > 20:
                seen.add(link)
                out.append(f"  {link} | {title[:150]}")
    return out


def press(url):
    page, how = get(url)
    out = [f"\n### press {url}", how]
    if page is not None and page.ok:
        out += around(plain(page), PRICE, 200, 350, 3)
    return out


def search(name, url):
    page, how = get(url)
    out = [f"\n### {name}\n{url}", how]
    if page is not None and page.ok:
        for item in re.findall(r"<item>(.*?)</item>", page.text, re.S)[:12]:
            title = re.search(r"<title>(.*?)</title>", item, re.S)
            link = re.search(r"<link>(.*?)</link>", item, re.S)
            when = re.search(r"<pubDate>(.*?)</pubDate>", item, re.S)
            out.append(f"  - {(title[1] if title else '')[:110]} | {(when[1] if when else '')[:16]} | {(link[1] if link else '')[:230]}")
    return out


TF = "https://www.trendforce.com/presscenter/news/"
JOBS = [(release, TF + "20261127-13327.html"), (release, TF + "20261201-13333.html"), (release, TF + "20260930-13258.html"),
        (centre,)]
JOBS += [(press, u) for u in (
    "https://www.techi.com/south-korea-november-chip-exports-record-half-of-exports-micron-sk-hynix/",
    "https://fourweekmba.com/ai-chips-hit-52-of-koreas-november-exports-up-from-28/",
    "https://www.fnnews.com/news/202612020601538625",
    "https://www.wowtv.co.kr/NewsCenter/News/Read?articleId=A202611300185",
    "https://zdnet.co.kr/view/?no=20261030163628",
    "https://m.seoul.co.kr/news/economy/2026/03/01/20260301500117?cp=seoul",
    "https://en.sedaily.com/business/2026/12/22/ddr5-spot-prices-slide-17-percent-in-two-months-falling",
    "https://koreatimes.co.kr/economy/20261201/koreas-monthly-exports-hit-1216-bil-in-november-on-record-chip-sales",
    "https://imnews.imbc.com/news/2026/econo/article/6869778_36932.html")]
JOBS += [(search, name, url) for name, url in (
    ("Bing News, Korean", "https://www.bing.com/news/search?format=rss&setmkt=ko-KR&q=" + quote("DDR5 16Gb 고정가격 수출입 동향")),
    ("Bing News, English", "https://www.bing.com/news/search?format=rss&setmkt=en-US&q=" + quote("DDR5 16Gb contract price November Korea exports")),
    ("Google News, English", "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q=" + quote('DDR5 16Gb "contract price" Korea exports when:40d')),
    ("Google News, Korean", "https://news.google.com/rss/search?hl=ko&gl=KR&ceid=KR:ko&q=" + quote('D램 고정거래가격 when:40d')))]

with ThreadPoolExecutor(8) as pool:
    done = [pool.submit(*job) for job in JOBS]
    lines = [line for f in done for line in f.result()]
print("\n".join(lines))
open("access_check.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
