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
  detection, the stop, the excused market-shock days, lapse and re-arm. Reference version; the one
  in the daily brief is `src/analysis/parabola_circuit_breaker.py` on `main` (v3.50.0, 1 Jan 2027).
- `pcb.py` — backtest of the PCB on the study's candidates → `results/pcb_summary.md`,
  `results/pcb_hynix_trace.csv`.

Runs on push to this branch only (`.github/workflows/bubble_backtest.yml`). Prices are re-fetched
only if the snapshot is missing or the commit message contains `[refetch]`.

Gate = first day a run has multiplied K-fold in 12 months while within 5% of its 3-year high.
Nothing in this folder is imported by fast_tier / deep_tier.

## Live dry run of the production breakers (`live/`, added 1 Jan 2027)
`live/pcb_live_check.py` runs the production Tape Circuit Breaker, then the Parabola Circuit Breaker, then the
hand-over between them, on live prices, for the ref named in `live/REF` (a branch or `main`). It uses the names
`src/fast_tier.py` imports. Then it runs the weekly report's path of the same circuit breaker: the sessions of
this week and the year the weekly report plays back, each with the parabola mode and with it switched off.
No secrets, no email, no AI calls; state files are written in a throwaway checkout and never committed.
Workflow: `.github/workflows/pcb_live_check.yml`, started by a push that changes `live/`.
Result: `results/pcb_live_check.json`, `.log`, `.status`.

Market-wide shock days (v3.51.0): only S&P sessions that had closed before the stock's own close count. In
`parabola_circuit_breaker.py` that is `sp_lag_days`: 1 for a listing outside the US, 0 for a US listing. `pcb.py`
sets it by ticker and prints what the first version gave.
