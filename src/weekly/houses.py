"""What the headlines of the week say about the global analyst houses.

No free list names them for the two Korean stocks, and Yahoo's list for Micron ends in October 2026. The headlines do:
when Morgan Stanley or Goldman Sachs moves, ten papers print it on the same day. So all headlines with the name of such
a house and of a memory stock go to the large model, for two to five cents a week. They come from the news of the report
and from a few searches of their own (collect.CALLS). Korean houses come from the table of Naver (analysts.from_table).

The model only copies. This code turns amounts into figures and accepts a step if house, stock and amount stand in the
headline. A word of advice needs two publishers, because one alone may have made a headline of half a sentence. So does
a downgrade that does not say to what. The real ones of 2026 stood in four papers and more.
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
from src.weekly import analysts, publishers
from src.weekly.analysts import (ADVICE, ALL, DOWNGRADED, PROFIT, RATING, SELL, STOCKS, TARGET, UNSEEN, UPGRADED, Act,
                                 amount, grade, unit)
from src.weekly.collect import headline
from src.weekly.cost import Meter, text_of
from src.weekly.words import plain

logger = logging.getLogger(__name__)

MOST = 100                  # headlines per question
QUESTIONS = 5               # a quiet week needs one, the busiest of 2026 (4 to 11 December) three
MAX_TOKENS = 8000
QUOTED = 2                  # words the copied piece must have at least
LISTED = {"$": ("Micron", "SK Hynix"), "₩": ("SK Hynix", "Samsung")}       # SK Hynix trades in New York as well
WON_FROM = 20_000           # no target in dollars is as high, none in won as low
KOREAN = {"매수": "Buy", "적극매수": "Strong Buy", "강력매수": "Strong Buy", "비중확대": "Overweight", "시장수익률상회": "Outperform",
          "중립": "Neutral", "보유": "Hold", "시장수익률": "Market Perform", "비중유지": "Equal Weight", "동일비중": "Equal Weight",
          "매도": "Sell", "비중축소": "Underweight", "시장수익률하회": "Underperform"}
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
    "Argus": r"\bargus\b", "Loop Capital": r"loop capital", "Truist": r"\btruist\b", "New Street Research": r"new ?street",
    "William Blair": r"william blair", "DA Davidson": r"d\.?a\.? davidson", "Redburn": r"redburn", "Summit Insights": r"summit insights",
    "Freedom Broker": r"freedom (?:broker|capital|finance)", "Phillip Securities": r"phillip (?:securities|capital)",
    "Aletheia Capital": r"aletheia", "Lynx Global": r"\blynx\b", "China Renaissance": r"china renaissance", "Itau BBA": r"\bita[uú]\b", "Benchmark": r"\bbenchmark (?:co|analyst|research)"}
WORDS = {
    "SK Hynix": r"hynix|하이닉스|닉스|\bskhy\b", "Samsung": r"samsung|삼성전자|삼전|만 ?전자", "Micron": r"micron|마이크론|\$?\bmu\b",
    ALL: r"memory|메모리|\bd-?ram\b|\bnand\b|d램|semi(?:conductor|s\b)|\bchips?\b|chipmaker|반도체"}
HOUSE = re.compile("|".join(NAMES.values()), re.I)
STOCK = re.compile("|".join(WORDS.values()), re.I)
STEP = re.compile(r"target|\bPT\b|rating|upgrad|downgrad|\bcuts?\b|slash|lower|rais|trim|hike|initiat|reiterat|maintain|\bsell\b|"
                  r"\bbuy\b|overweight|underweight|neutral|\bhold\b|warn|peak|winter|estimate|목표|상향|하향|투자의견|매도|매수|비중|경고|"
                  r"고점|정점|겨울|전망", re.I)
WARNS = re.compile(r"\bsell|reduc|trim|\bcut|take profits?|avoid|\bexit|get out|peak|winter|climax|bubble|final rally|downturn|"
                   r"inflection|top(?:ped|ping)|underweight|bearish|over\b|warn|매도|매각|축소|줄[이여]|차익|고점|정점|겨울|거품|버블|피크|"
                   r"하락|끝|경고", re.I)
WAYS = [re.compile(r"\b(?:cut|slash|lower|trim|reduc|halv|downgrad)|하향|낮[추춘췄]|내[려렸린]|깎", re.I),
        re.compile(r"\b(?:rais|hik|lift|boost|upgrad|doubl|tripl)|상향|높[이인였]|올[려렸린]", re.I)]
RATED = r"\b(?:{0})\b[^.;,]{{0,40}}?(?:rating|to (?:{1})\b)"
CHANGED = {         # a headline must say it before a rating counts as changed
    DOWNGRADED: re.compile(r"downgrad|" + RATED.format("cuts?|lowers?|lowered|slash(?:es)?|reduces?",
                           r"hold|neutral|sell|reduce|under(?:weight|perform)|equal[ -]?weight|(?:market|sector|peer)[ -]"
                           r"(?:perform|weight)") + r"|투자의견.{0,12}(?:하향|강등|내려|낮)", re.I),
    UPGRADED: re.compile(r"upgrad|" + RATED.format("raises?|raised|lifts?|lifted", "buy|overweight|outperform|strong buy|add|positive")
                         + r"|투자의견.{0,12}(?:상향|올려|높)", re.I)}

RULES = f"""You read headlines for a private investor who follows the makers of memory chips SK Hynix, Samsung \
Electronics and Micron. List every step that an analyst house took on one of them.

