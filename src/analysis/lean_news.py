"""v3.47.2 — leaner news steps: same model, same rules, shorter answers, half price.

Each step comes as requests for the half-price batch service plus a function
that reads the answers. Nothing here writes files or calls the AI.

  score   50 headlines per question instead of 10. The answer is one line per
          headline, "number score", without a written reason.
  sort    every kept headline, 50 per question. The answer names a headline by
          its number; the program adds title, link and source. Analyst moves
          and price comments come first, so a cut-off answer cannot lose them.
  events  same question and answer format as news_event_extractor.

The daily report does not use this module yet. src/news_shadow.py runs it
silently next to today's steps and lists every difference. The weekly report
(src/weekly/stories.py) is built on it.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any, Optional

import json_repair

from src.analysis.news_event_extractor import (
    MAX_ITEMS as EVENT_GROUP,
    MAX_TOKENS as EVENT_MAX_TOKENS,
    NEWS_EVENT_SCHEMA,
    _build_prompt as build_event_question,
    _entries_from_extractions as event_entries,
)
from src.config import (
    HAIKU_MODEL,
    INDICATORS,
    LLM_TEMPERATURE,
    TRACKED_ANALYSTS,
    TRACKED_BROKERS,
    TRACKED_COMPANIES,
    TRACKED_CONCEPTS,
)

GROUP = 50          # headlines per question
KEEP_FROM = 3       # same cut-off as filter_relevant_news
NO_SCORE = 5        # a headline without a readable score is kept, as today
WRITER_LIMIT = 50   # the writing step reads the first 50 news items


def _groups(items: list, size: int = GROUP) -> list[tuple[int, list]]:
    """(number of the first item, items) per group."""
    return [(i, items[i:i + size]) for i in range(0, len(items), size)]


def _request(custom_id: str, question: str, max_tokens: int,
             temperature: float, schema: Optional[dict] = None) -> dict:
    params: dict[str, Any] = {
        "model": HAIKU_MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": question}],
    }
    if schema is not None:
        params["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    return {"custom_id": custom_id, "params": params}


# ============================================================
# Score
# ============================================================

# Word for word the rules in news.score_relevance; a test compares the two.
SCORING_RULES = (
    "You are a relevance filter for a daily memory semiconductor investment brief.\n"
    "Score each headline 0-10 for relevance to the memory cycle: SK Hynix / Micron / "
    "Samsung memory cycle, analyst upgrades/downgrades, DRAM/HBM/NAND pricing, chip "
    "designer (NVIDIA/AMD/Intel/Broadcom/Cerebras) earnings on memory demand, hyperscaler "
    "+ AI lab capex commitments, supply/demand signals, AND architectural shifts that "
    "affect HBM captive ratio (inference efficiency techniques, memory disaggregation, "
    "custom silicon memory architecture, LPDDR datacenter adoption).\n\n"
    "RELEVANCE TIERS — apply by which company/companies the headline is primarily about. "
    "v3.39.7.8: four value-chain tiers (memory makers → chip designers → hyperscalers/AI "
    "labs → ecosystem). Tier B is the CONCURRENT HBM demand signal (chip designers tell "
    "us what they ARE buying today). Tier C is the LEADING capex commitment signal (6-12 "
    "months ahead of memory cycle peak). Both peak at 8-9 but for different reasons.\n\n"
    "  TIER A — Pure memory + competitive rivals (SK Hynix, Micron, Samsung Electronics, "
    "CXMT, ChangXin):\n"
    "    9-10: analyst action (upgrade/downgrade/PT change/EPS revision) on these names; "
    "TrendForce or DigiTimes supply/pricing print; Korean labor news affecting Samsung "
    "or SK Hynix production (strike, wage deal, union action); insider sales filings; "
    "earnings or guidance release on these names; CXMT/ChangXin capacity-expansion or "
    "production-milestone news (Indicator 6A direct input)\n"
    "    7-8: thematic analyst notes on the HBM/DRAM/NAND cycle that name these "
    "companies; Korean macro news with direct read-through to memory production\n\n"
    "  TIER B — Chip designers / first-layer bill-payers (NVIDIA, AMD, Intel, Broadcom, "
    "Cerebras). These BUY memory chips and integrate them into GPUs/CPUs/AI accelerators. "
    "From the memory makers' perspective these are the direct customers:\n"
    "    8-9: earnings + HBM/data-center backlog commentary; GPU+HBM supply agreements "
    "with named volume; NVIDIA quarterly print + Jensen forward commentary; AMD MI400 "
    "production ramp news; Intel Gaudi unit-shipment commentary; Broadcom AI segment "
    "+ custom-silicon-for-Google-Meta-commentary; Cerebras WSE-3 deployment news "
    "(HBM-substitution signal — v3.4 captive-ratio indicator input)\n"
    "    6-7: general product launches / strategic commentary without quantified memory "
    "demand impact; gaming/auto NVIDIA news that explicitly mentions AI tie-in\n\n"
    "  TIER C — Hyperscalers + AI labs / second-layer bill-payers (Microsoft/Azure, "
    "Alphabet/Google, Amazon/AWS, Meta, OpenAI, Anthropic). They buy finished AI systems "
    "FROM the chip designers; their capex flows downhill: Microsoft commits $80B → flows "
    "to NVIDIA → flows to SK Hynix HBM. This is the LEADING signal — capex commitments "
    "lead memory cycle peaks by 6-12 months:\n"
    "    8-9: capex commitments (any hyperscaler upping AI capex guidance); multi-billion "
    "AI infrastructure deals; hyperscaler earnings with explicit memory/HBM commentary "
    "or chip-supply commentary; AI lab funding rounds at $5B+ scale (drives compute "
    "demand); OpenAI/Anthropic capacity build-out announcements; in-house ASIC + custom "
    "silicon production news (TPU v7, Trainium 2, MTIA v3, Maia)\n"
    "    6-7: hyperscaler earnings without memory or chip-supply specifics; model "
    "release news; lab partnership announcements without infrastructure detail\n\n"
    "  TIER D — Ecosystem (ASML, Applied Materials, TSMC, Oracle, Dell, HPE):\n"
    "    6-7: equipment WFE earnings + memory mix commentary; TSMC CoWoS capacity "
    "commentary (HBM packaging bottleneck); Dell/HPE channel inventory commentary "
    "(t3_supplier_inventory_rebuild direct input); ASML lithography backlog with memory "
    "mix detail\n"
    "    4-5: general equipment news naming these companies without memory-specific "
    "implication; Oracle cloud commentary without memory implication\n\n"
    "  ARCHITECTURAL SHIFTS — regardless of company named:\n"
    "    8-10: first-of-kind production deployment (first hyperscaler CXL 3.0 "
    "production; Samsung HBM4 qualification at NVIDIA; NVIDIA Vera Rubin HBM/HBF "
    "confirmation; MTIA/Trainium memory architecture detail leaks)\n"
    "    6-7: research papers + framework releases (vLLM/SGLang/TensorRT-LLM adopting "
    "new efficiency technique); inference efficiency breakthroughs (major quantization/"
    "MoE/speculative-decoding advance); LPDDR datacenter design wins\n\n"
    "  ADJACENT / NOT RELEVANT:\n"
    "    4-5: Korean tech policy not naming memory makers; broader AI capex with no "
    "memory implication; incremental research papers\n"
    "    0-3: general tech news, unrelated companies, gaming/auto/automotive-only "
    "NVIDIA news without AI tie-in, noise\n\n"
)

_SCORE_LINE = re.compile(r"\W*(\d{1,3})\W+(\d{1,2})(?![\d.,])")


def split_by_keywords(items: list, more_words: tuple[str, ...] = ()) -> tuple[list, list, list]:
    """First pass, free of charge, same rules as news.score_relevance.

    `more_words` (lower case) also lets a headline through to the scoring.
    Returns (kept without a score, to be scored, dropped).
    """
    words = [w.lower() for tracked in (TRACKED_ANALYSTS, TRACKED_BROKERS,
                                       TRACKED_COMPANIES, TRACKED_CONCEPTS)
             for w in tracked] + list(more_words)
    kept, to_score, dropped = [], [], []
    for item in items:
        source = item.source.lower()
        text = f" {item.title} {item.summary or ''} ".lower()
        if ("edgar" in source or "sec" in source
                or ("trendforce dram spot" in source and "price table" in source)):
            kept.append(item)
        elif any(w in text for w in words):
            to_score.append(item)
        else:
            dropped.append(item)
    return kept, to_score, dropped


def score_requests(to_score: list) -> list[dict]:
    requests = []
    for first, group in _groups(to_score):
        lines = "\n".join(f"{i}. [{n.source}] {n.title}" for i, n in enumerate(group, 1))
        question = (
            f"{SCORING_RULES}Headlines:\n{lines}\n\n"
            f"Respond with ONLY {len(group)} lines, one per headline, in order: "
            "the headline number, a space, the score. No reasons, no other text. "
            "Example:\n1 8\n2 0"
        )
        # Temperature 0: the same headline should get the same score every time.
        requests.append(_request(f"score-{first}", question, 1000, 0.0))
    return requests


def read_scores(answers: dict[str, str], to_score: list) -> tuple[list[int], int]:
    """Score per headline, and how many came back without a readable score."""
    scores: list[int] = []
    missing = 0
    for first, group in _groups(to_score):
        found: dict[int, int] = {}
        for line in answers[f"score-{first}"].splitlines():
            m = _SCORE_LINE.match(line)
            if m and 1 <= int(m[1]) <= len(group) and int(m[2]) <= 10:
                found.setdefault(int(m[1]), int(m[2]))
        missing += len(group) - len(found)
        scores += [found.get(i, NO_SCORE) for i in range(1, len(group) + 1)]
    return scores, missing


# ============================================================
# Sort
# ============================================================

def _rows(**fields: dict) -> dict:
    return {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "properties": {"n": {"type": "integer"}, **fields},
        "required": ["n", *fields]}}


_TEXT = {"type": "string"}
SORT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "broker_actions": _rows(ticker=_TEXT, broker=_TEXT, action=_TEXT, detail=_TEXT),
        "price_commentary": _rows(product=_TEXT, price_level=_TEXT, move=_TEXT, language=_TEXT),
        "relevant_news": _rows(note=_TEXT, indicators={"type": "array", "items": _TEXT}),
    },
    "required": ["broker_actions", "price_commentary", "relevant_news"],
}

SORT_RULES = """You are pre-processing a news feed for a memory semiconductor cycle tracker. Extract structured information from these news items so a senior analyst can quickly synthesize the cycle status.

