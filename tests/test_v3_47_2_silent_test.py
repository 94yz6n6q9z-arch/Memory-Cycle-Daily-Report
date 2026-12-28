"""v3.47.2 — silent test of the leaner news steps.

Two promises are checked here: the daily report comes out the same with and
without the recording, and the silent test stays silent, cheap and finite.
No network; the AI is a stand-in that always answers the same way.
"""
import hashlib
import json
import random
import re
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import yaml

from src import news_shadow, run_recorder
from src.analysis import lean_news as lean
from src.analysis import llm_summarizer, news_event_extractor, signal_reasoner
from src.config import (
    INDICATORS, TRACKED_ANALYSTS, TRACKED_BROKERS, TRACKED_COMPANIES, TRACKED_CONCEPTS,
)
from src.data import news as news_module
from src.data.news import NewsItem

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)
TOPICS = ("SK Hynix raises HBM output", "Micron target price raised by UBS",
          "Samsung DRAM contract prices climb", "Hyperscaler capex plans for 2027",
          "Multi-year LTA signed for HBM4", "New phone colours announced",
          "NVIDIA orders more memory", "Local football results")


def headlines(n=130):
    items = [NewsItem(f"{TOPICS[i % len(TOPICS)]} no {i} - Outlet", f"https://example.com/{i}",
                      "Google News (memory)", NOW - timedelta(minutes=i),
                      f"{TOPICS[i % len(TOPICS)]} no {i}  Outlet") for i in range(n)]
    items.insert(3, NewsItem("[FILING] 424B4 SK Hynix", "https://example.com/filing",
                             "SEC EDGAR", NOW, None))
    return items


def pick(text, n):
    return int(hashlib.md5(text.encode()).hexdigest(), 16) % n


class AI:
    """Answers the questions of today's steps and of the leaner ones."""

    def __init__(self, fail=None, status="Fired"):
        self.asked, self.batches = [], {}
        self.fail, self.status = fail, status
        self.messages = NS(create=self.create, batches=NS(
            create=self._send, retrieve=lambda i: NS(processing_status="ended"),
            results=self._results, cancel=lambda i: None))

    def create(self, **p):
        self.asked.append(("full price", p))
        return self.answer(p, "standard")

    def _send(self, requests):
        self.asked += [("half price", r["params"]) for r in requests]
        self.batches[f"b{len(self.batches)}"] = requests
        return NS(id=f"b{len(self.batches) - 1}")

    def _results(self, batch_id):
        for r in self.batches[batch_id]:
            bad = self.fail and r["custom_id"].startswith(self.fail)
            yield NS(custom_id=r["custom_id"], result=NS(
                type="errored" if bad else "succeeded",
                message=None if bad else self.answer(r["params"], "batch")))

    def answer(self, p, tier):
        text = self._text(p["messages"][0]["content"])
        return NS(content=[NS(text=text)], stop_reason="end_turn", usage=NS(
            input_tokens=1000, output_tokens=200, cache_creation_input_tokens=0,
            cache_read_input_tokens=0, service_tier=tier))

    def _text(self, q):
        if q.startswith("You are a relevance filter"):
            rows = re.findall(r"(?m)^(\d+)\. \[[^\]]*\] (.+)$", q.split("Headlines:\n")[1])
            score = lambda t: 1 if "phone" in t or "football" in t else 5 + pick(t, 5)
            if "No reasons" in q:
                return "\n".join(f"{n} {score(t)}" for n, t in rows)
            return json.dumps([{"score": score(t), "reason": "buyers cautious"} for _, t in rows])
        if "pre-processing a news feed" in q:
            rows = [(int(n), t) for n, t in re.findall(
                r"(?m)^\[(\d+)\] \(.* \| [^)|]*\) (.+)$", q.split("NEWS ITEMS TO TRIAGE:")[1])]
            if "Never repeat its title" in q:
                return json.dumps({
                    "broker_actions": [{"n": rows[0][0], "ticker": "MU", "broker": "UBS",
                                        "action": "target_raised", "detail": "$500 -> $600"}],
                    "price_commentary": [],
                    "relevant_news": [{"n": n, "note": "multi-year LTA",
                                       "indicators": ["t2_ltas_signed", "made_up"]} for n, _ in rows]
                    + [{"n": 9999, "note": "never asked", "indicators": []}]})
            return json.dumps({
                "relevant_news": [{"index": n, "title": t, "url": "", "source": "", "summary": "s",
                                   "indicators": ["t2_ltas_signed"]} for n, t in rows[:50]],
                "broker_actions": [], "trendforce_commentary": []})
        if "STRUCTURED EVENT SIGNALS" in q:
            return json.dumps({"extractions": [{
                "news_index": 0, "adr_signals": None, "capex_signals": None,
                "competitor_signals": {"samsung_hbm4e_announcement": True}}]})
        assert "SIGNAL TO ASSESS" in q, q[:200]
        return json.dumps({"fired_status": self.status, "fired_status_evidence": ["because"]})


