"""growth-engine — single source of truth for every parameter.

Backtest edition. The cache builder, scoring panel, simulator and
reporting all read ONLY from here. See RULEBOOK.md for provenance.
"""
from dataclasses import dataclass

PILLAR_WEIGHTS = {"momentum": 0.25, "revisions": 0.25, "growth": 0.20,
                  "quality": 0.20, "value": 0.10}
# scope: 'global' = raw cross-sectional z; 'sector' = sector-relative z
PILLAR_SCOPE = {"momentum": "global", "revisions": "global",
                "growth": "global", "quality": "sector", "value": "sector"}
PILLAR_SIGNALS = {
    "momentum": [("mom_12_1", +1), ("p52wh", +1)],
    "revisions": [("sue", +1), ("rev_breadth", +1)],
    "growth": [("rev_growth", +1), ("eps_growth", +1), ("margin_delta", +1)],
    "quality": [("gpoa", +1), ("accruals", -1), ("fcf_margin", +1)],
    "value": [("ep", +1)],
}

# sectors exempt from the leverage screen (leverage is their business model)
LEVERAGE_EXEMPT_SECTORS = {"Financial Services", "Financials", "Real Estate",
                           "Banking", "Insurance"}


@dataclass
class Config:
    # ----- data / cache -----
    cache_dir: str = "/content/drive/MyDrive/growth-engine-data"
    price_start: str = "2000-01-01"
    benchmark: str = "QQQ"
    secondary_benchmark: str = "SPY"
    calls_per_min: int = 250
    survivor_adv_usd: float = 8e6      # Stage-B pull threshold (buffer < live 10M)
    shard_size: int = 200              # tickers per parquet shard

    # ----- universe (per rebalance date) -----
    min_price: float = 5.0
    min_adv_usd: float = 10e6
    adv_window: int = 63
    max_universe: int = 3000           # top-N by ADV per date
    min_universe: int = 50             # skip dates with fewer scored names
    min_history_days: int = 274        # needed for 12-1 momentum

    # ----- signals -----
    mom_lookback: int = 252
    mom_skip: int = 21
    hi52_lookback: int = 252
    vol_window: int = 60
    sue_hist_quarters: int = 8
    breadth_months: int = 3            # rating-breadth change window
    pit_lag_days: int = 1              # knowable = acceptedDate + lag

    # ----- cross-sectional processing -----
    winsor_pct: float = 0.01
    z_clip: float = 3.0
    min_sector_n: int = 8
    min_pillars: int = 3
    require_momentum: bool = True

    # ----- screens -----
    max_net_debt_ebitda: float = 3.0   # NaN passes (as-reported gaps); share reported

    # ----- bands & book -----
    entry_percentile: float = 0.03
    hold_percentile: float = 0.10
    top_n: int = 20
    entry_weight: float = 0.05
    entry_cap: float = 0.10            # caps bind at ENTRY only
    sector_soft_cap: float = 0.50      # at entry only

    # ----- rulebook v1.1 -----
    rider_gain: float = 1.50           # phase threshold (+150%)
    exit_dd: float = 0.35              # Rule 1, daily closes, vs anchor
    excess_exit: float = 30.0          # Rule 2, Friday closes, pts
    alpha_stop: float = 30.0           # Rule 3, Friday closes, pts, initial only
    trim_dd: float = 0.25              # Rule 4, daily closes
    trim_weight_gate: float = 0.15
    trim_fraction: float = 0.50
    anchor_reset_on_trim: bool = True
    fastlane_days: int = 45
    fastlane_hold_closes: int = 3
    fastlane_max_per_year: int = 2
    fastlane_requires_market: bool = True   # QQQ >= its 200DMA

    # ----- regime gate -----
    gate_ma_window: int = 200          # on QQQ, Friday closes
    risk_off_scale: float = 0.50
    gate_enabled: bool = True

    # ----- execution, costs, tax -----
    execution_lag_days: int = 1        # signal close t -> fill close t+1
    cost_bps_side: float = 20.0
    tax_rate: float = 0.26375          # Abgeltungsteuer incl. Soli
    tax_enabled: bool = True

    # ----- validation windows -----
    develop: tuple = ("2007-01-01", "2017-12-31")
    validate: tuple = ("2018-01-01", "2022-12-31")
    final_test: tuple = ("2023-01-01", "2026-12-31")
