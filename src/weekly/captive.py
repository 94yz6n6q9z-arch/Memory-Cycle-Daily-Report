"""The HBM captive ratio and the half-yearly research behind it.

The rule is src/analysis/dhcr.py, as in the daily report, with one repair (`_only_yearly_sales`).

Two jobs of their own ask twice a year how long the requests to AI are, who sends them, and how much memory the
most efficient large model needs. Every weekly report shows what they found, until the next research replaces it.
"""
from __future__ import annotations

import json
import logging
import re
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator, Optional

from src.analysis import dhcr
from src.analysis.dhcr_accelerator_aggregator import aggregate_accelerator_extractions
from src.analysis.dhcr_arch_aggregator import aggregate_arch_extractions
from src.analysis.dhcr_revenue_aggregator import aggregate_revenue_extractions
from src.data.prices import compute_hbm_price_trend
from src.state import save_dhcr_state
from src.weekly.layout import tokens
from src.weekly.model import Captive, Research, Use

logger = logging.getLogger(__name__)

LENGTHS = Path("state/context_length_state.json")
MODELS = Path("state/inference_arch_state.json")
MONTHS = (4, 10)            # the research starts on the first day of these
CLOUDS = ("microsoft_azure_ai", "aws_ai_services", "google_cloud_ai", "oracle_ai_infra")
USES = {"consumer_chat": "Consumer chat", "coding_agents": "Coding agents",
        "enterprise_vertical_agents": "Company agents", "developer_raw_api": "Developers (API)",
        "other_creative_rag": "Other"}
OTHERS = re.compile(r"(.+?): estimated (\S+) AI compute share")     # chips that work without HBM


def judge(mobile: Optional[str], before: Optional[int], day: date) -> tuple[dict, Captive]:
    """The ratio on `day`, saved for both reports. `mobile`: direction of the LPDDR contract prices."""
    for aggregate in (aggregate_arch_extractions, aggregate_accelerator_extractions, aggregate_revenue_extractions):
        aggregate()
    with _only_yearly_sales() as quarters:
        now = asdict(dhcr.compute_dhcr_snapshot(
            as_of_date=day, extraction_log_signals=[], lpddr_contract_direction=mobile,
            hbm_price_trend=compute_hbm_price_trend(lookback_days=90)))
    save_dhcr_state(now)
    return now, facts(now, before, day, max((q for q in quarters if _over(q, day)), default=""))


def facts(now: dict, before: Optional[int], day: date, quarter: str = "") -> Captive:
    """`now` is the state of the ratio as both reports save it. There the cells are counted from 0."""
    market, needed = (tuple(n + 1 for n in now[f"{kind}_cell"]) for kind in ("market_deployed", "workload_implied"))
    return Captive(
        score=now["position_score"], before=before, cell=market, needed=needed,
        memory=now["frontier_kv_gb_per_1m_tokens"], model=now["frontier_model_name"],
        context=now["operative_context_tokens"], sales=now["enterprise_ai_run_rate_usd_b"],
        growth=now["enterprise_ai_yoy_growth_pct"], quarter=quarter,
        others=[m.groups() for m in map(OTHERS.match, now["substitution_risk_notes"]) if m],
        trend=now["sanity_signal_hbm_price_trend"], ahead=ahead(needed[0] - 1, needed[1] - 1),
        research=research(day, needed[0] - 1))


def ahead(row: int, column: int) -> str:
    """The two ways out of the field that AI needs: longer requests, and models that need less memory."""
    out = []
    if column + 1 < len(dhcr.CONTEXT_BANDS):
        out.append(f"requests of {tokens(dhcr.CONTEXT_BANDS[column]['max_tok'])} tokens on average would lift the score "
                   f"to {_score(row, column + 1)}")
    if row:
        out.append(f"a model that needs less than {dhcr.KV_BANDS[row]['min_gb']:g} GB would take it to "
                   f"{_score(row - 1, column)}")
    text = "; ".join(out)
    return f"{text[:1].upper()}{text[1:]}"