What counts as a step
- rating: the rating of the house, new or repeated. after: its words as the headline writes them, for example Hold or \
Overweight. If a headline only says that the house downgraded or upgraded the stock, after is "{DOWNGRADED}" or "{UPGRADED}".
- target: its price target, new or repeated. after: the amount letter by letter as the headline writes it, with its \
unit: 160만원, $1,080, 1.6 million won. Never convert it. If no amount is given but the change in percent, that: -43%.
- profit: its estimate of the company's profit was changed. after: by how many percent, -12%.
- advice: the house itself tells investors to sell, to reduce or to take profits, or it warns that the rise of memory or \
chip stocks is over or near its end: a peak, a climax, a last rally, a bubble, a winter. after: "{SELL}". stock is \
"{ALL}" if it speaks of memory or chip stocks as a whole.

Rules
- Only the published view of the house itself, that is of its analysts and strategists. Not its trading desk, not \
what it holds or trades, not a private author, a fund or a journalist.
- Only what this headline reports as its news. A step it mentions as past ("after Goldman cut its target in November") \
is none.
- To prefer one of two shares to the other ("buy the US share, sell the Korean one") is no advice to sell.
- "Buy the dip", a good entry point and other friendly words are no step.
- One row per house, stock and kind of step. A headline that cuts the targets of Samsung and SK Hynix gives two rows.
- before: the old rating or amount if the headline gives it, again as it is written, else empty.
- direction: up, down or same if the headline says so, else unknown.
- 46만전자 means Samsung at 46만원, 310만닉스 means SK Hynix at 310만원.
- house: one of {', '.join(NAMES)}. Other houses are left out.
- quote: the words of the headline that say it, copied letter by letter in one piece, at most 15.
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
    asked = [{"custom_id": f"houses-{first}", "params": request(items[first:first + MOST], first + 1)}
             for first in range(0, len(items), MOST)]
    answers = meter.ask("analysts", asked)
    rows = [row for question in asked for row in _rows(text_of(answers[question["custom_id"]]))]
    acts = accepted(rows, items)
    logger.info(f"analyst houses: {len(items)} headlines, {len(rows)} steps found, {len(acts)} accepted")
    return acts


def _rows(answer: str) -> list:
    try:
        rows = json.loads(answer)["steps"]
    except (ValueError, KeyError, TypeError):   # only possible when the answer was cut off
        found = json_repair.loads(answer)
        rows = found.get("steps") if isinstance(found, dict) else None
    return rows if isinstance(rows, list) else []


def names_both(story: NewsItem) -> bool:
    """A house and a memory stock."""
    title, _ = headline(story)
    return bool(HOUSE.search(title) and STOCK.search(title))


def chosen(news: Iterable[NewsItem]) -> list[Item]:
    """The headlines with a house and a stock, those with a word for a step first, then the newest."""
    items = []
    for story in news:
        title, publisher = headline(story)
        if names_both(story):
            text = " ".join((story.summary or "").split())
            items.append(Item(_workday(story.published), title, publisher,
                              "" if plain(title) in plain(text) or plain(text) in plain(title) else text[:TEXT]))
    items.sort(key=lambda i: (bool(STEP.search(i.title)), i.day), reverse=True)
    if len(items) > MOST * QUESTIONS:
        logger.warning(f"analyst houses: {len(items)} headlines, the first {MOST * QUESTIONS} are read")
    return items[:MOST * QUESTIONS]


