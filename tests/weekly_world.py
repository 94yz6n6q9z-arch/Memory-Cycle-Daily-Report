"""A made-up week for the tests: prices, news, analyst moves and an AI that answers by rule.

Everything lies in a folder of its own (`enter`). So no test reads the saved
state of the daily report, needs the network or costs money.

The week is 1 to 8 January 2027. As in December, SK Hynix is far below its high,
the cycle is in phase 5 and the tape alarm is at 3.
"""
import csv
import json
import math
import re
import shutil
from datetime import date, datetime, timedelta, timezone
from dataclasses import make_dataclass
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd

from src.analysis import adr_aggregator, adr_filing_detector, competitor_aggregator
from src.analysis.signal_scoring import BrokerAction
from src.config import ALL_TICKERS, HAIKU_MODEL
from src.data.news import NewsItem
from src.weekly import dram, report, signals, stories, writer
from src.weekly.before import CAPTIVE, Before
from src.weekly.catalog import CATALOG, TIER
from src.weekly.collect import Harvest, Log
from src.weekly.cost import Meter
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL, Carry
from src.weekly.period import Period

REPO = Path(__file__).resolve().parent.parent
D, UTC = date.fromisoformat, timezone.utc
WEEK = Period(D("2027-01-01"), D("2027-01-08"))
SINCE, NOW = datetime(2027, 1, 1, 22, 20, tzinfo=UTC), datetime(2027, 1, 8, 22, 5, tzinfo=UTC)
DAYS = [d for d in pd.bdate_range("2024-06-03", "2027-01-12")
        if d.date().isoformat() not in ("2026-12-25", "2026-12-31", "2027-01-01")]


# -------------------------------------------------------------------- prices

def path(*points):
    """A price that runs evenly from one (day, price) to the next."""
    x = [D(d).toordinal() for d, _ in points]
    y = np.interp([d.toordinal() for d in DAYS], x, [math.log(v) for _, v in points])
    return pd.Series(np.exp(y), index=pd.DatetimeIndex(DAYS))


def closes(**changes):
    """By company name. `changes` replaces single companies."""
    flat = {name: path(("2024-06-03", 90.0), ("2027-01-12", 110.0)) for name in ALL_TICKERS}
    flat["SK Hynix"] = path(("2024-06-03", 200e3), ("2025-06-02", 260e3), ("2026-06-22", 2862e3),
                            ("2026-07-31", 1718e3), ("2026-12-01", 1190e3), ("2027-01-12", 1170e3))
    flat["Samsung Electronics"] = path(("2024-06-03", 75e3), ("2026-06-22", 420e3), ("2027-01-12", 184e3))
    flat["Micron"] = path(("2024-06-03", 125.0), ("2026-06-22", 1300.0), ("2026-12-01", 775.0), ("2027-01-12", 760.0))
    return pd.DataFrame({**flat, **changes})


def candles(close):
    return pd.DataFrame({"close": close, "high": close * 1.01, "low": close * 0.99, "volume": 2e6})


# --------------------------------------------------------- what was collected

def item(title, day="2027-01-05", source="Reuters", url=None, summary=None):
    return NewsItem(title=title, url=url or "https://news.example/" + re.sub(r"\W+", "-", title.lower()),
                    source=source, published=datetime.combine(D(day), datetime.min.time(), UTC).replace(hour=9),
                    summary=summary)


NEWS = [
    item("SK Hynix raises HBM output", "2027-01-04"),
    item("DRAM spot prices slip again as buyers wait", "2027-01-06"),
    item("Congress passes chip export controls", "2027-01-05", source="Axios"),
    item("Micron signs five-year supply contract", "2027-01-07"),
    item("Local bakery wins award", "2027-01-05"),
]


def action(day, change, score, ticker="000660.KS", broker="Mirae Asset", source="Naver Finance", new=2_000_000,
           tier="A", estimate=None):
    prior = None if change is None else round(new / (1 + change / 100))
    return BrokerAction(ticker=ticker, broker_canonical=broker, broker_raw_name=broker, action_date_iso=day,
                        source=source, target_price_new=new, target_price_prior=prior,
                        target_price_pct_change=change, rating_change="none", rating_change_label="Buy", score=score,
                        tier=tier, fy27_eps_pct_change=estimate, score_breakdown={})