INDICATORS THE ANALYST CARES ABOUT (be specific about which apply):
{indicators}

YOUR TASKS:
1. Broker actions: Extract any analyst broker actions (upgrades, downgrades, target price changes, estimate revisions). Action types: "upgrade", "downgrade", "target_raised", "target_cut", "estimate_raised", "estimate_cut". `detail` is the figure, for example "$545 -> $740".
2. TrendForce / price commentary: Extract any DRAM, NAND, HBM, or memory pricing commentary. Pull out specific price levels, percentage moves, and demand language ("buyers cautious", "price cuts not stimulating demand", etc).
3. Relevant news: Identify the news items relevant to memory/semiconductor cycle (SK Hynix, Micron, Samsung, ASML, AMAT, NVIDIA, Broadcom, TSMC, hyperscaler CapEx, DRAM/NAND/HBM prices, AI inference efficiency). Discard everything else.
4. Indicator mapping: tag EVERY relevant news item via its `indicators` array with the indicator IDs it informs (use the exact IDs from the list above; empty array if none apply).

ANSWER:
- `n` is always the number in square brackets of the news item. Never repeat its title, source or link; the program adds them.
- `note` is a 1-line takeaway of at most 25 words. It says only what the headline and its summary say: a bank that cuts its estimates for a company is not the company, and a town that loses money is not the company that pays taxes there. What they leave open, such as what an amount is for, the note leaves open too.
- Use an empty string where the item does not state a field.

