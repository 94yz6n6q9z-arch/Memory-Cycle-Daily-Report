"""Can the machines that build the report read the pages with the DRAM contract prices?

Temporary. Uses the same program and the same headers as the live report. No AI, no email, no secrets.
Writes access_check.txt.
"""
import re
import sys
import time
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, ".")
from src.data.news import HEADERS  # noqa: E402

MINISTRY = "https://www.motir.go.kr/kor/article/ATCL3f49a5a8c"
TITLE = "수출입 동향"
PRICE = re.compile(r"DDR5\s*\(?16\s*Gb|고정가격|고정거래가격", re.I)
OUT = []


def say(*parts):
    line = " ".join(str(p) for p in parts)
    print(line)
    OUT.append(line)


def get(name, url, **more):
    begun = time.monotonic()
    try:
        answer = requests.get(url, headers={**HEADERS, "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
                              timeout=30, **more)
    except Exception as error:
        say(f"\n### {name}\n{url}\nNO ANSWER {type(error).__name__}: {str(error)[:200]}")
        return None
    say(f"\n### {name}\n{url}\nstatus {answer.status_code}, {len(answer.content)} bytes, {time.monotonic() - begun:.1f} s, "
        f"type {answer.headers.get('content-type')}, server {answer.headers.get('server')}, "
        f"final {answer.url if answer.url != url else 'same address'}")
    if answer.encoding and answer.encoding.lower() == "iso-8859-1":
        answer.encoding = answer.apparent_encoding
    return answer


def around(text, pattern, before=160, after=420, most=4):
    end = 0
    n = 0
    for hit in pattern.finditer(text):
        if hit.start() < end:
            continue
        end = hit.end() + after
        say("  …", re.sub(r"\s+", " ", text[max(0, hit.start() - before):end]), "…")
        n += 1
        if n == most:
            break
    if not n:
        say("  (nothing found)")


def links(answer, pattern, most=12):
    soup = BeautifulSoup(answer.text, "html.parser")
    found = [(re.sub(r"\s+", " ", a.get_text(" ", strip=True))[:90], urljoin(answer.url, a["href"])[:200], str(a)[:260])
             for a in soup.find_all("a", href=True)
             if re.search(pattern, a.get_text(" ", strip=True)) or re.search(pattern, a["href"])]
    for text, href, raw in found[:most]:
        say("  link:", text, "|", href)
    say(f"  {len(found)} links fit")
    return found


def plain(answer):
    return BeautifulSoup(answer.text, "html.parser").get_text(" ", strip=True)


# 1. the ministry
for n in ("172476", "172360", "172145"):
    page = get(f"ministry, monthly report {n}", f"{MINISTRY}/{n}/view")
    if page is not None and page.ok:
        text = plain(page)
        say("  title:", BeautifulSoup(page.text, "html.parser").title)
        say("  characters of text:", len(text))
        around(text, PRICE)
        if n == "172476":
            links(page, r"attach|down|pdf|hwp", 8)
for name, url in (("ministry, list", MINISTRY),
                  ("ministry, list, searched", f"{MINISTRY}?searchCondition=1&searchKeyword={quote(TITLE)}&pageIndex=1")):
    page = get(name, url)
    if page is not None and page.ok:
        links(page, TITLE)
        links(page, r"rss", 5)

# 2. the government's news portal
page = get("korea.kr, monthly report of November 2025", "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156732361")
if page is not None and page.ok:
    around(plain(page), PRICE)
page = get("korea.kr, list of its feeds", "https://www.korea.kr/etc/rss.do")
if page is not None and page.ok:
    links(page, r"motie|motir|산업통상|pressrelease", 10)
for feed in ("dept_motir", "dept_motie", "pressrelease"):
    page = get(f"korea.kr, feed {feed}", f"https://www.korea.kr/rss/{feed}.xml")
    if page is not None and page.ok:
        titles = re.findall(r"<title>(.*?)</title>", page.text, re.S)
        say("  entries:", len(titles), "|", " | ".join(t.strip()[:60] for t in titles[:5]))

# 3. TrendForce
page = get("TrendForce, free contract table", "https://www.trendforce.com/price/dram/dram_contract")
if page is not None and page.ok:
    text = plain(page)
    around(text, re.compile(r"DRAM Contract Price\s*\("), 60, 900, 2)
for name, url in (("TrendForce, 27 November", "https://www.trendforce.com/presscenter/news/20261127-13327.html"),
                  ("TrendForce, 30 September", "https://www.trendforce.com/presscenter/news/20260930-13258.html"),
                  ("TrendForce, 3 July", "https://www.trendforce.com/presscenter/news/20260703-13134.html")):
    page = get(name, url)
    if page is not None and page.ok:
        around(plain(page), re.compile(r"\d+\s*[–-]\s*\d+\s*%"), 200, 200, 4)
page = get("TrendForce, monthly report of November (paid)", "https://www.trendforce.com/research/download/RP261130EV")
if page is not None and page.ok:
    around(plain(page), re.compile(r"contract price", re.I), 100, 400, 2)

# 4. other pages of the same company
for name, url in (("TrendForce China, contract table", "https://www.trendforce.cn/price/dram/dram_contract"),
                  ("DRAMX, prices", "https://www.dramx.com/Price/")):
    page = get(name, url)
    if page is not None and page.ok:
        around(plain(page), re.compile(r"合约价"), 40, 500, 2)
        links(page, r"合约", 8)

# 5. the search for news in Korean
query = quote('"DDR5 16Gb" 고정가격 when:40d')
page = get("Google News, Korean", f"https://news.google.com/rss/search?q={query}&hl=ko&gl=KR&ceid=KR:ko")
if page is not None and page.ok:
    titles = re.findall(r"<title>(.*?)</title>", page.text, re.S)
    say("  entries:", len(titles) - 1)
    for t in titles[1:9]:
        say("  -", t[:140])

open("access_check.txt", "w", encoding="utf-8").write("\n".join(OUT) + "\n")
