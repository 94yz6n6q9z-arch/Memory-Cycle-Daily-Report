# Growth Engine backtest — how to run (Colab)

Two stages. Stage 1 builds a permanent data cache on your Google Drive
(run once, ~1.5–3 h, resumable — rerunning continues where it stopped).
Stage 2 is the backtest itself (minutes, offline, rerun freely).

## One-time setup
Colab → New notebook → 🔑 Secrets panel → add secret `FMP_API_KEY`.
Upload `growth-engine-backtest-v1.zip` to the Colab file area (left sidebar).

## Cell 1 — Stage 1 (the data cache)
```python
from google.colab import userdata, drive
import os
drive.mount('/content/drive')
os.environ["FMP_API_KEY"] = userdata.get("FMP_API_KEY")
!rm -rf ge && mkdir ge && cd ge && unzip -oq ../growth-engine-backtest-v1.zip
!cd ge && python 01_build_cache.py --cache /content/drive/MyDrive/growth-engine-data
```
Colab may disconnect on long runs — just rerun the cell; progress files on
Drive make it continue, not restart. **Paste the COVERAGE REPORT it prints
back into the chat before trusting any backtest numbers** — it answers:
- delisted price history PASS/FAIL (the survivorship-bias verdict)
- how far back prices and fundamentals actually go on your plan
- when rating history starts (revisions = SUE-only before that)

Smoke test first if you like: add `--max-tickers 80` (minutes, tiny cache;
delete the Drive folder afterwards so the real run starts clean).

## Cell 2 — Stage 2 (the backtest)
```python
!cd ge && python 02_run_backtest.py --cache /content/drive/MyDrive/growth-engine-data
```
Prints the summary (metrics split by develop / validate / final windows,
exit-rule attribution, yearly table vs QQQ, tax drag) and writes
`ge/results/`. **Paste summary.txt back into the chat.**

Ablations / variants:
```python
!cd ge && python 02_run_backtest.py --cache ... --no-gate     # regime gate off
!cd ge && python 02_run_backtest.py --cache ... --no-rulebook # ranking only
!cd ge && python 02_run_backtest.py --cache ... --no-tax
```
Plumbing check without any API (synthetic data, numbers meaningless):
```python
!cd ge && python 02_run_backtest.py --synthetic
```

## What the engine implements
Monthly 5-pillar scoring (momentum/revisions/growth global; quality/value
sector-relative), top-3% entry band, 20 slots at 5%, 50% sector soft cap at
entry — then Rulebook v1.1 daily: −35% absolute exit, Friday excess-vs-QQQ
≥30 rot exit, Friday alpha-stop −30 (initial phase), −25% rider trim with
15% weight gate and anchor reset, 45-day fast-lane re-entry (3-close hold,
QQQ≥200DMA, pillars intact, max 2/name/yr), QQQ-200DMA regime gate to 50%,
t+1 execution, 20 bps/side, Abgeltungsteuer 26.375% with Aktien loss pot.

## Honest limitations baked in (by design, visible in output)
- Revisions pillar = SUE only before grades-history begins (~2019);
  rating-breadth joins after. Report both eras before concluding.
- Backtest-era revisions use rating counts, not estimate revisions — the
  live model upgrades to your weekly FMP estimate snapshots.
- Sectors are today's classifications applied historically.
- No historical market-cap floor (liquidity + price screens only).
- Red-flag events (auditor, pulled guidance) not in data → fast lane relies
  on pillar z's alone in the backtest.
- First run = headline run. Any parameter change afterwards must be
  justified on develop/validate windows only (2007–2022), never by
  improving the 2023+ window.

## Test status (this package, verified before delivery)
- 12/12 rule-replay tests pass (tests/test_rules.py): Rule 1 absolute,
  Rule 2 rot, Rule 3 alpha, trim-once + re-arm, gap precedence (exit beats
  trim), fast-lane re-entry + its three blocks (market, pillars, cap).
- Full pipeline runs end-to-end on a synthetic cache (--synthetic).
- Untested surface: live FMP responses at full scale — Stage 1's coverage
  report is where that gets verified.