@pytest.fixture(autouse=True)
def _apart(monkeypatch, tmp_path):
    """Work in an empty folder, recording off, nothing real is called."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(run_recorder.ENV_DIR, raising=False)
    monkeypatch.setattr("src.analysis.signal_scoring.ingest_and_evaluate",
                        lambda **k: {"per_ticker": {}})


def daily_news_steps(ai, monkeypatch):
    """Today's four news steps in their live order; returns what the report would use."""
    for module in (llm_summarizer, news_event_extractor):
        monkeypatch.setattr(module, "Anthropic", lambda **k: ai)
    monkeypatch.setattr(signal_reasoner, "client", ai)
    run_recorder.record("start", lambda: {})    # in the live run: run_fast_tier
    kept = news_module.filter_relevant_news(
        headlines(), TRACKED_ANALYSTS, TRACKED_COMPANIES, TRACKED_BROKERS, ai, "small",
        log_dropped_path="dropped.json", tracked_concepts=TRACKED_CONCEPTS)
    events = news_event_extractor.extract_and_log_news_events("key", kept, log_dir=Path("state"))
    signals = signal_reasoner.reason_all_signals(
        digests=[], naver_data=None, finnhub_data=None, edgar_items=[], computed_metrics={},
        fast_tier_news=[{"title": n.title, "url": n.url, "source": n.source, "summary": n.summary}
                        for n in kept])
    triage = llm_summarizer.haiku_triage_news("key", kept)
    run_recorder.record("report", lambda: {     # in the live run: sonnet_analyze
        "key_news": [{"headline": kept[1].title, "url": kept[1].url}],
        "links": {"t2_ltas_signed": [{"title": kept[5].title, "url": "changed by the AI"}],
                  "t1_lead_times": None}})
    run_recorder.record("usage", lambda: {"step": "write", **run_recorder.usage_of(None)})
    return [n.to_dict() for n in kept], events, [s.to_dict() for s in signals], triage


@pytest.fixture
def recorded(monkeypatch, tmp_path):
    monkeypatch.setenv(run_recorder.ENV_DIR, str(tmp_path / "record"))
    daily_news_steps(AI(), monkeypatch)
    monkeypatch.delenv(run_recorder.ENV_DIR)
    rows = (tmp_path / "record" / run_recorder.FILE_NAME).read_text().splitlines()
    path = tmp_path / "record" / run_recorder.FILE_NAME
    path.write_text("".join(json.dumps({**json.loads(r), "at": NOW.isoformat()}) + "\n" for r in rows))
    return tmp_path / "record"


def silent(recorded, ai, days_later=0, **k):
    """The silent test for the recorded run, moved to a later day if wanted."""
    path = recorded / run_recorder.FILE_NAME
    at = (NOW + timedelta(days=days_later)).isoformat()
    path.write_text("".join(json.dumps({**json.loads(r), "at": at}) + "\n"
                            for r in path.read_text().splitlines()))
    return news_shadow.run(recorded, ai, now=NOW + timedelta(days=days_later, minutes=15),
                           sleep=lambda s: None, **k)


# ---------------------------------------------------------------- the report