def _score(row: int, column: int) -> int:
    """Of what the market buys if AI needs this field, both counted from 0."""
    return dhcr.compute_position_score(*dhcr.compute_market_deployed_cell(row, column))


# ------------------------------------------------------ AI sales of the clouds

@contextmanager
def _only_yearly_sales() -> Iterator[list[str]]:
    """The shared rule takes the newest quarter of a company, also one that came without a yearly figure. Then it
    counts nothing for that company: Google since 30 June 2026, Microsoft as well from 31 December. Here such a
    quarter does not replace an older one. Gives back the quarters with a figure.
    """
    load, quarters = dhcr.load_dhcr_data, []

    def loaded(**where):
        data = load(**where)
        for company in CLOUDS:
            known = [e for e in data["rev"].get(company) or [] if e.get("revenue_usd_b_annualized")]
            data["rev"][company] = known
            quarters.extend(e["quarter"] for e in known)
        return data
    dhcr.load_dhcr_data = loaded
    try:
        yield quarters
    finally:
        dhcr.load_dhcr_data = load


def _over(quarter: str, day: date) -> bool:
    """The rule reads a quarter from its last day on."""
    year, n = map(int, quarter.split("-Q"))
    return date(year + n // 4, n % 4 * 3 + 1, 1) <= day + timedelta(days=1)


# ----------------------------------------------------------- half-yearly research

def research(day: date, row: int) -> Optional[Research]:
    """The last research up to `day` and what stood before it. `row`: the band of memory that AI needs, from 0.

    None if a file is missing or has another form. The score does not depend on this.
    """
    try:
        return _research(day, row)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        logger.warning(f"half-yearly research not readable: {type(error).__name__}: {error}")
        return None


def _research(day: date, row: int) -> Research:
    lengths = json.loads(LENGTHS.read_text(encoding="utf-8"))
    models = json.loads(MODELS.read_text(encoding="utf-8"))["llm_worker_frontier"]["history"]

    def newest(history: list[dict], value: str) -> dict:
        """An answer that was not accepted has no value."""
        return [h for h in history if h.get(value) and h["date"] <= day.isoformat()][-1]
    shares = newest(lengths["volume_shares"]["history"], "shares")
    found = {key: newest(use["history"], "value") for key, use in lengths["typical_context_tokens"].items()}
    model = newest(models, "committed_kv_gb_per_1m")
    last = max(h["date"] for h in (shares, model, *found.values()))

    def before(entry: dict, now, old):
        """A part that the last research left as it was has not changed."""
        return now if entry["date"] < last or old is None else old

    was = shares.get("previous_shares") or {}
    uses = [Use(name=USES.get(key, key.replace("_", " ")), share=share, share_before=before(shares, share, was.get(key)),
                length=found[key]["value"],
                length_before=before(found[key], found[key]["value"], found[key].get("previous_value")),
                found=round(found[key]["candidate"]) if found[key].get("binding_rule") == "floor" else None)
            for key, share in shares["shares"].items()]
    older = next((m for m in reversed(models) if m["date"] < last), model)
    as_found = _average((u.share, u.found or u.length) for u in uses)
    return Research(
        day=date.fromisoformat(last), next=next_research(day), uses=uses,
        average=_average((u.share, u.length) for u in uses),
        average_before=_average((u.share_before, u.length_before) for u in uses),
        average_found=as_found,
        score_found=_score(row, dhcr.classify_context_band(as_found)["index"]),
        memory=model["committed_kv_gb_per_1m"], memory_before=older["committed_kv_gb_per_1m"],
        model=model["frontier_model"], model_before=older["frontier_model"])


def _average(parts) -> int:
    """Length of an average request, each use by its share."""
    return int(sum(share * length for share, length in parts) / 100)


def next_research(day: date) -> date:
    return min(d for year in (day.year, day.year + 1) for d in (date(year, m, 1) for m in MONTHS) if d > day)
