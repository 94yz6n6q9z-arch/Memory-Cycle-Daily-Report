"""What turns each of the 25 signals on and off again, in one line, and the names the page uses.

The names are the short labels of the daily email. The full rules stay in src/config.py and the rule
modules; tests/test_weekly_catalog.py checks the figures below against the code.

The daily report follows a 26th one, the share listing in New York. It is over, so the weekly report
leaves it out and does not touch what the daily report has saved about it.
"""
from __future__ import annotations

from typing import NamedTuple

from src.config import EPS_SCORING_THRESHOLDS, INDICATORS, SECTION_4_ONLY_INDICATORS


class Entry(NamedTuple):
    fires: str
    ends: str


CAPTIVE, RIVALS = "t1_decode_hbm_captive_ratio", "t1_competitor_dynamics"
DRAM, INSIDERS = "t1_spot_decline", "t2_insider_sales"
BOOM, PLATEAU = "t2_capex_parabolic", "t3_capex_plateau"        # the spending of the large cloud companies
# Limits of “EPS revision flip”: points of analyst cuts in 30 and in 7 days, percent of a single target cut.
CUTS_ON = -EPS_SCORING_THRESHOLDS["rolling_30d_fire_threshold"]
CUTS_EARLY = -EPS_SCORING_THRESHOLDS["rolling_7d_early_warning"]
ONE_CUT = -next(i for i in INDICATORS if i.id == "t2_eps_revisions").trigger_numeric[
    "single_broker_target_cut_pct"]["trigger_below"]

CATALOG = {
    "t1_spot_decline": Entry(
        "A red field of the matrix, for example spot 20% below its 12-week high, or contract growth under 10%",
        "Spot back near its high while contract growth stays above 20%"),
    "t1_lead_times": Entry(
        "LPDDR5X lead time under 26 weeks, or free HBM delivery slots",
        "Lead times longer again"),
    "t1_price_cuts_no_demand": Entry(
        "TrendForce or press: DDR5 price cuts no longer bring buyers",
        "TrendForce or a peer reports that price cuts are reviving purchases"),
    "t1_oem_inventory": Entry(
        "Suppliers under 3 weeks and buyers above 7 weeks, both confirmed",
        "Buyers under 5 weeks, or suppliers above 5 weeks"),
    "t1_efficiency_shock": Entry(
        "An official method that at least halves the memory needed",
        "Stays on: a published method cannot be taken back"),
    "t1_demand_destruction": Entry(
        "IDC sees PC shipments at −5% or worse, or phone shipments falling",
        "IDC, Counterpoint or Gartner raise their forecasts"),
    "t2_eps_revisions": Entry(
        "Analyst cuts of one stock add up to more than 15 points in 30 days",
        "Cuts under 15 points again, and no single cut of more than 10%"),
    "t2_capex_parabolic": Entry(
        "Memory makers and large cloud companies spend at record speed",
        "Stays on: the boom has happened. Its end shows in Tier 3 and Tier 4"),
    "t2_ltas_signed": Entry(
        "Buyers lock in memory for three years or more",
        "A long contract is cancelled, or sold-out capacity becomes free"),
    "t2_insider_sales": Entry(
        "Top managers sell shares worth more than $1M",
        "12 months without a new sale"),
    "t2_pe_compressed": Entry(
        "P/E on next year's profit under 5 (SK Hynix), 6 (Samsung) or 8 (Micron)",
        "All three back above their line"),
    "t2_hyperscaler_capex_revenue": Entry(
        "Microsoft, Alphabet, Amazon and Meta spend more than 50% of operating cash flow",
        "Average of the last two quarters under 40%"),
    "t2_spot_contract_spread": Entry(
        "Spot falls under the contract price for a memory type",
        "Spot back above the contract price"),
    "t3_contract_decline": Entry(
        "First monthly fall of the server DDR5 contract price, or a lower HBM contract",
        "Contract prices rise again"),
    "t3_supplier_inventory_rebuild": Entry(
        "SK Hynix, Micron or Samsung hold more than 4 weeks of stock",
        "Stocks back under 4 weeks"),
    "t3_relative_strength": Entry(
        "SK Hynix or Micron more than 10 points behind over both 5 and 20 days",
        "5-day gap smaller than 5 points for five sessions in a row"),
    "t3_capex_plateau": Entry(
        "Three of the four large cloud companies hold or cut their own guidance",
        "None of the four holds or cuts"),
    "t3_wfe_orders_crack": Entry(
        "ASML or Applied Materials orders down 10% in a quarter",
        "Orders grow again"),
    "t3_eps_miss_guidance": Entry(
        "SK Hynix or Micron beat estimates by less than 10%, or miss, with the outlook unchanged",
        "A new quarter that beats estimates by 30% or more"),
    "t4_yoy_asp_negative": Entry(
        "TrendForce or a memory maker reports lower prices than a year ago",
        "Prices above last year again"),
    "t4_guidance_cuts": Entry(
        "Micron, SK Hynix or Samsung lower their outlook or warn on profit",
        "Outlook raised again"),
    "t4_capex_slashed": Entry(
        "Samsung, SK Hynix or Micron cut spending by more than 20% or idle a fab",
        "The paused project restarts, or spending plans rise"),
    "t4_layoffs": Entry(
        "Job cuts or idle lines in memory operations",
        "Lines and jobs restored"),
    "t1_decode_hbm_captive_ratio": Entry(
        "The score turns: more memory per token means more HBM, fewer gigabytes mean less",
        "—"),
    "t1_competitor_dynamics": Entry(
        "Rivals would cost SK Hynix 20% of its profit, or one of the four parts fires",
        "All four parts calm and less than 10% of profit at risk"),
}

TIER = {i.id: i.tier for i in INDICATORS if i.id in CATALOG}
LABEL = {i.id: i.short_label for i in INDICATORS if i.id in CATALOG}
WATCH_ONLY = SECTION_4_ONLY_INDICATORS & CATALOG.keys()         # shown in section 4, never counted
# Rows stand as in the daily email: by id, the two that are only watched last.
ORDER = sorted(CATALOG.keys() - WATCH_ONLY) + [CAPTIVE, RIVALS]
DEEP = (DRAM, CAPTIVE, RIVALS)          # with a card of their own in section 4
