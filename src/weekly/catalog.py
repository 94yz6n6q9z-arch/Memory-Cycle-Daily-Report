"""Short names and one-line rules of the 26 signals, as the weekly page shows them.

The full rules stay in src/config.py and the rule modules. These lines only say
what turns a signal on and what turns it off again. tests/test_weekly_catalog.py
checks the figures against the code.
"""
from __future__ import annotations

from typing import NamedTuple

from src.config import INDICATORS, SECTION_4_ONLY_INDICATORS, TOP_5_INDICATORS


class Entry(NamedTuple):
    name: str
    fires: str
    ends: str
    more: str = ""      # what else the reader needs to know, such as what fires each part of a signal

    @property
    def short(self) -> str:
        """The name without the part in brackets, for tight places."""
        return self.name.partition(" (")[0]

    @property
    def rule(self) -> str:
        """What switches the signal on and off, in sentences."""
        if self.ends == "—":        # it only shows a direction
            return f"{self.fires}. {self.more}."
        ends = self.ends if self.ends.startswith("Stays on") else f"Off when: {self.ends}"
        return ". ".join(x for x in (f"Fires when: {self.fires}", ends, self.more) if x) + "."


CAPTIVE, RIVALS, LISTING = "t1_decode_hbm_captive_ratio", "t1_competitor_dynamics", "t1_us_adr_event"
PLATEAU = "t3_capex_plateau"

