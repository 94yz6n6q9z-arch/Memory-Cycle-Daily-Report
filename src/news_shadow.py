"""v3.47.2 — silent test of the leaner news steps (src/analysis/lean_news.py).

Last step of the daily job, after the report was sent and saved. It takes the
copy that src/run_recorder.py kept of the run, puts the same headlines through
the leaner steps and writes every difference to state/news_shadow/. The report
never reads that folder.

  * Same small model as today, half-price batches only. If a batch fails or
    takes too long, the test ends for that day; nothing is asked at full price.
  * At most COST_CAP_USD a day, checked against the worst case before sending.
  * Stops by itself after RUNS_NEEDED complete days, at the latest on LAST_DAY.

  <date>.json              result: counts, signals, events, cost
  <date>_headlines.jsonl   one line per headline: today's and the new decision
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.analysis import lean_news as lean
from src.analysis.adr_filing_detector import detect_and_log_adr_events
from src.analysis.batch_client import run_batch
from src.analysis.signal_reasoner import REASONER_SYSTEM_PROMPT, _gather_evidence_for_signal
from src.config import HAIKU_MODEL, INDICATORS, LLM_TEMPERATURE
from src.data.news import NewsItem
from src.run_recorder import ENV_DIR, FILE_NAME, usage_of

logger = logging.getLogger(__name__)

RUNS_NEEDED = 5
MAX_DAYS = 10                   # complete or not, so a broken test cannot run for ever
LAST_DAY = "2027-01-31"         # holds even if no result could ever be saved
COST_CAP_USD = 0.30
TIME_LIMIT_S = 20 * 60
LATEST_START_S = 28 * 60        # after the run began; the whole job has 55 minutes
OUT_DIR = Path("state/news_shadow")
PRIOR_STATE = Path("state/prior_state.json")

# US dollars per million tokens (in, out). The batch service charges half.
PRICE = {"small": (1.0, 5.0), "large": (3.0, 15.0)}


class Stop(Exception):
    """Ends the test for today; the reason goes into the result file."""


# ============================================================
# Cost
# ============================================================

def cost_usd(usage: dict, size: str = "small") -> float:
    price_in, price_out = PRICE[size]
    tokens_in = (usage["input_tokens"] + 1.25 * usage["cache_creation_input_tokens"]
                 + 0.1 * usage["cache_read_input_tokens"])
    usd = (tokens_in * price_in + usage["output_tokens"] * price_out) / 1e6
    return usd / 2 if usage["half_price"] else usd


def worst_case_usd(requests: list[dict]) -> float:
    """Upper limit before sending: three bytes per token in, the full length out."""
    price_in, price_out = PRICE["small"]
    return sum(len(json.dumps(r["params"], ensure_ascii=False).encode()) / 3 * price_in
               + r["params"]["max_tokens"] * price_out for r in requests) / 1e6 / 2


class Batches:
    """Asks at half price only and keeps the bill per step."""

    def __init__(self, client: Any, sleep=time.sleep, clock=time.monotonic):
        self.client, self.sleep, self.clock = client, sleep, clock
        self.deadline = clock() + TIME_LIMIT_S
        self.bill: dict[str, float] = defaultdict(float)
        self.seconds: dict[str, int] = {}
        self.cut_off: list[str] = []

    def ask(self, **steps: list[dict]) -> dict[str, str]:
        """Send all steps as one batch; return the answer text per request."""
        step_of = {r["custom_id"]: step for step, rs in steps.items() for r in rs}
        requests = [r for rs in steps.values() for r in rs]
        name = " + ".join(steps)
        if not requests:
            return {}
        if sum(self.bill.values()) + worst_case_usd(requests) > COST_CAP_USD:
            raise Stop(f"cost cap reached before: {name}")
        left = self.deadline - self.clock()
        if left < 60:
            raise Stop(f"no time left for: {name}")
        sent = self.clock()
        done, missing = run_batch(
            self.client, requests, label=f"Silent test, {name}",
            poll_cap_seconds=int(min(left, 600)), _sleep=self.sleep, _monotonic=self.clock)
        self.seconds[name] = round(self.clock() - sent)
        for cid, message in done.items():
            usage = usage_of(message)
            self.bill[step_of[cid]] += cost_usd({**usage, "half_price": True})
            if usage["stop_reason"] == "max_tokens":
                self.cut_off.append(cid)
        if missing:
            raise Stop(f"no answer for: {', '.join(missing)}")
        return {cid: message.content[0].text for cid, message in done.items()}


# ============================================================
# Signals: the same question with only the news block replaced
# ============================================================

_NEWS_START = "Relevant fast-tier news items:\n"
_NEWS_END = "\n\nSignal-specific structured data"


def news_for_signal(indicator: Any, news: list[dict]) -> list[dict]:
    """The live choice of articles. The neutral id keeps the special cases out,
    one of which adds analyst moves to the saved state."""
    found = _gather_evidence_for_signal(
        replace(indicator, id="silent_test"), [], news, None, None, [], {})
    return [{k: n.get(k) for k in ("title", "url", "source")} for n in found["relevant_news"]]


def with_news(question: str, old: list[dict], new: list[dict]) -> str:
    start = question.index(_NEWS_START) + len(_NEWS_START)
    end = question.index(_NEWS_END, start)
    if question[start:end] != json.dumps(old, default=str, indent=2):
        raise ValueError("news block not found in the signal question")
    return question[:start] + json.dumps(new, default=str, indent=2) + question[end:]


def _signal_request(signal_id: str, question: str) -> dict:
    return {"custom_id": signal_id, "params": {     # as in signal_reasoner
        "model": HAIKU_MODEL, "max_tokens": 1500, "temperature": LLM_TEMPERATURE,
        "system": REASONER_SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": question}]}}


def _verdict(text: str) -> tuple[str, list]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].removeprefix("json")
    try:
        data = json.loads(raw)
        return data.get("fired_status", "Not fired"), data.get("fired_status_evidence", [])
    except (ValueError, AttributeError):
        return "unreadable answer", []


def _fingerprint(question: str) -> str:
    return hashlib.sha256(question.encode()).hexdigest()[:16]


def compare_signals(recorded: list[dict], news: list[dict], batches: Batches,
                    last: dict, final: dict) -> dict:
    by_id = {ind.id: ind for ind in INDICATORS}
    out, changed = {}, []
    for sid, r in sorted({r["id"]: r for r in recorded}.items()):
        new_news = news_for_signal(by_id[sid], news)
        question = with_news(r["question"], r["news"], new_news)
        before = last.get(sid, {})
        titles_today = {n["title"] for n in r["news"]}
        titles_new = {n["title"] for n in new_news}
        out[sid] = {
            "today": r["status"], "new": r["status"], "in_report": final.get(sid),
            "asked_again": question != r["question"],
            "news_only_today": sorted(titles_today - titles_new),
            "news_only_new": sorted(titles_new - titles_today),
            "news_both": len(titles_today & titles_new),
            "question_today": _fingerprint(r["question"]), "question_new": _fingerprint(question),
            # The same question as in the last comparison: was the status the same too?
            "repeat_today": before.get("question_today") == _fingerprint(r["question"]),
            "repeat_new": before.get("question_new") == _fingerprint(question),
            "status_last_time": before.get("today"),
            "usd_today": round(cost_usd(r), 5)}
        if question != r["question"]:
            changed.append(_signal_request(sid, question))
    for sid, text in batches.ask(signals=changed).items():
        out[sid]["new"], out[sid]["reasons_new"] = _verdict(text)
        out[sid]["reasons_today"] = next(r["reasons"] for r in recorded if r["id"] == sid)
    return out


# ============================================================
# Headlines, sorting, events
# ============================================================

def _norm(text: Optional[str]) -> str:
    return " ".join((text or "").lower().split())


def used_in_report(report: dict, items: list[NewsItem]) -> set[str]:
    """Titles of the fetched headlines the finished report points to."""
    by_url = {i.url: i.title for i in items if i.url}
    by_title = {_norm(i.title): i.title for i in items}
    links = report["key_news"] + [link for links in report["links"].values() for link in links or []]
    found = {by_url.get(link.get("url")) or by_title.get(_norm(link.get("headline") or link.get("title")))
             for link in links if isinstance(link, dict)}
    return found - {None}


def _event_facts(entries: list[dict]) -> dict[str, dict]:
    return {f"{group} | {e['evidence']}": e[group] for e in entries
            for group in ("adr_signals", "competitor_signals", "capex_signals") if group in e}


def _without_links(rows: list[dict]) -> list[dict]:
    return [{k: v for k, v in r.items() if k != "source_url"} for r in rows]


def _adr_facts(items: list[NewsItem]) -> dict:
    """What the word-based listing detector finds; written to a throw-away folder."""
    with tempfile.TemporaryDirectory() as folder:
        found = detect_and_log_adr_events(items, log_dir=Path(folder))
    return {k: found[k] for k in ("edgar_entries", "headline_entries", "signals")}


def _side(kept: set[str], sorted_news: dict, title: str, score: int) -> dict:
    row = next((r for r in sorted_news["relevant_news"] if r["title"] == title), None)
    side: dict[str, Any] = {"score": score, "kept": title in kept, "sorted": row is not None}
    if row:
        side.update(signals=row["indicators"], note=row["summary"])
    return side


def compare(recorded: dict[str, list[dict]], batches: Batches, last: dict, final: dict,
            result: dict, headlines: list[dict]) -> None:
    """Fill `result` and `headlines` step by step, so a stop keeps what is there."""
    scored = recorded["scored"][-1]
    rows = {r["title"]: r for r in scored["items"]}
    items = [NewsItem(r["title"], r["url"], r["source"], r["published"], r["summary"])
             for r in scored["items"]]

    # Today's results. The sort step repeats each title; where it changed one, its number counts.
    kept_today = [i for i in items if rows[i.title]["score"] >= scored["min_score"]]
    titles_today = {i.title for i in kept_today}
    sorted_today = recorded["sorted"][-1]
    tags = sorted_today["indicator_relevance"]
    news_today = []
    for r in sorted_today["relevant_news"]:
        n = r.get("index")
        by_number = kept_today[n].title if isinstance(n, int) and 0 <= n < len(kept_today) else None
        news_today.append({
            "title": r.get("title") if r.get("title") in titles_today else by_number,
            "summary": r.get("summary"),
            "indicators": sorted(ind for ind, numbers in tags.items() if n in numbers)})
    result["cost_usd"]["today"] = {
        step: round(sum(cost_usd(u, "large" if step == "write" else "small") for u in usages), 4)
        for step, usages in {
            **{s: [u for u in recorded["usage"] if u["step"] == s]
               for s in ("score", "price articles", "write")},
            "sort": [sorted_today], "events": recorded["events"][-1:],
            "signals": recorded["signal"]}.items()}

    # New: score
    auto, to_score, no_match = lean.split_by_keywords(items)
    answers = batches.ask(score=lean.score_requests(to_score))
    scores, unscored = lean.read_scores(answers, to_score)
    new_score = {**{i.title: 10 for i in auto}, **{i.title: s for i, s in zip(to_score, scores)}}
    kept = [(i, new_score[i.title]) for i in auto + to_score if new_score[i.title] >= lean.KEEP_FROM]
    titles_new = {i.title for i, _ in kept}
    used = used_in_report(recorded["report"][-1], items)
    result["headlines"] = {
        "fetched": len(items), "scored": len(to_score), "without_score": unscored,
        "first_pass_differs": sorted(
            i.title for i in no_match if rows[i.title]["reason"] != "no keyword match"),
        "kept_today": len(titles_today), "kept_new": len(titles_new),
        "kept_both": len(titles_today & titles_new)}
    result["used_in_report"] = {
        "headlines": len(used), "lost": sorted(used - titles_new)}

    # New: sort and events
    kept_items = [i for i, _ in kept]
    answers = batches.ask(sort=lean.sort_requests(kept), events=lean.event_requests(kept_items))
    sorted_new = lean.read_sorted(answers, kept)
    for_writer_today = {r["title"] for r in news_today[:lean.WRITER_LIMIT]}
    for_writer_new = {r["title"] for r in sorted_new["relevant_news"][:lean.WRITER_LIMIT]}
    result["used_in_report"]["not_for_writer_today"] = sorted(used - for_writer_today)
    result["used_in_report"]["not_for_writer_new"] = sorted(used - for_writer_new)
    result["sorting"] = {
        name: {"news": len(news["relevant_news"]),
               "analyst_moves": _without_links(news["broker_actions"]),
               "price_comments": _without_links(news["trendforce_commentary"]),
               "news_per_signal": {k: len(v) for k, v in sorted(news["indicator_relevance"].items())}}
        for name, news in (("today", sorted_today), ("new", sorted_new))}
    result["sorting"]["today"]["cut_off"] = sorted_today["stop_reason"] == "max_tokens"

    side_today = {"relevant_news": news_today}
    headlines += [{
        "title": i.title, "source": i.source, "published": i.published, "used": i.title in used,
        "today": _side(titles_today, side_today, i.title, rows[i.title]["score"]),
        "new": _side(titles_new, sorted_new, i.title, new_score[i.title])}
        for i in auto + to_score]

    facts_today = _event_facts(recorded["events"][-1]["entries"] if recorded["events"] else [])
    facts_new = _event_facts(lean.read_events(answers, kept_items, result["date"]))
    result["events"] = {
        "today": facts_today, "new": facts_new,
        "listing_detector_today": _adr_facts([replace(
            i, summary=f"[Relevance {rows[i.title]['score']}/10: {rows[i.title]['reason']}] {i.summary or ''}")
            for i in kept_today]),
        "listing_detector_new": _adr_facts(kept_items)}

    # New: signals
    result["signals"] = compare_signals(
        recorded["signal"], lean.news_for_signals(kept, sorted_new), batches, last, final)


# ============================================================
# Run
# ============================================================

def load_run(folder: Path) -> dict[str, list[dict]]:
    """The recorded run, grouped by kind. Empty when nothing was recorded."""
    kinds: dict[str, list[dict]] = defaultdict(list)
    path = folder / FILE_NAME
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            kinds[row["kind"]].append(row)
    return kinds


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run(folder: Path, client: Any, out_dir: Path = OUT_DIR, prior_state: Path = PRIOR_STATE,
        now: Optional[datetime] = None, sleep=time.sleep, clock=time.monotonic) -> Optional[dict]:
    """One silent comparison. Returns the result, or None when there is nothing to do."""
    now = now or datetime.now(timezone.utc)
    earlier = {p.stem: _read(p) for p in sorted(out_dir.glob("*.json"))}
    complete = [day for day, r in earlier.items() if r.get("complete")]
    if (len(complete) >= RUNS_NEEDED or len(earlier) >= MAX_DAYS
            or now.date().isoformat() > LAST_DAY):
        print(f"Silent test finished: {len(complete)} complete days. Nothing asked, no cost.")
        return None
    recorded = load_run(folder)
    absent = [k for k in ("start", "scored", "sorted", "signal", "report") if not recorded[k]]
    if absent:
        print(f"Nothing to compare, the run left no record of: {', '.join(absent)}")
        return None
    began = datetime.fromisoformat(recorded["start"][-1]["at"])
    date = began.date().isoformat()
    if date in complete:
        print(f"{date} is already compared. Nothing asked, no cost.")
        return None

    batches = Batches(client, sleep, clock)
    state = _read(prior_state)
    final = {a["id"]: a.get("current_status") for a in state.get("indicator_assessments", [])
             if state.get("saved_at_iso", "")[:10] == date}
    last = earlier[complete[-1]]["signals"] if complete else {}
    result: dict[str, Any] = {"date": date, "complete": False, "problem": None,
                              "cost_usd": {"today": {}, "new": {}}}
    headlines: list[dict] = []
    try:
        if (now - began).total_seconds() > LATEST_START_S:
            raise Stop("the report took unusually long, no time left in this job")
        compare(recorded, batches, last, final, result, headlines)
        result["complete"] = True
    except Exception as e:
        result["problem"] = str(e) if isinstance(e, Stop) else f"{type(e).__name__}: {e}"
    result["cost_usd"]["new"] = {step: round(usd, 4) for step, usd in batches.bill.items()}
    result["cut_off"], result["seconds"] = batches.cut_off, batches.seconds

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{date}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out_dir / f"{date}_headlines.jsonl").write_text(
        "".join(json.dumps(h, ensure_ascii=False) + "\n" for h in headlines), encoding="utf-8")
    print_summary(result, len(complete) + result["complete"])
    return result


def print_summary(r: dict, number: int) -> None:
    print(f"Silent test of the leaner news steps, {r['date']}: "
          + (f"day {number} of {RUNS_NEEDED} complete" if r["complete"] else "INCOMPLETE"))
    if r["problem"]:
        print(f"::warning title=Silent test incomplete::{r['problem']}")
    if "headlines" in r:
        h, u = r["headlines"], r["used_in_report"]
        print(f"  headlines kept: today {h['kept_today']}, new {h['kept_new']}, both {h['kept_both']}; "
              f"used in the report {u['headlines']}, of these lost {len(u['lost'])}")
    if "signals" in r:
        s = r["signals"].values()
        print(f"  signals: {sum(x['asked_again'] for x in s)} of {len(s)} asked again, "
              f"{sum(x['today'] != x['new'] for x in s)} with a different status")
    print("  cost in USD: " + ", ".join(
        f"{side} {sum(steps.values()):.3f} {steps}" for side, steps in r["cost_usd"].items()))


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        from anthropic import Anthropic
        run(Path(os.environ[ENV_DIR]), Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"]))
    except Exception as e:      # the report is out; a fault here must stay harmless
        print(f"::warning title=Silent test failed::{type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
