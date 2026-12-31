# RULEBOOK v1.1 — frozen 2026-07-22

This document is the contract. The simulator implements exactly this text;
every parameter enters the Phase-4 sweep as the center of its grid.

## Strategy frame
- Universe: US-listed common stocks incl. ADRs (SKHY, ASML, TSM, MELI, ...),
  min price $5, min 63d ADV $10M, min mktcap $500M, delisted names included
  historically (survivorship control).
- Ranking: 5 pillars — Momentum 25, Revisions 25, Growth 20 (globally
  z-scored); Quality 20, Value 10 (sector-relative z-scored). 70/30 split.
- Book: 20 positions. Entry weight ~5% (inverse-vol tilted), entry cap 10%,
  sector soft cap 50% at entry. After entry, weight is NEVER a sell reason.
- Entry band: composite rank in top ~3% of universe + screens
  (net debt/EBITDA < 3x or net cash; liquidity).
- Hold band (initial phase only): top ~10% at monthly rebalance, else exit.
- Benchmark: QQQ (dividend-adjusted total return). Base currency EUR.
- Regime gate: QQQ < 200DMA or manual macro flag -> target gross 50%.

## Phases
- INITIAL: position return since entry < +150%. Subject to rank exits,
  Rule 3 alpha stop, Rules 1-2.
- RIDER: return >= +150%. Exempt from rank exits. Subject to Rules 1, 2, 4.
- Rider status LATCHES at the high-water mark ("won +150% already"):
  once max close since entry reaches +150%, the position stays a RIDER
  for its whole life, even while a pullback takes the current return
  below +150%. (Clarified 2026-12-31; implemented in simulator.)

## Anchor
anchor_peak = maximum DAILY close since (entry | fast-lane re-entry | last
trim), whichever is most recent. Consequence (accepted): after a trim the
residual half can reach ~0.75 x 0.65 = -51% of the original top before
Rule 1 fires; any bounce after the trim raises the new anchor and tightens
the stop. Phase-4 ablation runs the fixed-anchor variant for comparison.

## The clock
- Rules 1 & 4 (price vs own anchor): evaluated on DAILY closes.
- Rules 2 & 3 (vs QQQ): evaluated on WEEKLY (Friday) closes.
- Ranking/rebalance: monthly.
- Execution: signals computed on close t, orders filled at close t+1.
- Precedence: first rule to trigger governs. If one daily bar crosses both
  -25% (trim) and -35% (exit), the EXIT executes and no trim occurs.

## Rules
1. EXIT — absolute. Daily close <= anchor_peak x 0.65 -> sell all.
   No exceptions: not for crashes, not for fundamentals, not for conviction.
2. EXIT — rot. Friday close: (own DD from anchor) - (QQQ DD from its own
   running peak) >= 30 pts -> sell all. Any phase.
3. EXIT — alpha stop. INITIAL phase only. Friday close: position underwater
   vs entry AND (return since entry - QQQ return since entry) <= -30 pts
   -> sell all.
4. TRIM — riders only. All three: return >= +150% AND weight >= 15% of
   sleeve AND daily close <= anchor_peak x 0.75 -> sell HALF. Trigger then
   DISARMS until a new anchor high re-arms it (one trim per peak).
   Trim resets the anchor (see Anchor).
5. FAST RE-ENTRY. After any exit: eligible if, within 45 calendar days,
   daily close reclaims the exact trigger price AND holds above it for
   3 consecutive daily closes AND QQQ >= its 200DMA AND pillars intact
   (revisions & quality z >= universe median; no red flags: auditor event,
   pulled guidance, two consecutive margin declines). Buy back at prior
   weight; anchor resets to post-re-entry peak. Max 2 fast re-entries per
   name per rolling 12 months; thereafter Rule 6 only.
6. NORMAL RE-ENTRY. No memory. Exited names are ordinary candidates: enter
   only via the entry band at a monthly rebalance, fresh ~5% weight, new
   anchor, INITIAL phase.

## Calibration provenance (rider study, 20 names, 2004-2026, closing basis)
- Crossings at -20/-25/-30/-35%: 211/159/124/97; new high within 1y:
  70/63/57/49%; median excess vs QQQ: 14.2/17.1/20.7/24.2 pts;
  market-event share (QQQ down 10%+): 24/37/49/52%.
- Median excess vs QQQ at -35% crossings: 24 pts; 52% were market events
  (QQQ itself down 10%+). Hence -35 absolute fires before excess-30 in
  storms; excess-30 catches calm-market rot.
- Reclaim speed after -35%: p25=1d, median=4d, p75=12d, p90=40d;
  45-day window captures 90% of reclaims (60d adds nothing).
- NVDA 2023-26 ten-bagger: -25% trim fires once standalone (Aug '24);
  -20% would fire ~3x. Basis for trim at 25, weight gate 15, gain gate 150.

## Sweep grid (Phase 4; values are centers, plateaus not peaks)
trim_dd {20,25,30} | exit_dd {30,35,40} | excess {25,30,35} |
alpha_stop {25,30,35} | rider_gain {100,150,200} | weight_gate {12.5,15,20} |
fastlane_days {30,45,60} | hold_closes {2,3,5} | anchor {reset,fixed}

## Pass gates (agreed; miss any one -> no paper trading)
- OOS alpha vs S&P 500 TR >= 2x costs; IR vs QQQ > 0 over full OOS window.
- Gated max drawdown <= 35%.
- Parameter plateau (neighbors also pass); Deflated Sharpe > 0 counting
  all trials.
- Final test window 2023-2026 is run ONCE.

## Tax & costs (inside the simulator, not an afterthought)
- Costs: 20 bps/side, US liquid names.
- German Abgeltungsteuer 26.375% on realized gains; Aktien loss pot nets
  stock losses against stock gains only. Post-tax equity curve reported
  alongside pre-tax.