def _workday(at: datetime) -> date:
    """No house publishes on a weekend: a headline of Saturday tells of Friday. On Sunday evening it is Monday in Korea."""
    day = at.date()
    if day.weekday() == 6 and at.hour >= 15:
        return day + timedelta(days=1)
    return day - timedelta(days=max(0, day.weekday() - 4))


def request(items: list[Item], first: int = 1) -> dict[str, Any]:
    """`first`: the number of the first headline, so that every one has its own in all questions of a week."""
    lines = "\n".join(f"{n} | {i.day} | {i.publisher} | {i.title}{f' | {i.text}' if i.text else ''}"
                      for n, i in enumerate(items, first))
    return {"model": SONNET_MODEL, "max_tokens": MAX_TOKENS, "temperature": 0, "system": RULES, "output_config": FORM,
            "messages": [{"role": "user", "content": f"HEADLINES (number | date | publisher | title | first words)\n{lines}"}]}


# -------------------------------------------------------------------- checks

def accepted(rows: list[dict], items: list[Item]) -> list[Act]:
    known = analysts.read()
    acts: list[Act] = []
    for row in rows:
        act, why = _act(row, items, known)
        if act is None:
            logger.info(f"analyst houses: left out, {why}: {row}")
        else:
            acts.append(_gap(act, str(row.get("direction")), known))
    said_by = defaultdict(set)
    for a in acts:
        said_by[_claim(a)].add(publishers.one(a.source))
    alone = [a for a in acts if _claim(a) and len(said_by[_claim(a)]) < 2
             or not publishers.known(a.source) and not _seconded(a, items)]
    for a in alone:
        logger.info(f"analyst houses: left out, only {a.source} says so: {a.house}, {a.said}")
    return [a for a in acts if a not in alone]


def _claim(act: Act) -> Optional[tuple]:
    """What two papers have to say: a warning, and a rating that was changed without a word to what.

    “Citi's Micron downgrade was the key” (BigGo, 25 December 2026) was a lower target. Citi had kept its Buy.
    """
    if act.what == ADVICE:
        return act.house, ADVICE
    if act.what == RATING and act.after in (DOWNGRADED, UPGRADED):
        return act.house, act.stock, act.after
    return None


def _seconded(act: Act, items: list[Item]) -> bool:
    """What a website reports that nobody knows: does another one tell of a step of this house on this stock, the same way?

    It need not give the amount. On 23 November 2026 a dozen papers had Goldman's cuts, only a small one said to how much.
    """
    ways = [way for way in WAYS if way.search(act.said)]
    return any(re.search(NAMES[act.house], i.whole, re.I) and re.search(WORDS[act.stock], i.whole, re.I)
               and any(way.search(i.title) for way in ways) and publishers.one(i.publisher) != publishers.one(act.source)
               for i in items)


def _act(row: dict, items: list[Item], known: list[Act]) -> tuple[Optional[Act], str]:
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
    quoted = len(plain(quote).split()) >= QUOTED and plain(quote) in plain(item.whole)
    make = lambda old, new: (Act(item.day, house, stock, what, old, new, item.title, item.publisher), "")
    if stock == ALL and what != ADVICE:
        return None, "only advice is about all of them"
    if what == ADVICE:
        if after.lower() != SELL or not WARNS.search(item.whole):
            return None, "no warning"
        return make("", SELL) if quoted else (None, "the quote is not in the headline")
    if what == RATING:
        new, old = _rating(after), _rating(before)
        if not grade(new):
            return None, "no known rating"
        old = old if grade(old) and plain(before) in plain(item.whole) else ""
        if new.lower() not in CHANGED and plain(after) in plain(item.whole):
            return make(old, new)
        # the words are not in the headline, or it only says that the rating was changed
        word = new.lower() if new.lower() in CHANGED else {"down": DOWNGRADED, "up": UPGRADED}.get(row.get("direction"))
        if word is None or not CHANGED[word].search(item.whole):
            return None, "the rating is not in the headline"
        return make(old, word)
    new, old = _value(after, stock, row.get("direction")), _value(before, stock)
    stand_there = amounts(item.whole)
    if not new or abs(amount(new)) not in stand_there:
        return None, "the amount is not in the headline"
    if what == PROFIT:
        return make("", new) if unit(new) == "%" and amount(new) else (None, "no change in percent")
    if unit(new) == "%":
        return make("", new) if -90 < amount(new) < 0 else (None, "no cut in percent")
    if stock not in LISTED[unit(new)] or (unit(new) == "$") != (amount(new) < WON_FROM):
        return None, "the currency does not fit the stock or the amount"
    if not _new_target(amount(new), item.whole):
        return None, "the old target, or by how much it was cut"
    if stock == "SK Hynix" and unit(new) == "$" and not _new_york(new, known):
        return None, "a target in won, converted to dollars"
    fits = old and unit(old) == unit(new) and amount(old) in stand_there and old != new
    return make(old if fits else "", new)


