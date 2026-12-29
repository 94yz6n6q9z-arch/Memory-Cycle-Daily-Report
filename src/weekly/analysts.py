"""What the analyst houses think of the three memory makers, and the signal that follows from it.

The memory is state/weekly/analysts.tsv: a line for every step a house took, since January 2025. Lines are only ever
added. The daily report has no such memory. It adds up points over thirty days and forgets the target of a house after
two months of silence, so eleven large cuts of autumn 2026 never counted, and it does not look at ratings at all.

A house has turned on a stock if, within twelve months,
  its rating is below the best it had, for example Hold after Buy,
  its price target is 10% or more below its own highest one,
  it cut its profit estimate by 10% or more, or
  it warned investors: to sell, or that the rise of these stocks is over or near its end.
Words do not take a warning back, only a deed does: a better rating or a higher target. In July 2026 Morgan Stanley
warned, saw an entry point two weeks later and warned again after three more days, while the shares halved.

Partially fired: Morgan Stanley or Goldman Sachs has turned, or 10% of all houses.
Fired: both of them, or one of them and 10% of the others, or a third of all houses.
Two averages count like 10% of the houses, because no source names every step of every house: the average profit estimate
falls by 10% within three months, or the share of Buy ratings falls by 10 points.

What to expect of it, from the steps of 58 houses on Micron since 2013: the crowd is late, the shares were 17% to 43%
below their high when it had turned. Four times a leader turned with the share within 10% of its high: Morgan Stanley was
right in 2018 and 2026, Goldman Sachs wrong in 2016 and 2017, when Micron doubled within a year. So a leader alone is a
warning, and cycle.py looks at the price as well before it calls the end of a boom.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import astuple, dataclass, fields, replace
from datetime import date, timedelta
from typing import Any, Iterable, Optional

from src.data.naver_finance import KOREAN_TO_ENGLISH_BROKER
from src.weekly.catalog import CUT, LEADERS, MANY, MOST
from src.weekly.changes import Step
from src.weekly.layout import short_money, signed
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, RANK, Crowd
from src.weekly.records import FOLDER

logger = logging.getLogger(__name__)

FILE = FOLDER / "analysts.tsv"
STOCKS = {"000660.KS": "SK Hynix", "MU": "Micron", "005930.KS": "Samsung"}
ALL = "Memory"                          # as a stock: a word on all three
AVERAGE = "All analysts"                # the two averages: kept like a house, never counted as one
RATING, TARGET, PROFIT, ADVICE = "rating", "target", "profit", "advice"
BUYS = "buys"                           # only of AVERAGE: the share of Buy ratings, moved by so many points
SELL = "sell"

YEAR = timedelta(days=365)              # so long a step counts, and so long a silent house is known
QUARTER = timedelta(days=90)            # the averages are compared over this time
ECHO = timedelta(days=14)               # so long the press repeats a step or a warning
RETOLD = timedelta(days=120)            # so long it tells an old target as if it were new
CONFIRMED = timedelta(days=180)         # after that, a view that has not changed gets a new line, or the house drops out
SAME = 0.02                             # targets this close are one
SPLIT = 0.3                             # this small a part of the last target is a share split or a misprint
FEWEST = 10                             # with fewer houses on file the memory is damaged
UNSEEN = "-"                            # as the value before: not the last one on file, a step in between is missing

# A headline may not say the new rating. Then one of these two is on file.
DOWNGRADED, UPGRADED = "downgraded", "upgraded"
GRADES = {word: grade for grade, words in {
    3: f"buy, strong buy, conviction buy, long term buy, top pick, outperform, sector outperform, market outperform, "
       f"overweight, positive, accumulate, add, attractive, {UPGRADED}",
    2: "hold, neutral, equal weight, equalweight, market perform, marketperform, sector perform, peer perform, perform, "
       "sector weight, market weight, in line, trading buy, mixed",
    1.5: DOWNGRADED,
    1: "sell, strong sell, underperform, sector underperform, underweight, reduce, negative, cautious"}.items()
    for word in words.split(", ")}

FULL = ("Korea Investment", "NH Investment", "DS Investment")       # too short without the word
GROUPS = ("Samsung", "SK", "KB", "DB", "LS", "iM", "Hyundai Motor")     # would read as the company


@dataclass(frozen=True)
class Act:
    """One step of one house. The values are text, the way the source gives them."""
    day: date
    house: str
    stock: str                          # or ALL
    what: str                           # RATING, TARGET, PROFIT, ADVICE or BUYS
    before: str                         # empty if nobody knows
    after: str                          # Hold, ₩2,600,000, $1,080, -12%, sell
    said: str = ""                      # the headline it was taken from
    source: str = ""

    @property
    def percent(self) -> Optional[float]:
        """By how much a target or a profit estimate moved, if both sides are known."""
        if self.what in (PROFIT, BUYS):
            return amount(self.after)
        if self.what != TARGET or not self.before or unit(self.before) != unit(self.after):
            return None
        return (amount(self.after) / amount(self.before) - 1) * 100

    @property
    def better(self) -> bool:
        """A deed that takes a warning back."""
        if self.what == RATING:
            return bool(self.before) and grade(self.after) > grade(self.before)
        return self.what == TARGET and (self.percent or 0) > 0


HEAD = [f.name for f in fields(Act)]
View = dict[str, dict[str, dict[str, Any]]]             # house → stock → why it has turned there, empty if it has not


def grade(rating: str) -> float:
    """3 for Buy, 2 for Hold, 1 for Sell and all words that mean the same; 0 for a word nobody knows."""
    return GRADES.get(re.sub(r"[\s-]+", " ", rating.lower()).strip(), 0)


def amount(text: str) -> float:
    """₩2,600,000, $1,080 or -12% as a number."""
    return float(re.sub(r"[₩$%,+]", "", text).replace("−", "-"))


def unit(text: str) -> str:
    return text[0] if text[0] in "₩$" else "%"


# ------------------------------------------------------------------- memory

def on_file() -> list[Act]:
    """Every line, in the order in which they were written."""
    if not FILE.exists():
        return []
    rows = [line.split("\t") for line in FILE.read_text(encoding="utf-8").splitlines()[1:]]
    whole = [row for row in rows if len(row) == len(HEAD)]
    if len(whole) < len(rows):
        logger.warning(f"{FILE}: {len(rows) - len(whole)} broken lines")
    return [Act(date.fromisoformat(row[0]), *row[1:]) for row in whole]


def read() -> list[Act]:
    """Every step, the oldest first."""
    return sorted(on_file(), key=lambda a: a.day)


def add(fresh: Iterable[Act], log) -> list[Act]:
    """Writes down what is new and returns it. What a house said before comes from the memory if the source has
    forgotten it."""
    acts, new, odd = read(), [], []
    # an amount says more than “cut by 43%”, and Neutral more than “downgraded”, so those go in first
    for act in sorted(fresh, key=lambda a: (_only_percent(a), a.day, a.after in (DOWNGRADED, UPGRADED))):
        step = _step(act, [a for a in acts if (a.house, a.stock, a.what) == (act.house, act.stock, act.what)])
        if step is None:
            continue
        if step.what == TARGET and step.before and not SPLIT < 1 + step.percent / 100 < 1 / SPLIT:
            odd.append(f"{step.house}, {step.stock}, from {step.before} to {step.after}")
            continue
        new.append(step)
        acts = sorted([*acts, step], key=lambda a: a.day)
    if odd:
        log.say(f"Not counted, because it looks like a share split or a misprint: a price target of {odd[0]}"
                f"{f' and {len(odd) - 1} more' if odd[1:] else ''}. Please check.")
    if new:
        begin = "" if FILE.exists() else "\t".join(HEAD) + "\n"
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(FILE, "a", encoding="utf-8") as file:
            file.write(begin + "".join("\t".join(" ".join(str(x).split()) for x in astuple(a)) + "\n" for a in new))
    logger.info(f"analysts: {len(new)} new lines" + "".join(
        f"\n  {a.day} {a.house}, {a.stock}: {a.what} {a.before or '?'} → {a.after}" for a in new))
    return new


def _only_percent(act: Act) -> bool:
    return act.what == TARGET and unit(act.after) == "%"


def _step(act: Act, own: list[Act]) -> Optional[Act]:
    """The line for this step, or None if it is known. `own`: what the house did before on the same thing."""
    if act.what == RATING and not grade(act.after):
        logger.warning(f"analysts: nobody knows the rating {act.after!r} of {act.house}")
        return None
    percent = _only_percent(act)
    if act.what == TARGET:                      # a target of more than a year ago is no measure for this one
        own = [a for a in own if act.day - a.day <= YEAR and (percent or unit(a.after) == unit(act.after))]
    if not own:
        return replace(act, before="100%", after=f"{100 + amount(act.after):.0f}%") if percent else (
            replace(act, before="") if act.before == UNSEEN else act)
    last, ago = own[-1], act.day - own[-1].day
    if ago < timedelta(0):
        return None                             # a later step is known
    if act.what == ADVICE:
        return None if act.after == last.after and ago <= ECHO else act
    if act.what in (PROFIT, BUYS):              # the averages are measured anew every week, over the same three months
        same = (act.percent < 0) == (last.percent < 0) if act.house == AVERAGE else act.after == last.after
        return None if same and ago < QUARTER else act
    if percent:
        if ago < ECHO or any(act.day - a.day < RETOLD and abs((a.percent or 0) - amount(act.after)) < 2 for a in own):
            return None
        after = amount(last.after) * (1 + amount(act.after) / 100)
        sign = unit(last.after)
        return replace(act, before=last.after, after=f"{after:.0f}%" if sign == "%" else target(after, sign))
    if act.what == RATING and DOWNGRADED in (act.after, last.after) and max(grade(act.after), grade(last.after)) < 3 \
            and ago < QUARTER:
        return None                             # the same step, once with its words and once without
    if _same(act.after, last.after):
        return replace(act, before=last.after) if ago > CONFIRMED else None
    if act.said and not (act.before and _same(act.before, last.after)) and any(
            _same(act.after, a.after) and act.day - a.day < RETOLD for a in own):
        return None                             # an old step, told again
    return replace(act, before="" if act.before == UNSEEN else act.before or last.after)


def _same(one: str, other: str) -> bool:
    if re.match(r"[₩$]", one) and re.match(r"[₩$]", other):
        return one[0] == other[0] and abs(amount(one) / amount(other) - 1) < SAME
    return grade(one) == grade(other)


def target(value: float, sign: str = "₩") -> str:
    """A price target the way the memory writes it."""
    return f"{sign}{value:,.0f}"


# --------------------------------------------------------------------- rule

def turned(own: list[Act], stock: str, day: date) -> Optional[dict[str, Any]]:
    """Why a house has turned on a stock: what → how far. Empty if it has not, None if it does not follow the stock.

    `own`: all steps of the house, the oldest first. What a leader says about all three counts for each of them.
    """
    year = [a for a in own if a.stock in (stock, ALL) and day - YEAR <= a.day <= day]
    if not any(a.stock == stock or a.house in LEADERS for a in year):
        return None
    why = {}
    warned = max((a.day for a in year if a.what == ADVICE and a.after == SELL), default=None)
    if warned and not any(a.day > warned and a.better for a in year):
        why[ADVICE] = warned
    ratings = [a for a in year if a.what == RATING]
    best = 0
    for a in ratings:                           # one without a rating before it is a new start
        best = max(best if a.before else 0, grade(a.before), grade(a.after), 3 if a.after == DOWNGRADED else 0)
    if ratings and grade(ratings[-1].after) < best:
        why[RATING] = ratings[-1].after
    chains, level = defaultdict(list), {PROFIT: [1.0], BUYS: [1.0]}
    for a in year:
        if a.what == TARGET:
            chains[unit(a.after)] += [amount(x) for x in (a.before, a.after) if x and unit(x) == unit(a.after)]
        elif a.what in level:
            level[a.what].append(level[a.what][-1] * (1 + a.percent / 100))
    for what, fall in ((TARGET, min(map(_fall, chains.values()), default=0)), *((k, _fall(v)) for k, v in level.items())):
        if fall <= -CUT:
            why[what] = fall
    return why


def _fall(values: list[float]) -> float:
    """How far the last value is below the highest one, in percent."""
    return round((values[-1] / max(values) - 1) * 100, 6)


def stand(acts: list[Act], day: date) -> View:
    """Where every house stands on the evening of `day`. One that was silent for a year is left out."""
    of = defaultdict(list)
    for a in acts:
        of[a.house].append(a)
    views = {house: {stock: why for stock in STOCKS.values() if (why := turned(own, stock, day)) is not None}
             for house, own in of.items()}
    return {house: view for house, view in views.items() if view}


def judge(view: View, stock: str = "") -> Crowd:
    """The rule. Without a stock: for all three together, where a house counts once."""
    why = {house: _worst([w for s, w in stocks.items() if stock in ("", s)])
           for house, stocks in view.items() if not stock or stock in stocks}
    average = why.pop(AVERAGE, {})
    back = sorted((house for house in why if why[house]), key=lambda h: (h not in LEADERS, h.lower()))
    first = [house for house in LEADERS if why.get(house)]
    others = _share(len(back) - len(first), len(why) - sum(house in why for house in LEADERS))
    share = _share(len(back), len(why))
    status = NOT_FIRED
    if first or average or share >= MANY:
        status = PARTIAL
    if len(first) == len(LEADERS) or first and (average or others >= MANY) or share >= MOST:
        status = FIRED
    return Crowd(stock, status, back, len(why), {house: in_words(why.get(house, {})) for house in LEADERS},
                 in_words(average))


def _share(part: int, whole: int) -> float:
    return part / whole if whole >= FEWEST else 0.0


def _worst(reasons: list[dict[str, Any]]) -> dict[str, Any]:
    """Of several stocks the largest cut of each kind."""
    out: dict[str, Any] = {}
    for what, value in (pair for why in reasons for pair in why.items()):
        out[what] = min(out[what], value) if what in out and what in (TARGET, PROFIT, BUYS) else value
    return out


def steps(acts: list[Act], status: str, had: Iterable[str], after: date, until: date) -> list[Step]:
    """The signal on every day of the period.

    `status`, `had`: of the last report, with the houses that had turned then. A step back needs a house that came
    back. New houses on file only make the others a smaller share, and that is no reversal.
    """
    out, had = [], set(had)
    for n in range(1, (until - after).days + 1):
        day = after + timedelta(days=n)
        now = judge(stand(acts, day))
        on = who(now)
        back = sorted(had - on)
        found = now.status if RANK[now.status] >= RANK[status] or back else status
        out.append(Step(day, found, reason(now), "; ".join(_ended(acts, house, day) for house in back[:3])
                        if RANK[found] < RANK[status] else ""))
        status, had = found, on
    return out


def who(crowd: Crowd) -> set[str]:
    """All that count towards the status."""
    return {*crowd.turned, *([AVERAGE] if crowd.average else [])}


def _ended(acts: list[Act], house: str, day: date) -> str:
    """What took the turn of a house back: its own deed, or the year that has passed."""
    deeds = [a for a in acts if a.house == house and day - 2 * ECHO <= a.day <= day and (
        a.better or a.what == PROFIT and a.percent > 0)]
    return f"{house} {told(deeds[-1])}" if deeds else f"the last cut of {house} is more than twelve months old"


def history(acts: list[Act], until: date) -> tuple[list[tuple[date, int, int]], dict[str, date]]:
    """For the picture: how many houses had turned and how many were known, a row for every change within a year; and
    since when each of the leaders has turned."""
    begin = until - YEAR
    # it can only change on the day of a step, or when that step is a year old
    days = {begin, until} | {d for a in acts for d in (a.day, a.day + YEAR + timedelta(days=1)) if begin < d <= until}
    rows, since = [], {}
    for day in sorted(days):
        crowd = judge(stand(acts, day))
        if not rows or rows[-1][1:] != (len(crowd.turned), crowd.known) or day == until:
            rows.append((day, len(crowd.turned), crowd.known))
        since = {house: since.get(house, day) for house, why in crowd.leaders.items() if why}
    return rows, since


# -------------------------------------------------------------------- words

def in_words(why: dict[str, Any]) -> str:
    """“warned investors, target −38%”."""
    say = {ADVICE: lambda _: "warned investors",
           RATING: lambda v: "rating cut" if v == DOWNGRADED else f"rating cut to {v}",
           TARGET: lambda v: f"target {signed(v, 0)}", PROFIT: lambda v: f"profit estimate {signed(v, 0)}",
           BUYS: lambda v: f"share of Buy ratings {signed(v, 0, ' points')}"}
    return ", ".join(say[what](why[what]) for what in say if what in why)


def reason(crowd: Crowd) -> str:
    """The figures behind a status: “34 of 59 analyst houses have turned, among them Morgan Stanley (…)”."""
    count = len(crowd.turned)
    text = f"{count or 'None'} of {crowd.known} analyst houses {'has' if count == 1 else 'have'} turned"
    leaders = " and ".join(f"{house} ({why})" for house, why in crowd.leaders.items() if why)
    text += f"{', among them' if count > 1 else ':'} {leaders}" if leaders else ""
    return text + (f". The average of all analysts: {crowd.average}" if crowd.average else "")


def told(act: Act) -> str:
    """One step in words: “cut its Samsung target from ₩500K to ₩350K (−30%)”."""
    of = "memory stocks" if act.stock == ALL else act.stock
    if act.what == ADVICE:
        return f"warned investors against {of}"
    if act.what == RATING:
        up = grade(act.after) > grade(act.before) if act.before else act.after != DOWNGRADED
        known = act.after not in (DOWNGRADED, UPGRADED)
        return (f"{'upgraded' if up else 'downgraded'} {of}{f' from {act.before}' if act.before and known else ''}"
                f"{f' to {act.after}' if known else ''}")
    word = "cut" if (act.percent or 0) < 0 else "raised"
    if act.what == PROFIT or unit(act.after) == "%":
        return f"{word} its {of} {'profit estimate' if act.what == PROFIT else 'target'} by {abs(act.percent):.0f}%"
    after = short_money(amount(act.after), unit(act.after))
    if act.percent is None:
        return f"set its {of} target at {after}"
    return (f"{word} its {of} target from {short_money(amount(act.before), unit(act.before))} to {after} "
            f"({signed(act.percent, 0)})")


def changes(acts: list[Act], after: date, until: date, late: Iterable[Act] = ()) -> list[Act]:
    """The steps of the period that moved something, those of the two leaders first, then by size.

    `late`: steps from before the period that only came to light now.
    """
    def size(a: Act) -> float:
        return abs(a.percent) if a.percent is not None else 1000
    moved = [a for a in acts if a.house != AVERAGE and (after < a.day <= until or a in late) and (
        (a.what, a.after) == (ADVICE, SELL) or a.percent is not None and abs(a.percent) >= SAME * 100
        or a.what == RATING and (a.after in (DOWNGRADED, UPGRADED) or a.before and grade(a.before) != grade(a.after)))]
    return sorted(moved, key=lambda a: (a.house not in LEADERS, -size(a), a.day, a.house))


def counted(moved: list[Act]) -> str:
    """“SK Hynix: 8 targets cut, 2 raised; Micron: 1 rating cut”."""
    out = []
    for stock in (*STOCKS.values(), ALL):
        said = []
        for what in (RATING, TARGET, PROFIT, ADVICE):
            own = [a for a in moved if (a.stock, a.what) == (stock, what)]
            up = sum(a.better or what == PROFIT and a.percent > 0 for a in own)
            name = {PROFIT: "profit estimate", ADVICE: "warning"}.get(what, what)
            for n, word in ((len(own) - up, "" if what == ADVICE else " cut"), (up, " raised")):
                if n:
                    named = f"{n} {name}{'s' if n > 1 else ''}" if up in (0, len(own)) or word == " cut" else str(n)
                    said.append(f"{named}{word}")
        if said:
            out.append(f"{'memory stocks' if stock == ALL else stock}: {', '.join(said)}")
    return "; ".join(out)


# ------------------------------------------------------------------ sources

def short_name(raw: str) -> str:
    """One English name per broker, so two spellings cannot count twice."""
    name = KOREAN_TO_ENGLISH_BROKER.get(raw, raw)
    for word in (" & Securities", " Securities", " Financial"):
        name = name.replace(word, "")
    if name not in FULL:
        name = name.replace(" Investment", "")
    return f"{name} Securities" if name in GROUPS else name


def from_table(stocks: dict[str, dict]) -> list[Act]:
    """The price table of Naver: the newest target and rating of every Korean broker."""
    out = []
    for company, stock in (("SK Hynix", "SK Hynix"), ("Samsung Electronics", "Samsung")):
        for row in (stocks.get(company) or {}).get("actions") or []:
            who_when = date.fromisoformat(row["published_date_iso"][:10]), short_name(row["broker_korean"]), stock
            new, old = row.get("target_price_krw"), row.get("prior_target_krw")
            if new:
                out.append(Act(*who_when, TARGET, target(old) if old and old != new else "", target(new), "",
                               "Naver Finance"))
            now, was = row.get("rating_english") or "", row.get("prior_rating") or ""
            if now and row.get("rating") != "유지":           # “kept”, which the shared list takes for Hold
                out.append(Act(*who_when, RATING, was if grade(was) not in (0, grade(now)) else "", now, "",
                               "Naver Finance"))
    return out


def from_note(note: dict) -> list[Act]:
    """A broker's own note, which also says how far it moved its profit estimate."""
    step, title = note.get("target_price_action") or {}, str(note.get("title") or "")
    stock = STOCKS.get(step.get("ticker") or "") or next(
        (s for s in STOCKS.values() if s.lower() in title.lower()), None)
    if stock is None:
        return []
    day = date.fromisoformat(note["published_date_iso"][:10])
    house = short_name(step.get("broker") or str(note.get("source_id") or "").split("/")[0].strip())
    sign, source, out = "$" if stock == "Micron" else "₩", f"{house} note", []
    new, old = step.get("new_pt"), step.get("prior_pt")
    if new:
        out.append(Act(day, house, stock, TARGET, target(old, sign) if old and old != new else "", target(new, sign),
                       title, source))
    moved = (note.get("key_metrics") or {}).get(f"fy{(day.year + 1) % 100}_eps_revision_pct")
    if isinstance(moved, (int, float)) and moved:
        out.append(Act(day, house, stock, PROFIT, "", f"{moved:+.0f}%", title, source))
    return out


def from_averages(moved: dict[tuple[str, str], float], day: date) -> list[Act]:
    """The two averages of all analysts, if they moved by 10 or more within three months. `moved`: (stock, PROFIT or
    BUYS) → percent or points."""
    return [Act(day, AVERAGE, stock, what, "", f"{change:+.0f}%", "", "Yahoo Finance")
            for (stock, what), change in moved.items() if abs(change) >= CUT]
