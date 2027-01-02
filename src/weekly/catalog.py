"""What turns each of the 25 signals on and off again, in one line, and the names the page uses.

The page prints `fires` under “What we look for”, because the names alone do not explain themselves. It says
in plain words what would have to happen, and what it means if the name does not say that. The names are the
short labels of the daily email. The full rules stay in src/config.py and the rule modules;
tests/test_weekly_catalog.py checks the figures below against the code.

The daily report follows a 26th one, the share listing in New York. It is over, so the weekly report
leaves it out and does not touch what the daily report has saved about it.
"""
from __future__ import annotations

from typing import NamedTuple

from src.config import INDICATORS, SECTION_4_ONLY_INDICATORS


class Entry(NamedTuple):
    fires: str
    ends: str


CAPTIVE, RIVALS = "t1_decode_hbm_captive_ratio", "t1_competitor_dynamics"
DRAM, INSIDERS, ESTIMATES = "t1_spot_decline", "t2_insider_sales", "t2_eps_revisions"
EARNINGS = "t2_pe_compressed"
SPREAD, FIRST_FALL, BELOW_LAST_YEAR = "t2_spot_contract_spread", "t3_contract_decline", "t4_yoy_asp_negative"
BOOM, PLATEAU = "t2_capex_parabolic", "t3_capex_plateau"        # the spending of the large cloud companies
BEATS = "t3_eps_miss_guidance"
# The status of these follows from figures. About the others the week's evidence is read (ask.py).
BY_CODE = (DRAM, SPREAD, ESTIMATES, EARNINGS, "t2_hyperscaler_capex_revenue", "t3_relative_strength", CAPTIVE, RIVALS)
# The program itself says in full why one of these changed. The writer had made “spot recovered” of a fall (second trial).
TOLD_BY_CODE = (*BY_CODE, FIRST_FALL, BELOW_LAST_YEAR)
# “Analyst sentiment” (analysts.py). A house has turned if it stands CUT percent or more below its own best of a year.
LEADERS = ("Morgan Stanley", "Goldman Sachs")           # the others tend to follow them
CUT = 10
MANY, MOST = 0.10, 1 / 3                # shares of all houses