def _rating(words: str) -> str:
    """The English word for a rating a Korean paper gives in Korean."""
    return KOREAN.get(re.sub(r"[\s'\"‘’“”]", "", words), words)


def _new_york(value: str, known: list[Act]) -> bool:
    """In New York SK Hynix trades at a small part of its price in Seoul. A paper that converts a won target to dollars
    gives several times as much as all targets for that share."""
    others = [amount(a.after) for a in known if (a.stock, a.what) == ("SK Hynix", TARGET) and unit(a.after) == "$"]
    return not others or amount(value) <= 2 * max(others[-20:])


def _gap(act: Act, direction: str, known: list[Act]) -> Act:
    """A target is raised to $1,100, and $1,550 is on file: there was a cut in between that nobody saw."""
    if act.what != TARGET or act.before or unit(act.after) == "%":
        return act
    last = next((a for a in reversed(known) if (a.house, a.stock, a.what) == (act.house, act.stock, TARGET)
                 and unit(a.after) == unit(act.after) and a.day <= act.day), None)
    rose = last and amount(act.after) - amount(last.after)
    return replace(act, before=UNSEEN) if rose and (direction == "up" and rose < 0 or direction == "down" and rose > 0) else act


# ------------------------------------------------------------------- amounts

SIZE = {"백만": 1e6, "만": 1e4, "천": 1e3, "million": 1e6, "mln": 1e6, "mn": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3, "": 1}
DIGITS = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
NUMBER = re.compile(rf"({DIGITS})\s?(?:(백만|만|천)|(million|mln|mn|m|thousand|k)\b)?", re.I)
OLD_OR_SIZE = re.compile(r"\b(?:by|from)\s+(?:(?:almost|about|around|nearly|over|more than|up to)\s+)?(?:us)?[$₩]?\s?$", re.I)


def _numbers(text: str) -> list[float]:
    """Every number of a text in full: 1.6M, 1.6 million and 160만 are 1,600,000, 30만9천 is 309,000."""
    out, end, open_ = [], -1, False
    for found in NUMBER.finditer(text):
        digits, korean, english = found.groups()
        value = float(digits.replace(",", "")) * SIZE[(korean or english or "").lower()]
        if open_ and found.start() == end and value < 1e4:
            out[-1] += value                    # what follows 만 without a gap belongs to it
        else:
            out.append(value)
        end, open_ = found.end(), korean == "만"
    return [round(value, 2) for value in out]


def amounts(text: str) -> set[float]:
    """What may be meant by the numbers of a headline: 160만 is 1,600,000, and “30% 43만” holds the bare 43 as well."""
    return {*_numbers(text), *(float(n.replace(",", "")) for n in re.findall(DIGITS, text))}


def _new_target(value: float, text: str) -> bool:
    """“Price target cut by almost $1,000” (Micron, 24 November 2026) gives the size of the cut. The new target was $775."""
    places = [found for found in NUMBER.finditer(text) if value in amounts(found[0])]
    return not places or any(not OLD_OR_SIZE.search(text[:found.start()]) for found in places)


def _value(text: str, stock: str, direction: Any = None) -> str:
    """An amount or a percentage of a headline the way the memory writes it, or nothing."""
    numbers = _numbers(text)
    if len(numbers) != 1:
        return ""
    if "%" in text or "percent" in text.lower():
        down = re.match(r"\s*[-−–]", text) or direction == "down" and "+" not in text
        return f"{'-' if down else '+'}{numbers[0]:.0f}%"
    if re.search(r"\$|달러|dollar|usd", text, re.I):
        sign = "$"
    elif re.search(r"₩|원|won|krw", text, re.I):
        sign = "₩"
    else:                                       # 160만 or 1000: the stock and the size tell
        sign = "$" if stock == "Micron" or stock == "SK Hynix" and numbers[0] < WON_FROM else "₩"
    return analysts.target(numbers[0], sign)
