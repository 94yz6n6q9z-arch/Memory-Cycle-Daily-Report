"""What the headlines of the week say about the global analyst houses.

No free list names them for the two Korean stocks, and Yahoo's list for Micron ends in October 2026. The headlines do:
when Morgan Stanley or Goldman Sachs moves, ten papers print it on the same day. So all headlines with the name of such
a house and of a memory stock go to the large model in one question, for one to three cents a week. Korean houses come
from the table of Naver (analysts.from_table).

The model only copies. This code accepts a step if house, stock, amount and the copied words stand in the headline. A
word of advice needs two publishers, because one alone may have made a headline of half a sentence.
"""
from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

import json_repair

from src.config import SONNET_MODEL
from src.data.news import NewsItem
from src.weekly import analysts
from src.weekly.analysts import (ADVICE, ALL, DOWNGRADED, PROFIT, RATING, SELL, STOCKS, TARGET, UNSEEN, UPGRADED, Act,
                                 amount, grade, unit)
from src.weekly.collect import headline
from src.weekly.cost import Meter, text_of
from src.weekly.words import plain

logger = logging.getLogger(__name__)

MOST = 150                  # headlines per question; the busiest week of 2026 had 94
MAX_TOKENS = 8000
QUOTED = 2                  # words the copied piece must have at least
LISTED = {"$": ("Micron", "SK Hynix"), "₩": ("SK Hynix", "Samsung")}       # SK Hynix trades in New York as well
WON_FROM = 20_000           # no target in dollars is as high, none in won as low
TEXT = 300                  # characters of a summary shown below its title
NAMES = {
    "Morgan Stanley": r"morgan stanley|모[건간] ?스탠리", "Goldman Sachs": r"goldman|골드만", "JPMorgan": r"j\.?p\.? ?morgan|jp ?모[건간]|제이피모건",
    "Citi": r"\bciti(?:group|bank| research)?\b|씨티", "UBS": r"\bubs\b", "Bank of America": r"bank of america|\bbofa\b|뱅크오브아메리카",
    "Nomura": r"nomura|노무라", "Bernstein": r"bernstein|번스타인", "HSBC": r"\bhsbc\b", "Macquarie": r"macquarie|맥쿼리",
    "CLSA": r"\bclsa\b", "Daiwa": r"daiwa|다이와", "Jefferies": r"jefferies|제프리스", "Deutsche Bank": r"deutsche|도이[치체]",
    "Barclays": r"barclays|바클레이", "Wells Fargo": r"wells fargo|웰스 ?파고", "Mizuho": r"mizuho|미즈호",
    "BNP Paribas Exane": r"\bbnp\b|exane", "KeyBanc": r"keybanc|키뱅크", "Cantor Fitzgerald": r"cantor", "Susquehanna": r"susquehanna|서스퀘",
    "Stifel": r"stifel|스티펠", "TD Cowen": r"cowen|코웬", "RBC Capital": r"\brbc\b", "Wedbush": r"wedbush|웨드부시", "Rosenblatt": r"rosenblatt|로젠블",
    "Raymond James": r"raymond james", "Needham": r"needham|니덤", "Piper Sandler": r"piper sandler|파이퍼", "Evercore": r"evercore|에버코어",
    "Oppenheimer": r"oppenheimer|오펜하이머", "Baird": r"\bbaird\b", "Wolfe Research": r"wolfe research", "Melius Research": r"\bmelius\b",
    "Argus": r"\bargus\b", "Loop Capital": r"loop capital", "Truist": r"\btruist\b", "New Street Research": r"new street",
    "William Blair": r"william blair", "DA Davidson": r"d\.?a\.? davidson", "Redburn": r"redburn", "Summit Insights": r"summit insights",
    "Lynx Global": r"\blynx\b", "China Renaissance": r"china renaissance", "Itau BBA": r"\bita[uú]\b", "Benchmark": r"\bbenchmark (?:co|analyst|research)"}
WORDS = {
    "SK Hynix": r"hynix|하이닉스|닉스|\bskhy\b", "Samsung": r"samsung|삼성전자|삼전|만 ?전자", "Micron": r"micron|마이크론|\$?\bmu\b",
    ALL: r"memory|메모리|\bd-?ram\b|\bnand\b|d램|semi(?:conductor|s\b)|\bchips?\b|chipmaker|반도체"}
HOUSE = re.compile("|".join(NAMES.values()), re.I)
STOCK = re.compile("|".join(WORDS.values()), re.I)
STEP = re.compile(r"target|\bPT\b|rating|upgrad|downgrad|\bcuts?\b|slash|lower|rais|trim|hike|initiat|reiterat|maintain|\bsell\b|"
                  r"\bbuy\b|overweight|underweight|neutral|\bhold\b|warn|peak|winter|estimate|목표|상향|하향|투자의견|매도|매수|비중|경고|"
                  r"고점|정점|겨울|전망", re.I)
WARNS = re.compile(r"\bsell|reduc|trim|\bcut|take profits?|avoid|\bexit|get out|peak|winter|climax|bubble|final rally|downturn|"
                   r"inflection|top(?:ped|ping)|underweight|bearish|over\b|매도|축소|차익|고점|정점|겨울|거품|버블|피크|하락|끝", re.I)