CATALOG = {
    "t1_spot_decline": Entry(
        "DRAM price (spot and contract)",
        "A red field of the matrix, for example spot 20% below its 12-week high, or contract growth under 10%",
        "Spot back near its high while contract growth stays above 20%"),
    "t1_lead_times": Entry(
        "Lead times shrinking",
        "LPDDR5X lead time under 26 weeks, or free HBM delivery slots",
        "Lead times longer again"),
    "t1_price_cuts_no_demand": Entry(
        "Price cuts without new demand",
        "TrendForce or press: DDR5 price cuts no longer bring buyers",
        "TrendForce or a peer reports that price cuts are reviving purchases"),
    "t1_oem_inventory": Entry(
        "Device makers' stocks high, suppliers' low",
        "Suppliers under 3 weeks and buyers above 7 weeks, both confirmed",
        "Buyers under 5 weeks, or suppliers above 5 weeks"),
    "t1_efficiency_shock": Entry(
        "AI needing less memory",
        "An official method that at least halves the memory needed",
        "Stays on: a published method cannot be taken back"),
    "t1_demand_destruction": Entry(
        "PC, phone and server demand cuts",
        "IDC sees PC shipments at −5% or worse, or phone shipments falling",
        "IDC, Counterpoint or Gartner raise their forecasts"),
    "t2_eps_revisions": Entry(
        "Profit estimates cut (EPS revisions)",
        "Analyst cuts of one stock add up to more than 15 points in 30 days",
        "Cuts under 15 points again, and no single cut of more than 10%"),
    "t2_capex_parabolic": Entry(
        "Spending boom (CapEx)",
        "Memory makers and large cloud companies spend at record speed",
        "Stays on: the boom has happened. Its end shows in Tier 3 and Tier 4"),
    "t2_ltas_signed": Entry(
        "Rush into long contracts",
        "Buyers lock in memory for three years or more",
        "A long contract is cancelled, or sold-out capacity becomes free"),
    "t2_insider_sales": Entry(
        "Insider sales at memory makers",
        "Top managers sell shares worth more than $1M",
        "12 months without a new sale"),
    "t2_pe_compressed": Entry(
        "Very low P/E on peak profits",
        "P/E on next year's profit under 5 (SK Hynix), 6 (Samsung) or 8 (Micron)",
        "All three back above their line"),
    "t2_hyperscaler_capex_revenue": Entry(
        "Cloud spending vs cash flow",
        "Microsoft, Alphabet, Amazon and Meta spend more than 50% of operating cash flow",
        "Average of the last two quarters under 40%"),
    "t2_spot_contract_spread": Entry(
        "Spot price below contract price",
        "Spot falls under the contract price for a memory type",
        "Spot back above the contract price"),
    "t3_contract_decline": Entry(
        "Contract prices falling",
        "First monthly fall of the server DDR5 contract price, or a lower HBM contract",
        "Contract prices rise again"),
    "t3_supplier_inventory_rebuild": Entry(
        "Memory makers' stocks rebuilding",
        "SK Hynix, Micron or Samsung hold more than 4 weeks of stock",
        "Stocks back under 4 weeks"),
    "t3_relative_strength": Entry(
        "Weaker than the S&P 500",
        "SK Hynix or Micron more than 10 points behind over both 5 and 20 days",
        "5-day gap smaller than 5 points for five sessions in a row"),
    "t3_capex_plateau": Entry(
        "Cloud spending levelling off",
        "Three of the four large cloud companies hold or cut their own guidance",
        "None of the four holds or cuts"),
    "t3_wfe_orders_crack": Entry(
        "Chip equipment orders falling",
        "ASML or Applied Materials orders down 10% in a quarter",
        "Orders grow again"),
    "t3_eps_miss_guidance": Entry(
        "Profit miss, outlook kept",
        "SK Hynix or Micron beat estimates by less than 10%, or miss, with the outlook unchanged",
        "A new quarter that beats estimates by 30% or more"),
    "t4_yoy_asp_negative": Entry(
        "Memory prices below last year",
        "TrendForce or a memory maker reports lower prices than a year ago",
        "Prices above last year again"),
    "t4_guidance_cuts": Entry(
        "Memory maker cuts its outlook",
        "Micron, SK Hynix or Samsung lower their outlook or warn on profit",
        "Outlook raised again"),
    "t4_capex_slashed": Entry(
        "Memory maker cuts spending",
        "Samsung, SK Hynix or Micron cut spending by more than 20% or idle a fab",
        "The paused project restarts, or spending plans rise"),
    "t4_layoffs": Entry(
        "Layoffs or idle memory fabs",
        "Job cuts or idle lines in memory operations",
        "Lines and jobs restored"),
    "t1_decode_hbm_captive_ratio": Entry(
        "HBM demand vs efficiency gains",
        "Memory for 1M tokens (R1 to R5) against the length of context (C1 to C5)",
        "—",
        "The score runs from 0 to 100; a higher one means more HBM and a stronger moat for SK Hynix. The direction "
        "matters more than the level"),
    "t1_competitor_dynamics": Entry(
        "Competitors (CXMT, Samsung, Micron, HBF)",
        "Rivals would cost SK Hynix 20% of its profit, or one of the four parts fires",
        "All four parts calm and less than 10% of profit at risk",
        "7A fires when a large PC maker puts CXMT's DDR5 into mainstream models (DDR4 is ignored), 7B when Samsung "
        "gets more than half of NVIDIA's HBM4, 7C when Micron reaches 30% of all HBM, 7D when HBF replaces HBM in "
        "two products"),
    "t1_us_adr_event": Entry(
        "SK Hynix US share listing",
        "A weak offering, or a listing that lands at the peak of the cycle",
        "No Tier 3 signal and at most two Tier 2 signals are fired",
        "8A is partially fired once the filing is in and fires if it is called off, 8B fires when demand is weak, "
        "8C at a discount above 5%, 8D at $25M of insider sales"),
}

TIER = {i.id: i.tier for i in INDICATORS}
TIER_NAMES = {
    1: "Early warnings, 3–6 months ahead",
    2: "Late boom, 2–4 months ahead",
    3: "Peak forming now",
    4: "Downturn confirmed",
}
WATCH_ONLY = SECTION_4_ONLY_INDICATORS
# Rows and cards stand as in the daily email: by id, the three that are only watched last.
ORDER = sorted(i.id for i in INDICATORS if i.id not in WATCH_ONLY) + [CAPTIVE, RIVALS, LISTING]

# As in the daily email: the names it prints, its short labels, and the eight
# deep dives in their fixed order. NAME is for the middle of a sentence, without
# the remark that follows some of the names.
TITLE = {i.id: i.name for i in INDICATORS} | {
    CAPTIVE: "Decode HBM Captive Ratio (DHCR)",
    RIVALS: "Competitor dynamics"}
NAME = {i: title.partition(" — ")[0] for i, title in TITLE.items()}
LABEL = {i.id: i.short_label for i in INDICATORS}
DEEP = [i for i in ORDER if i in TOP_5_INDICATORS or i in WATCH_ONLY]