CATALOG = {
    "t1_spot_decline": Entry(
        "Memory prices roll over: DDR5 spot 20% below its 12-week high, or its contract price up under 10% in 3 months",
        "Spot back near its high while the contract price rises 20% in 3 months or more"),
    "t1_lead_times": Entry(
        "Buyers wait less for memory: under 26 weeks for LPDDR5X, or free delivery slots for HBM",
        "Lead times longer again"),
    "t1_price_cuts_no_demand": Entry(
        "Buyers stay away although DDR5 gets cheaper, as reported by TrendForce or the press",
        "TrendForce or a peer reports that price cuts are reviving purchases"),
    "t1_oem_inventory": Entry(
        "Hidden stock at device makers: they hold over 7 weeks of memory while suppliers hold under 3",
        "Buyers under 5 weeks, or suppliers above 5 weeks"),
    "t1_efficiency_shock": Entry(
        "A published method that at least halves the memory AI needs, so that less HBM is sold",
        "Stays on: a published method cannot be taken back"),
    "t1_demand_destruction": Entry(
        "Fewer devices that need memory: IDC sees PCs at −5% or worse or fewer phones, or a server forecast is cut",
        "IDC, Counterpoint or Gartner raise their forecasts"),
    "t2_eps_revisions": Entry(
        f"{' and '.join(LEADERS)} turn (downgrade, {CUT}% cut, sell call), or one of them and {MANY:.0%} of the rest, or a "
        "third of all",
        "So many houses raise their rating or target again that fewer than that are left"),
    "t2_capex_parabolic": Entry(
        "Memory makers and large cloud companies spend at record speed, which builds the next glut",
        "Stays on: the boom has happened. Its end shows in Tier 3 and Tier 4"),
    "t2_ltas_signed": Entry(
        "Long-term contracts (LTAs): buyers lock in memory for three years or more, as they do late in a boom",
        "A long contract is cancelled, or sold-out capacity becomes free"),
    "t2_insider_sales": Entry(
        "Managers or directors of the memory makers sell own shares worth more than $1M",
        "12 months without a new sale"),
    "t2_pe_compressed": Entry(
        "A very low P/E, the sign of peak profits: under 5 (SK Hynix), 6 (Samsung) or 8 (Micron)",
        "All three back above their line"),
    "t2_hyperscaler_capex_revenue": Entry(
        "Strain on the payers of the boom: Microsoft, Alphabet, Amazon and Meta spend more than 50% of operating cash flow",
        "Average of the last two quarters under 40%"),
    "t2_spot_contract_spread": Entry(
        "The open market pays less than contracts do: the DDR5 spot price is under the contract price",
        "Spot back above the contract price, or above the one from before its fall"),
    "t3_contract_decline": Entry(
        "The clearest sign of the turn: a first monthly fall of the DDR5 contract price, or a lower HBM contract",
        "Contract prices rise again"),
    "t3_supplier_inventory_rebuild": Entry(
        "Unsold chips pile up: SK Hynix, Micron or Samsung hold more than 4 weeks of stock",
        "Stocks back under 4 weeks"),
    "t3_relative_strength": Entry(
        "Memory stocks lag the S&P 500: SK Hynix or Micron more than 10 points behind over both 5 and 20 days",
        "5-day gap smaller than 5 points for five sessions in a row"),
    "t3_capex_plateau": Entry(
        "Spending levels off: three of the four large cloud companies hold or cut their own plans",
        "None of the four holds or cuts"),
    "t3_wfe_orders_crack": Entry(
        "Makers of chip tools (WFE) feel it first: ASML or Applied Materials orders down 10% in a quarter",
        "Orders grow again"),
    "t3_eps_miss_guidance": Entry(
        "Profits stop surprising: SK Hynix or Micron beat estimates by less than 10%, or miss, with the outlook unchanged",
        "A new quarter that beats estimates by 30% or more"),
    "t4_yoy_asp_negative": Entry(
        "Average selling prices (ASP) of memory lower than a year ago, says TrendForce or a memory maker",
        "Prices above last year again"),
    "t4_guidance_cuts": Entry(
        "Micron, SK Hynix or Samsung lower their outlook or warn on profit",
        "The same maker raises its outlook again"),
    "t4_capex_slashed": Entry(
        "Samsung, SK Hynix or Micron cut spending by more than 20% or idle a fab",
        "The maker that cut restarts the project or raises its own plans"),
    "t4_layoffs": Entry(
        "Job cuts or idle lines in the memory business of a large maker",
        "Lines and jobs restored"),
    "t1_decode_hbm_captive_ratio": Entry(
        "AI needs less HBM: a score under 30, or under 65 while AI sales of the cloud companies grow less than 10%",
        "A score of 65 or more, or AI sales that grow more than 50% a year"),
    "t1_competitor_dynamics": Entry(
        "Rivals cost SK Hynix 20% of its profit, or one of the four fires: CXMT, Samsung HBM4, Micron, HBF flash",
        "All four calm and less than 10% of its profit at risk"),
}

TIER = {i.id: i.tier for i in INDICATORS if i.id in CATALOG}
LABEL = {i.id: i.short_label for i in INDICATORS if i.id in CATALOG} | {ESTIMATES: "Analyst sentiment"}
# The daily report calls Tier 3 “concurrent, at stock peak”. In 2026 none of it was on at the peak (cycle.py).
TIERS = {1: "Tier 1 — Early warning", 2: "Tier 2 — Peak zone", 3: "Tier 3 — Confirms the decline", 4: "Tier 4 — Late"}
WATCH_ONLY = SECTION_4_ONLY_INDICATORS & CATALOG.keys()         # shown in section 4, never counted
# Rows stand as in the daily email: by id, the two that are only watched last.
ORDER = sorted(CATALOG.keys() - WATCH_ONLY) + [CAPTIVE, RIVALS]
DEEP = (DRAM, CAPTIVE, RIVALS)          # with a card of their own in section 4