def test_report_is_the_same_with_and_without_recording(monkeypatch, tmp_path):
    results, questions = [], []
    for on in (False, True):
        folder = tmp_path / str(on)
        folder.mkdir()
        monkeypatch.chdir(folder)
        if on:
            monkeypatch.setenv(run_recorder.ENV_DIR, str(tmp_path / "record"))
        ai = AI()
        results.append(daily_news_steps(ai, monkeypatch))
        questions.append(ai.asked)
    assert results[0] == results[1]
    assert questions[0] == questions[1]
    assert (tmp_path / "record" / run_recorder.FILE_NAME).stat().st_size > 10_000
    files = [sorted(p.relative_to(tmp_path / s).as_posix() for p in (tmp_path / s).rglob("*"))
             for s in ("False", "True")]
    assert files[0] == files[1]


def test_recorder_is_off_by_default(tmp_path):
    run_recorder.record("x", lambda: pytest.fail("must not even be looked at"))
    assert not list(tmp_path.iterdir())


def test_recorder_never_raises(monkeypatch, tmp_path):
    monkeypatch.setenv(run_recorder.ENV_DIR, str(tmp_path / "r"))
    run_recorder.record("fault while copying", lambda: 1 / 0)
    run_recorder.record("odd values", lambda: {"when": NOW, "text": "\ud800", "thing": object()})
    (tmp_path / "a_file").write_text("")
    monkeypatch.setenv(run_recorder.ENV_DIR, str(tmp_path / "a_file"))
    run_recorder.record("no folder", lambda: {})
    assert run_recorder.usage_of(None)["input_tokens"] == 0


# ---------------------------------------------------------------- same rules

def test_scoring_rules_are_word_for_word_todays():
    ai, item = AI(), headlines(1)[0]
    news_module.score_relevance([item], TRACKED_ANALYSTS, TRACKED_COMPANIES, TRACKED_BROKERS, ai, "m")
    today = ai.asked[0][1]["messages"][0]["content"]
    assert today.split("Headlines:\n")[0] == lean.SCORING_RULES
    new = lean.score_requests([item])[0]["params"]["messages"][0]["content"]
    assert new.startswith(lean.SCORING_RULES + "Headlines:\n1. [")


def test_first_pass_is_todays():
    rnd = random.Random(1)
    words = ["Micron", "MU", "HPE", "AWS", "colours", "bread", "weather", "Goldman Sachs", "vLLM", "x"]
    sources = ["Google News", "SEC EDGAR", "TrendForce DRAM spot price table", "Mirae Asset Securities", ""]
    items = [NewsItem(f"{' '.join(rnd.sample(words, 2))} {i}", "u", rnd.choice(sources), None,
                      rnd.choice([None, "", "about HBM", "nothing"])) for i in range(400)]
    scored = news_module.score_relevance(items, TRACKED_ANALYSTS, TRACKED_COMPANIES, TRACKED_BROKERS,
                                         AI(), "m", tracked_concepts=TRACKED_CONCEPTS)
    auto, to_score, dropped = lean.split_by_keywords(items)
    reason = {i.title: r for i, _, r in scored}
    assert {i.title for i in auto} == {t for t, r in reason.items() if "auto-kept" in r}
    assert {i.title for i in dropped} == {t for t, r in reason.items() if r == "no keyword match"}
    assert len(auto) + len(to_score) + len(dropped) == 400 and auto and to_score and dropped


def test_articles_per_signal_are_chosen_as_today():
    news = [{"title": f"{p} {i}", "url": str(i), "source": "s", "summary": ""}
            for i, p in enumerate(p for ind in INDICATORS for p in ind.trigger_patterns[:12])]
    for ind in INDICATORS:
        if ind.id == "t2_eps_revisions":
            continue
        live = signal_reasoner._gather_evidence_for_signal(ind, [], news, None, None, [], {})
        assert [n["title"] for n in live["relevant_news"]] == \
               [n["title"] for n in news_shadow.news_for_signal(ind, news)]


def test_choosing_articles_never_touches_the_saved_analyst_moves(monkeypatch):
    monkeypatch.setattr("src.analysis.signal_scoring.ingest_and_evaluate",
                        lambda **k: pytest.fail("would add to the saved state"))
    eps = next(i for i in INDICATORS if i.id == "t2_eps_revisions")
    assert news_shadow.news_for_signal(eps, []) == []