Be aggressive about filtering. If an item is not directly about memory/semi cycle, discard it.

NEWS ITEMS TO TRIAGE:
"""


def _squash(text: str) -> str:
    return re.sub(r"\W+", "", text).lower()


def _own_summary(item: Any) -> str:
    """The feed's summary, unless it only repeats the headline."""
    summary = (item.summary or "").strip()[:300]
    return "" if _squash(summary) in _squash(item.title + item.source) else summary


def sort_requests(kept: list[tuple[Any, int]]) -> list[dict]:
    """`kept` holds (item, score); an item's number is its place in that list."""
    rules = SORT_RULES.format(indicators="\n".join(
        f"- [{ind.id}] T{ind.tier}: {ind.name} (looks for: {ind.what_to_look_for[:100]})"
        for ind in INDICATORS))
    requests = []
    for first, group in _groups(kept):
        lines = []
        for n, (item, score) in enumerate(group, first):
            published = str(item.published or "?")[:16].replace("T", " ")
            lines.append(f"[{n}] ({item.source} | {published} | relevance {score}/10) {item.title}")
            if _own_summary(item):
                lines.append(f"     Summary: {_own_summary(item)}")
        requests.append(_request(f"sort-{first}", rules + "\n".join(lines), 8000,
                                 LLM_TEMPERATURE, SORT_SCHEMA))
    return requests