RULES = f"""You read headlines for a private investor who follows the makers of memory chips SK Hynix, Samsung \
Electronics and Micron. List every step that an analyst house took on one of them.

What counts as a step
- rating: the rating of the house, new or repeated. after: its words, for example Hold or Overweight. If a headline \
only says that the house downgraded or upgraded the stock, after is "{DOWNGRADED}" or "{UPGRADED}".
- target: its price target, new or repeated. after: the amount with its sign, ₩1,600,000 or $1,080. If no amount is \
given but the change in percent, that: -43%.
- profit: its estimate of the company's profit was changed. after: by how many percent, -12%.
- advice: the house itself tells investors to sell, to reduce or to take profits, or says that the peak or a downturn \
has come. after: "{SELL}". stock is "{ALL}" if it speaks of memory or chip stocks as a whole.

Rules
- Only the published view of the house itself, that is of its analysts and strategists. Not its trading desk, not \
what it holds or trades, not a private author, a fund or a journalist.
- Only what this headline reports as its news. A step it mentions as past ("after Goldman cut its target in November") \
is none.
- To prefer one of two shares to the other ("buy the US share, sell the Korean one") is no advice to sell.
- "Buy the dip", a good entry point and other friendly words are no step.
- One row per house, stock and kind of step. A headline that cuts the targets of Samsung and SK Hynix gives two rows.
- before: the old rating or amount if the headline gives it, else empty.
- direction: up, down or same if the headline says so, else unknown.
- Korean headlines count in units of ten thousand won: 160만 is ₩1,600,000. 46만전자 means Samsung at ₩460,000, \
310만닉스 means SK Hynix at ₩3,100,000.
- house: one of {', '.join(NAMES)}. Other houses are left out.
- quote: the words of the headline that say it, copied letter by letter, at most 15.
- When the words leave a doubt, write no row. No row at all is a good answer for a quiet week."""

ROW = {"item": {"type": "integer"}, "house": {"type": "string"},
       "stock": {"type": "string", "enum": [*STOCKS.values(), ALL]},
       "what": {"type": "string", "enum": [RATING, TARGET, PROFIT, ADVICE]},
       "before": {"type": "string"}, "after": {"type": "string"},
       "direction": {"type": "string", "enum": ["up", "down", "same", "unknown"]}, "quote": {"type": "string"}}
FORM = {"format": {"type": "json_schema", "schema": {
    "type": "object", "additionalProperties": False, "required": ["steps"], "properties": {"steps": {
        "type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(ROW),
                                   "properties": ROW}}}}}}


@dataclass
class Item:
    """One headline."""
    day: date
    title: str
    publisher: str
    text: str = ""

    @property
    def whole(self) -> str:
        return f"{self.title} {self.text}"


def read(news: Iterable[NewsItem], meter: Meter) -> list[Act]:
    """The steps the headlines report, each one checked against its headline."""
    items = chosen(news)
    if not items:
        return []
    answer = text_of(meter.ask("analysts", [{"custom_id": "houses", "params": request(items)}])["houses"])
    try:
        rows = json.loads(answer)["steps"]
    except (ValueError, KeyError, TypeError):   # only possible when the answer was cut off
        found = json_repair.loads(answer)
        rows = found.get("steps", []) if isinstance(found, dict) else []
    acts = accepted(rows, items)
    logger.info(f"analyst houses: {len(items)} headlines, {len(rows)} steps found, {len(acts)} accepted")
    return acts


def chosen(news: Iterable[NewsItem]) -> list[Item]:
    """The headlines with a house and a stock, those with a word for a step first, then the newest."""
    items = []
    for story in news:
        title, publisher = headline(story)
        if HOUSE.search(title) and STOCK.search(title):
            text = " ".join((story.summary or "").split())
            items.append(Item(_workday(story.published), title, publisher,
                              "" if plain(title) in plain(text) or plain(text) in plain(title) else text[:TEXT]))
    items.sort(key=lambda i: (bool(STEP.search(i.title)), i.day), reverse=True)
    if len(items) > MOST:
        logger.warning(f"analyst houses: {len(items)} headlines, the first {MOST} are read")
    return items[:MOST]


def _workday(at: datetime) -> date:
    """No house publishes on a weekend: a headline of Saturday tells of Friday. On Sunday evening it is Monday in Korea."""
    day = at.date()
    if day.weekday() == 6 and at.hour >= 15:
        return day + timedelta(days=1)
    return day - timedelta(days=max(0, day.weekday() - 4))


def request(items: list[Item]) -> dict[str, Any]:
    lines = "\n".join(f"{n} | {i.day} | {i.publisher} | {i.title}{f' | {i.text}' if i.text else ''}"
                      for n, i in enumerate(items, 1))
    return {"model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES, "output_config": FORM,
            "messages": [{"role": "user", "content": f"HEADLINES (number | date | publisher | title | first words)\n{lines}"}]}


# -------------------------------------------------------------------- checks