def test_signal_question_changes_only_in_the_news_block():
    ind = next(i for i in INDICATORS if i.trigger_patterns and i.id != "t2_eps_revisions")
    old = [{"title": f"{ind.trigger_patterns[0]} é 한국", "url": "u", "source": "s"}]
    build = lambda news: signal_reasoner._build_l2_inputs(
        ind, [], [{**n, "summary": ""} for n in news], None, None, [], {}, "Fired", None)[0]
    new = [{**old[0], "title": old[0]["title"] + " changed"}]
    assert news_shadow.with_news(build(old), old, old) == build(old)
    assert news_shadow.with_news(build(old), old, new) == build(new)
    assert news_shadow.with_news(build(old), old, []) == build([])
    with pytest.raises(ValueError):
        news_shadow.with_news(build(old), new, [])


# ---------------------------------------------------------------- reading answers

def test_read_scores_accepts_small_slips_and_keeps_what_is_missing():
    items = headlines(8)[:8]
    answer = "1 8\n2. 0\n[3] 10\n4: 7/10\n5 - 2 (noise)\n6 11\n77 3\n\nhello\n1 1"
    scores, missing = lean.read_scores({"score-0": answer}, items)
    assert scores == [8, 0, 10, 7, 2, lean.NO_SCORE, lean.NO_SCORE, lean.NO_SCORE]
    assert missing == 3


def test_read_sorted_adds_titles_and_links_and_ranks():
    kept = [(i, 4 + n % 5) for n, i in enumerate(headlines(119))]
    ai = AI()
    answers = {r["custom_id"]: ai.answer(r["params"], "batch").content[0].text
               for r in lean.sort_requests(kept)}
    assert len(answers) == 3
    out = lean.read_sorted(answers, kept)
    assert len(out["relevant_news"]) == 120 and len({r["index"] for r in out["relevant_news"]}) == 120
    first = out["relevant_news"][:lean.WRITER_LIMIT]
    assert min(kept[r["index"]][1] for r in first) >= max(
        kept[r["index"]][1] for r in out["relevant_news"][lean.WRITER_LIMIT:])
    assert [r["index"] for r in first] == sorted(r["index"] for r in first)
    assert all(kept[r["index"]][0].url == r["url"] for r in first)
    assert list(out["indicator_relevance"]) == ["t2_ltas_signed"]       # unknown names are dropped
    assert len(out["broker_actions"]) == 1                              # reported three times
    # The later steps can read it: same shape as today's result.
    llm_summarizer.NewsTriage(
        **{**out, "broker_actions": [llm_summarizer.BrokerAction(**b) for b in out["broker_actions"]]})


