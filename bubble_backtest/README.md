# Parabolic-run study (research branch, not part of the brief)

Question: once a stock goes parabolic, what are the 80% ranges for (a) how high the peak is,
(b) how long until the peak, (c) how far it falls — and what did they say for SK Hynix?

- `fetch_data.py` — Yahoo + FMP (incl. delisted names) → `data/prices.npz` snapshot.
- `lib.py` — gates, episodes, point-in-time features.
- `analyze.py` — ranges, validation, Hynix application → `results/summary.md` (start there),
  `results/cone_10x.png`, `results/episodes.csv`.
- `breaker.py` — circuit-breaker study: exit rules (trailing stops, SAR, ratchets, TCB-style keys)
  run on every parabola candidate → `results/breaker_summary.md`. Research only; the production
  Tape Circuit Breaker is not touched.
- `parabola_circuit_breaker.py` — the Parabola Circuit Breaker (PCB), the exit rule chosen on
  1 Jan 2027 for parabola candidates in chips. Self-contained (pandas / numpy only): brand
  detection, the stop, the excused market-shock days, lapse and re-arm. Not wired into the brief.
- `pcb.py` — backtest of the PCB on the study's candidates → `results/pcb_summary.md`,
  `results/pcb_hynix_trace.csv`.

Runs on push to this branch only (`.github/workflows/bubble_backtest.yml`). Prices are re-fetched
only if the snapshot is missing or the commit message contains `[refetch]`.

Gate = first day a run has multiplied K-fold in 12 months while within 5% of its 3-year high.
Nothing here is wired into fast_tier / deep_tier.