def harvest(**changes):
    prices = changes.pop("closes", closes())
    until = prices.loc[:pd.Timestamp(WEEK.end)]
    return Harvest(**{**dict(
        now=NOW, since=SINCE, closes=until, tape=candles(until["SK Hynix"]), benchmark=until["S&P 500"],
        news=list(NEWS), searches=(50, 50), actions=[action("2026-12-20", -12.0, -6.0)],
        pe={"SK Hynix": 2.3, "Micron": 3.8, "Samsung": 2.4},
        cash={"Microsoft": 66.0, "Alphabet": 118.0, "Meta": 99.0, "Amazon": 176.0},
        results={"MSFT": [D("2027-01-28")]}), **changes})


# ----------------------------------------------------------- the last report

ON = {"t1_efficiency_shock", "t1_oem_inventory", "t1_price_cuts_no_demand", "t2_capex_parabolic", "t2_insider_sales",
      "t2_ltas_signed", "t2_pe_compressed", "t2_hyperscaler_capex_revenue", "t2_spot_contract_spread",
      "t3_eps_miss_guidance"}
PARTLY = {"t1_spot_decline", "t1_demand_destruction", "t2_eps_revisions", "t3_capex_plateau", "t4_capex_slashed"}


def before(**changes):
    statuses = {i: FIRED if i in ON else PARTIAL if i in PARTLY else NOT_FIRED for i in CATALOG}
    statuses.update(changes.pop("statuses", {}))
    through = WEEK.after.isoformat()
    return Before(**{**dict(
        end=WEEK.after, statuses=statuses, since={i: D("2026-10-01") for i in CATALOG},
        chances={"base": 50, "bull": 21, "bear": 29},
        windows={"base": ("Q3 2027", "Q4 2027"), "bull": ("Q1 2028", "Q3 2028"), "bear": ("Q1 2027", "Q2 2027")},
        phase=5, phase_since=D("2026-08-08"), alarm=3, alarm_since=D("2026-07-31"),
        carry=Carry(SINCE, {"level": 3, "level_since": "2026-07-31", "through": through},
                    {"current_phase": 5, "phase_5_detected_date_iso": "2026-08-08", "through": through},
                    notes={"t1_lead_times": "Lead times stay long."}, captive=52)), **changes})


def daily_state(day, **statuses):
    """What the daily report saves at the end of a run, with other statuses for single signals."""
    everything = {i: NOT_FIRED for i in CATALOG if i != CAPTIVE} | statuses
    case = lambda chance, first, last: dict(probability_pct=chance, peak_months_away=1.0, return_to_peak_pct=0.0,
                                            peak_window_start=first, peak_window_end=last)
    return {
        "saved_at_iso": f"{day}T14:00:00.123456",
        "executive_summary": dict(
            current_phase=5, current_phase_label="Decline", tier_status_summary="", new_triggers_today=["Old"],
            base_case=case(50.4, "Q3 2027", "Q4 2027"), bull_case=case(20.6, "Q1 2028", "Q3 2028"),
            bear_case=case(29, "Q1 2027", "Q2 2027"), delta_from_prior_text="Old.", executive_brief="Old.",
            urgent_attention_needed=False, urgent_attention_text=""),
        "indicator_assessments": [
            dict(id=i, tier=TIER[i], name=f"Name of {i}", description="", what_to_look_for="", current_status=s,
                 where_we_stand=f"Text about {i}.", latest_developments="Old.", relevant_links=[], change_vs_prior="Old.")
            for i, s in everything.items()]}


# ------------------------------------------------------------------- folder

class Clock(datetime):
    """For shared rules that look at the last 30 days before the present moment."""
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)