def accepted(rows: list[dict], items: list[Item]) -> list[Act]:
    known = analysts.read()
    acts: list[Act] = []
    for row in rows:
        act, why = _act(row, items)
        if act is None:
            logger.info(f"analyst houses: left out, {why}: {row}")
        else:
            acts.append(_gap(act, str(row.get("direction")), known))
    said_by = defaultdict(set)
    for a in acts:
        if a.what == ADVICE:
            said_by[a.house].add(a.source.lower())
    alone = [a for a in acts if a.what == ADVICE and len(said_by[a.house]) < 2]
    for a in alone:
        logger.info(f"analyst houses: left out, only {a.source} says so: {a.house}, {a.said}")
    return [a for a in acts if a not in alone]


def _act(row: dict, items: list[Item]) -> tuple[Optional[Act], str]:
    """The step, or why it does not count."""
    try:
        n, house, stock, what = int(row["item"]), str(row["house"]), str(row["stock"]), str(row["what"])
        before, after, quote = (" ".join(str(row.get(k) or "").split()) for k in ("before", "after", "quote"))
    except (KeyError, TypeError, ValueError):
        return None, "no complete row"
    if not 1 <= n <= len(items) or house not in NAMES or stock not in WORDS:
        return None, "unknown item, house or stock"
    item = items[n - 1]
    if not re.search(NAMES[house], item.whole, re.I) or not re.search(WORDS[stock], item.whole, re.I):
        return None, "house or stock is not in the headline"
    if len(plain(quote).split()) < QUOTED or plain(quote) not in plain(item.whole):
        return None, "the quote is not in the headline"
    make = lambda old, new: (Act(item.day, house, stock, what, old, new, item.title, item.publisher), "")
    if stock == ALL and what != ADVICE:
        return None, "only advice is about all of them"
    if what == ADVICE:
        if after.lower() != SELL or not WARNS.search(item.whole):
            return None, "no advice to sell"
        return make("", SELL)
    if what == RATING:
        bare = after.lower() in (DOWNGRADED, UPGRADED)          # the headline does not name the rating
        if not grade(after) or not bare and plain(after) not in plain(item.whole):
            return None, "no known rating in the headline"
        return make(before if grade(before) and plain(before) in plain(item.whole) else "", after.lower() if bare else after)
    stand_there = amounts(item.whole)
    new, old = _value(after), _value(before)
    if not new or not _stands(new, stand_there):
        return None, "the amount is not in the headline"
    if what == PROFIT:
        return make("", new) if unit(new) == "%" and amount(new) else (None, "no change in percent")
    if unit(new) == "%":
        return make("", new) if -90 < amount(new) < 0 else (None, "no cut in percent")
    if stock not in LISTED[unit(new)] or (unit(new) == "$") != (amount(new) < WON_FROM):
        return None, "the currency does not fit the stock or the amount"
    return make(old if old and unit(old) == unit(new) and _stands(old, stand_there) and old != new else "", new)


def _gap(act: Act, direction: str, known: list[Act]) -> Act:
    """A target is raised to $1,100, and $1,550 is on file: there was a cut in between that nobody saw."""
    if act.what != TARGET or act.before or unit(act.after) == "%":
        return act
    last = next((a for a in reversed(known) if (a.house, a.stock, a.what) == (act.house, act.stock, TARGET)
                 and unit(a.after) == unit(act.after) and a.day <= act.day), None)
    rose = last and amount(act.after) - amount(last.after)
    return replace(act, before=UNSEEN) if rose and (direction == "up" and rose < 0 or direction == "down" and rose > 0) else act


def _value(text: str) -> str:
    """An amount or a percentage the way the memory writes it, or nothing."""
    found = re.fullmatch(r"([₩$])\s?([\d,]+(?:\.\d+)?)", text)
    if found:
        return analysts.target(float(found[2].replace(",", "")), found[1])
    found = re.fullmatch(r"([+\-−]?)\s?(\d+(?:\.\d+)?)\s?%", text)
    return f"{'-' if found[1] in ('-', '−') else '+'}{float(found[2]):.0f}%" if found else ""


SIZE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "만": 1e4, "천": 1e3, "백만": 1e6}
AMOUNT = re.compile(r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s?(백만|만|천|k\b|thousand|mn?\b|million)?\s?(\d{1,3}(?:,\d{3})|\d{4})?", re.I)


def amounts(text: str) -> set[float]:
    """Every number of a headline in full: 1.6M, 1.6 million and 160만 are 1,600,000."""
    out = set()
    for digits, size, rest in AMOUNT.findall(text):
        value = float(digits.replace(",", ""))
        out.add(value)
        if size:
            out.add(round(value * SIZE[size.lower()], 2))
            if size == "만" and rest:           # 37만5000원
                out.add(value * 1e4 + float(rest.replace(",", "")))
        if rest:
            out.add(float(rest.replace(",", "")))
    return out


def _stands(value: str, there: set[float]) -> bool:
    number = abs(amount(value))
    return any(abs(number - x) <= max(0.005 * number, 0.5 if unit(value) == "%" else 0) for x in there)