def test_a_cut_off_sort_answer_keeps_the_analyst_moves():
    kept = [(i, 5) for i in headlines(20)]
    assert list(lean.SORT_SCHEMA["properties"]) == ["broker_actions", "price_commentary", "relevant_news"]
    text = AI().answer(lean.sort_requests(kept)[0]["params"], "batch").content[0].text
    out = lean.read_sorted({"sort-0": text[:len(text) // 2]}, kept)
    assert len(out["broker_actions"]) == 1 and 0 < len(out["relevant_news"]) < 21


def test_a_summary_is_left_out_only_when_it_repeats_the_headline():
    item = headlines(1)[0]
    ask = lambda i: lean.sort_requests([(i, 5)])[0]["params"]["messages"][0]["content"]
    assert "Summary:" not in ask(item) and "Summary:" not in ask(replace(item, summary=None))
    assert "Summary: " + item.title + " and more" in ask(replace(item, summary=item.title + " and more"))


# ---------------------------------------------------------------- the silent test

def test_complete_day(recorded, tmp_path):
    (tmp_path / "state" / "prior_state.json").write_text(json.dumps({
        "saved_at_iso": NOW.isoformat(),
        "indicator_assessments": [{"id": "t2_ltas_signed", "current_status": "Fired"}]}))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    ai = AI(status="Not fired")
    result = silent(recorded, ai)
    assert result["complete"] and result["problem"] is None
    assert {how for how, _ in ai.asked} == {"half price"}
    after = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    new = {p.relative_to(tmp_path).as_posix() for p in after.keys() - before.keys()}
    assert new == {"state/news_shadow/2026-12-28.json", "state/news_shadow/2026-12-28_headlines.jsonl"}
    assert all(after[p] == before[p] for p in before if run_recorder.FILE_NAME not in p.name)

    h = result["headlines"]
    assert h["fetched"] == 131 and h["first_pass_differs"] == [] and h["without_score"] == 0
    assert h["kept_today"] == h["kept_new"] == h["kept_both"]
    assert result["used_in_report"]["headlines"] == 2 and result["used_in_report"]["lost"] == []
    # Today's scoring reason ("buyers cautious") sent articles to one signal, the new
    # note ("multi-year LTA") sends them to another: exactly these two are asked again.
    assert len(result["signals"]) == 25
    asked = {s: r for s, r in result["signals"].items() if r["asked_again"]}
    assert set(asked) == {"t1_price_cuts_no_demand", "t2_ltas_signed"}
    assert asked["t1_price_cuts_no_demand"]["news_only_today"]
    assert asked["t2_ltas_signed"]["news_only_new"]
    assert sum("SIGNAL TO ASSESS" in p["messages"][0]["content"] for _, p in ai.asked) == 2
    assert all((r["today"], r["new"]) == ("Fired", "Not fired" if s in asked else "Fired")
               for s, r in result["signals"].items())
    assert result["signals"]["t2_ltas_signed"]["in_report"] == "Fired"
    cost = result["cost_usd"]
    assert cost["today"]["signals"] == pytest.approx(25 * 0.001)        # half price
    assert cost["today"]["sort"] == pytest.approx(0.002)                # full price
    assert set(cost["new"]) == {"score", "sort", "events", "signals"}
    lines = (tmp_path / "state/news_shadow/2026-12-28_headlines.jsonl").read_text().splitlines()
    assert len(lines) == h["scored"] + 1 and set(json.loads(lines[0])) >= {"title", "today", "new"}


def test_stops_after_five_complete_days(recorded):
    for day in range(5):
        assert silent(recorded, AI(), days_later=day)["complete"]
    ai = AI()
    assert silent(recorded, ai, days_later=5) is None and ai.asked == []


def test_same_day_is_not_paid_twice(recorded):
    assert silent(recorded, AI())["complete"]
    ai = AI()
    assert silent(recorded, ai) is None and ai.asked == []


def test_repeated_questions_are_noticed_from_the_second_day(recorded):
    assert not any(s["repeat_today"] for s in silent(recorded, AI())["signals"].values())
    second = silent(recorded, AI(), days_later=1)["signals"].values()
    assert all(s["repeat_today"] and s["repeat_new"] and s["status_last_time"] == "Fired" for s in second)


@pytest.mark.parametrize("broken, steps_paid", [
    ("score", set()), ("sort", {"score", "events"}), ("t", {"score", "sort", "events"})])
def test_a_failed_batch_ends_the_day_without_full_price_calls(recorded, broken, steps_paid):
    ai = AI(fail=broken)
    result = silent(recorded, ai)
    assert not result["complete"] and "no answer for" in result["problem"]
    assert {how for how, _ in ai.asked} == {"half price"}
    assert steps_paid <= {k for k, v in result["cost_usd"]["new"].items() if v}
    assert silent(recorded, AI(), days_later=1)["complete"]     # the next day starts afresh


def test_a_broken_test_does_not_run_for_ever(recorded):
    for day in range(news_shadow.MAX_DAYS):
        assert not silent(recorded, AI(fail="score"), days_later=day)["complete"]
    assert silent(recorded, AI(), days_later=20) is None


def test_ends_on_its_last_day_even_if_nothing_was_ever_saved(recorded):
    ai = AI()
    assert silent(recorded, ai, days_later=35) is None and ai.asked == []      # 1 February
    assert silent(recorded, ai, days_later=34)["complete"]                     # 31 January


def test_cost_cap_is_checked_before_sending(recorded, monkeypatch):
    monkeypatch.setattr(news_shadow, "COST_CAP_USD", 0.03)
    ai = AI()
    result = silent(recorded, ai)
    assert "cost cap" in result["problem"]
    assert sum(result["cost_usd"]["new"].values()) < 0.03


def test_worst_case_is_above_the_real_cost():
    ai = AI()
    requests = lean.score_requests(headlines(120)) + lean.sort_requests([(i, 5) for i in headlines(120)])
    real = sum(news_shadow.cost_usd(run_recorder.usage_of(ai.answer(r["params"], "batch"))) for r in requests)
    assert real < news_shadow.worst_case_usd(requests) < 0.15


def test_no_start_when_the_report_took_too_long(recorded):
    ai = AI()
    result = news_shadow.run(recorded, ai, now=NOW + timedelta(minutes=29), sleep=lambda s: None)
    assert not result["complete"] and ai.asked == []


def test_gives_up_when_time_runs_out(recorded):
    ticks = iter(range(0, 10**9, 700))      # every look at the clock costs 700 seconds
    result = silent(recorded, AI(), clock=lambda: next(ticks))
    assert not result["complete"]


def test_a_run_that_stops_early_leaves_nothing_to_compare(monkeypatch, tmp_path, capsys):
    from src import fast_tier
    monkeypatch.setenv(run_recorder.ENV_DIR, str(tmp_path / "record"))
    monkeypatch.delenv("FORCE_RUN", raising=False)
    monkeypatch.setattr(fast_tier, "_refresh_from_origin_main", lambda: True)
    monkeypatch.setattr(fast_tier, "has_brief_been_sent_today", lambda day: True)
    assert fast_tier.run_fast_tier() == 0
    assert [r["kind"] for k in news_shadow.load_run(tmp_path / "record").values() for r in k] == ["start"]
    ai = AI()
    assert news_shadow.run(tmp_path / "record", ai) is None and ai.asked == []
    assert "Nothing to compare" in capsys.readouterr().out


def test_nothing_recorded_means_nothing_to_do(tmp_path):
    ai = AI()
    assert news_shadow.run(tmp_path / "missing", ai, now=NOW) is None and ai.asked == []


def test_main_never_fails_the_job(monkeypatch, capsys):
    assert news_shadow.main() == 0      # neither folder nor key is set
    assert "::warning" in capsys.readouterr().out


# ---------------------------------------------------------------- the workflow

def test_workflow_runs_it_last_and_harmlessly():
    text = (ROOT / ".github/workflows/fast_tier.yml").read_text()
    job = yaml.safe_load(text)["jobs"]["fast-tier"]
    names = [s.get("name", "") for s in job["steps"]]
    at = names.index("Silent test of the leaner news steps")
    step = job["steps"][at]
    assert names[at - 1].startswith("Commit state") and names[at + 1].startswith("Create issue")
    assert step["continue-on-error"] is True and "success()" in step["if"]
    assert "steps.gate.outputs.run == 'true'" in step["if"]
    assert set(step["env"]) == {"ANTHROPIC_API_KEY", "HAIKU_MODEL_OVERRIDE", "NEWS_SHADOW_DIR"}
    run = next(s for s in job["steps"] if s.get("name", "").startswith("Run fast tier"))
    assert run["env"]["NEWS_SHADOW_DIR"] == step["env"]["NEWS_SHADOW_DIR"]
    assert run["env"]["NEWS_SHADOW_DIR"].startswith("${{ runner.temp }}")
    # One minute of set-up (0.5 at most in 36 runs), the latest start and the
    # hard limit of the step together stay inside the job.
    assert news_shadow.TIME_LIMIT_S / 60 < step["timeout-minutes"]
    assert 1 + news_shadow.LATEST_START_S / 60 + step["timeout-minutes"] < job["timeout-minutes"]


def test_the_daily_report_does_not_use_the_new_steps_yet():
    for path in (ROOT / "src").rglob("*.py"):
        if path.name not in ("news_shadow.py", "lean_news.py") and path.parent.name != "weekly":
            assert "lean_news" not in path.read_text() and "import news_shadow" not in path.read_text(), path