def enter(folder, monkeypatch):
    """Makes `folder` the working folder, with price files as the daily report writes them."""
    for module in (adr_aggregator, adr_filing_detector, competitor_aggregator):
        monkeypatch.setattr(module, "datetime", Clock)
    shutil.copytree(REPO / "data", folder / "data", ignore=shutil.ignore_patterns("*.csv"))
    (folder / "state" / "digests").mkdir(parents=True)
    monkeypatch.chdir(folder)
    spot([(d, 60.0 if d < "2026-12-05" else 50.0) for d in workdays("2026-10-05", "2027-01-08")])
    table(dram.FORECASTS, [dict(
        row_id=1, quarter="Q1_2027", segment="conventional_dram_aggregate", low_pct=30.0, high_pct=40.0,
        central_pct=35.0, source="trendforce_press_release", source_url="https://trendforce.example/1",
        published_date="2026-12-20", supersedes_id="", notes="")])
    captive = dict(status=NOT_FIRED, position_score=52, status_reasoning="In the middle.", market_deployed_cell=(3, 1),
                   workload_implied_cell=(2, 1), operative_context_tokens=48_820, context_band_name="C2",
                   frontier_kv_gb_per_1m_tokens=4.62, frontier_model_name="Example model", hbm_bit_demand_index=41.7,
                   enterprise_ai_run_rate_usd_b=97.0, enterprise_ai_yoy_growth_pct=235.1,
                   sanity_signal_hbm_price_trend="falling", substitution_risk_notes=[
                       "Example WSE-3: estimated <1% AI compute share (Single-wafer chip.)"])
    monkeypatch.setattr(signals, "compute_dhcr_snapshot", lambda **_: make_dataclass("Captive", list(captive))(**captive))


def workdays(first, last):
    return [d.date().isoformat() for d in pd.bdate_range(first, last)]


def spot(prices):
    table(dram.SPOT, [dict(date=d, sku="DDR5_16Gb_4800_5600", session_avg=p, daily_high=p, daily_low=p,
                           session_change_pct=0.0, source="trendforce", scraped_at=f"{d}T12:00:00+00:00", provenance="")
                      for d, p in prices])