def _read_json(text: str) -> dict:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:    # only possible when the answer was cut off
        data = json_repair.loads(text)
    if not isinstance(data, dict):
        raise ValueError("answer is not a JSON object")
    return data


def read_sorted(answers: dict[str, str], kept: list[tuple[Any, int]],
                limit: int = WRITER_LIMIT) -> dict:
    """All groups in the shape of llm_summarizer.NewsTriage, the best `limit` items first."""
    known = {ind.id for ind in INDICATORS}
    news: dict[int, dict] = {}
    broker_actions, prices = [], []
    seen = set()

    def rows(data: dict, name: str, numbers: range) -> list[dict]:
        return [r for r in data.get(name) or []
                if isinstance(r, dict) and isinstance(r.get("n"), int) and r["n"] in numbers]

    for first, group in _groups(kept):
        data = _read_json(answers[f"sort-{first}"])
        numbers = range(first, first + len(group))
        for r in rows(data, "relevant_news", numbers):
            item = kept[r["n"]][0]
            news.setdefault(r["n"], {
                "index": r["n"], "title": item.title, "url": item.url, "source": item.source,
                "summary": str(r.get("note") or ""),
                "indicators": [i for i in r.get("indicators") or [] if i in known]})
        for name, out, fields in (
                ("broker_actions", broker_actions, ("ticker", "broker", "action", "detail")),
                ("price_commentary", prices, ("product", "price_level", "move", "language"))):
            for r in rows(data, name, numbers):
                row = {f: str(r.get(f) or "") for f in fields}
                key = (name, *(_squash(v) for v in row.values()))
                if key not in seen:     # the same move is often reported by several outlets
                    seen.add(key)
                    out.append({**row, "source_url": kept[r["n"]][0].url})

    best = set(sorted(news, key=lambda n: (-kept[n][1], n))[:limit])
    order = sorted(best) + sorted(set(news) - best)
    relevance: dict[str, list[int]] = {}
    for n in order:
        for ind in news[n]["indicators"]:
            relevance.setdefault(ind, []).append(n)
    return {"relevant_news": [news[n] for n in order], "broker_actions": broker_actions,
            "trendforce_commentary": prices, "indicator_relevance": relevance}


# ============================================================
# Events
# ============================================================

def event_requests(items: list) -> list[dict]:
    requests = []
    for first, group in _groups(items, EVENT_GROUP):
        question = build_event_question([replace(i, summary=_own_summary(i)) for i in group])
        requests.append(_request(f"events-{first}", question, EVENT_MAX_TOKENS,
                                 LLM_TEMPERATURE, NEWS_EVENT_SCHEMA))
    return requests


def read_events(answers: dict[str, str], items: list, now_iso: str) -> list[dict]:
    """Extraction-log entries, as news_event_extractor writes them."""
    return [entry for first, group in _groups(items, EVENT_GROUP)
            for entry in event_entries(_read_json(answers[f"events-{first}"]), group, now_iso)]


# ============================================================
# Hand-over to the signal step
# ============================================================

def news_for_signals(kept: list[tuple[Any, int]], sorted_news: dict) -> list[dict]:
    """Every kept headline, with the note from the sort step where it wrote one."""
    notes = {r["index"]: f": {r['summary']}" for r in sorted_news["relevant_news"]}
    return [{"title": item.title, "url": item.url, "source": item.source,
             "summary": f"[Relevance {score}/10{notes.get(n, '')}] {item.summary or ''}"}
            for n, (item, score) in enumerate(kept)]