def table(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        out = csv.DictWriter(file, list(rows[0]))
        out.writeheader()
        out.writerows(rows)


# ----------------------------------------------------------------------- AI

class AI:
    """Stands in for the AI service and notes every question.

    opinions  signal id → fields of the answer, or one set per reading; else the last status
    topics    piece of a headline → signal ids
    events    piece of a headline → event signals, as the extraction step returns them
    scores    piece of a headline → score; else 8 for memory makers and memory words, 1 for others
    fails     words of a question that gets no answer
    """
    MEMORY = re.compile(r"hynix|micron|samsung|dram|hbm|nand|memory|chip", re.I)

    def __init__(self, opinions=None, topics=None, events=None, scores=None, report=None, fails=()):
        self.opinions, self.topics = opinions or {}, topics or {}
        self.events, self.scores, self.report = events or {}, scores or {}, report
        self.fails, self.asked, self.batches, self.read = fails, [], {}, {}
        self.messages = NS(create=self._create, batches=NS(
            create=self._submit, results=self._results, cancel=lambda b: NS(id=b),
            retrieve=lambda b: NS(id=b, processing_status="ended")))

    def _submit(self, requests):
        name = f"batch-{len(self.batches)}"
        self.batches[name] = requests
        return NS(id=name)

    def _results(self, name):
        for r in self.batches[name]:
            try:
                yield NS(custom_id=r["custom_id"], result=NS(type="succeeded", message=self._create(**r["params"])))
            except ConnectionError:
                yield NS(custom_id=r["custom_id"], result=NS(type="errored"))

    def _create(self, **q):
        text = q["messages"][0]["content"]
        kind, answer = self._answer(q.get("system") or "", text)
        self.asked.append((kind, text))
        if any(word in text for word in self.fails):
            raise ConnectionError("no answer")
        answer = answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)
        return NS(model=q["model"], stop_reason="end_turn", content=[NS(type="text", text=answer)],
                  usage=NS(input_tokens=len(text) // 4, output_tokens=len(answer) // 4))

    def _answer(self, system, text):
        if system == writer.RULES:
            return "report", self.report(text) if callable(self.report) else self.report or written(text)
        if text.startswith("SIGNAL:"):
            return "signal", self._opinion(text)
        if "relevance filter" in text:
            return "score", "\n".join(f"{n} {self._score(t)}" for n, t in re.findall(r"(?m)^(\d+)\. \[[^\]]*\] (.+)$", text))
        rows = re.findall(r"(?m)^\[(\d+)\] \([^)]*\) (.+)$", text)
        if "STRUCTURED EVENT SIGNALS" in text:
            none = dict(adr_signals=None, competitor_signals=None, capex_signals=None)
            return "events", {"extractions": [{"news_index": int(n), **none, **found} for n, t in rows
                                              for piece, found in self.events.items() if piece in t]}
        if "pre-processing a news feed" in text:
            return "sort", {"broker_actions": [], "price_commentary": [], "relevant_news": [
                {"n": int(n), "note": f"Says: {t}", "indicators": self._signals(t)} for n, t in rows]}
        raise AssertionError(f"unknown question: {text[:200]}")

    def _score(self, title):
        return next((s for piece, s in self.scores.items() if piece in title), 8 if self.MEMORY.search(title) else 1)

    def _signals(self, title):
        return next((ids for piece, ids in self.topics.items() if piece in title), [])

    def _opinion(self, text):
        name = re.search(r"\(id (\w+),", text)[1]
        prior = re.search(r"PRIOR STATUS \(last report\): (.+)", text)[1]
        given = self.opinions.get(name, {})
        if isinstance(given, list):
            given = given[self.read.get(name, 0)]
            self.read[name] = self.read.get(name, 0) + 1
        return {"evidence_count": 1, "evidence_sources": ["Reuters"], "consensus_direction": f"Assessment of {name}.",
                "convergence": "high", "fired_status": prior, "fired_status_evidence": ["A reason."],
                "evidence_for_change_vs_yesterday": "none", "deciding": 0, "key_quotes_consolidated": [],
                "confidence": "high", **given}

    def kinds(self):
        return [kind for kind, _ in self.asked]


def finished(folder, monkeypatch, ai=None, last=None, **collected):
    """A complete report of the made-up week and its sentences."""
    enter(folder, monkeypatch)
    ai = ai or AI(topics={"supply contract": ["t2_ltas_signed", "t4_capex_slashed"]}, opinions={
        "t4_capex_slashed": {"fired_status": FIRED, "deciding": 1,
                             "evidence_for_change_vs_yesterday": "Micron stops a second plant."}})
    meter, log, last = Meter(ai, sleep=lambda s: None), Log(), last or before()
    got = harvest(**collected)
    found = stories.read_news(got, meter)
    outcome = signals.judge(WEEK, last, got, found, "flat", meter, log)
    page = report.build(WEEK, last, got, outcome, found, log)
    words = report.write(page, outcome, last.brief, meter, log)
    page.down, page.health, page.sources = log.down, log.health, log.sources
    return page, words


def written(material):
    """A plain report without any figure, which passes every check."""
    changed = material.split("SIGNALS THAT CHANGED")[1].split("ALL SIGNALS")[0]
    chance = {c: int(re.search(rf"(?m)^- {c}: (\d+)%", material)[1]) for c in ("base", "bull", "bear")}
    windows = {c: re.search(rf"(?m)^- {c}: [^|]*\|[^|]*\| (.+?) to (.+?) \|", material).groups() for c in chance}
    news = [int(n) for n in re.findall(r"(?m)^(\d+) \| ", material.split("\nNEWS (")[1].split("ANALYST MOVES")[0])][:1]
    line = lambda text: {"text": text, "news": news}
    return {
        "headline": "Memory prices fell a little further.",
        "changed": [line("Buyers of memory chips are waiting.")], "matters": [line("The decline goes on.")],
        "same": [line("The large orders stand.")],
        "moves": [{"signal": i, **line("The news of the week decided this.")}
                  for i in re.findall(r"(?m)^- (t\d_\w+) \|", changed)],
        "cards": [{"signal": i, "stand": line("It stands where it stood."), "week": {"text": "", "news": []}}
                  for i in re.findall(r"(?m)^- (t\d_\w+) \|.*\| (?:card|short)$", material)],
        "chances": chance, "chance_reason": "Nothing moved them.",
        "windows": {c: {"first": a, "last": b} for c, (a, b) in windows.items()},
        "themes": [{"title": "Prices", "items": [line("Spot prices slipped.")]}],
        "analysts": "Few moves this week.", "next": [line("Results come at the end of the month.")]}
