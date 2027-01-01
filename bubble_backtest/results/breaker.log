# Circuit-breaker study — 219 candidates (6m>=4x); 72 real parabolas, 143 fizzled
Run from the brand day on closes only. 'Knocked out early' = exited before the real peak.
'Kept' = exit price as % of the peak price. Fizzled column = exit price ÷ brand price.

| rule | real: knocked out early | real: kept of peak (median) | real: kept (lower quartile) | real: exit ÷ brand (median) | fizzled: exit ÷ brand (median) | all: exit ÷ brand (mean) |
|---|---|---|---|---|---|---|
| trail -20% | 68% | 47% | 33% | ×1.45 | ×0.90 | ×1.21 |
| trail -25% | 49% | 60% | 36% | ×1.57 | ×0.86 | ×1.24 |
| trail -30% (TCB base gate) | 24% | 65% | 46% | ×1.66 | ×0.81 | ×1.28 |
| trail -35% | 1% | 63% | 60% | ×1.73 | ×0.79 | ×1.29 |
| SAR daily 0.02/0.20 (textbook) | 76% | 44% | 32% | ×1.28 | ×0.94 | ×1.14 |
| SAR daily 0.01/0.10 | 62% | 51% | 35% | ×1.53 | ×0.90 | ×1.18 |
| SAR daily 0.005/0.05 | 47% | 58% | 40% | ×1.67 | ×0.89 | ×1.28 |
| SAR weekly 0.02/0.20 | 19% | 59% | 47% | ×1.77 | ×0.82 | ×1.32 |
| SAR weekly 0.03/0.30 | 26% | 60% | 46% | ×1.79 | ×0.86 | ×1.32 |
| SAR weekly 0.01/0.10 | 10% | 59% | 47% | ×1.85 | ×0.78 | ×1.40 |
| chandelier 4x ATR | 69% | 44% | 30% | ×1.38 | ×0.89 | ×1.14 |
| chandelier 5x ATR | 56% | 49% | 34% | ×1.47 | ×0.86 | ×1.18 |
| chandelier 6x ATR | 40% | 57% | 37% | ×1.57 | ×0.85 | ×1.19 |
| 2 closes below 50-day avg | 31% | 58% | 41% | ×1.69 | ×0.85 | ×1.26 |
| -20% and not healed in 3 weeks (hard -35%) | 35% | 61% | 43% | ×1.67 | ×0.86 | ×1.28 |
| -20% and not healed in 5 weeks (hard -35%) | 25% | 62% | 54% | ×1.69 | ×0.83 | ×1.28 |
| -35% until doubled, then -20% | 33% | 74% | 63% | ×2.01 | ×0.79 | ×1.35 |
| -35% until doubled, then -25% | 18% | 71% | 65% | ×1.98 | ×0.79 | ×1.36 |
| -35% until doubled, then weekly SAR | 6% | 62% | 47% | ×1.82 | ×0.79 | ×1.38 |
| -35% until doubled, then daily SAR 0.01/0.10 | 29% | 69% | 53% | ×2.03 | ×0.79 | ×1.35 |
| -35% until blow-off (10x/12m or 5x/6m), then -20% | 46% | 64% | 44% | ×1.84 | ×0.90 | ×1.31 |
| -35% until doubled or blow-off, then -20% | 53% | 67% | 45% | ×1.84 | ×0.90 | ×1.33 |
| ratchet 35/30/25/20 at 1x/1.5x/2x/3x | 26% | 73% | 65% | ×1.98 | ×0.79 | ×1.36 |
| ratchet 35/35/25/20 at 1x/1.5x/2x/3x | 22% | 73% | 66% | ×1.98 | ×0.79 | ×1.36 |
| ratchet 35/25/20 at 1x/2x/3x | 22% | 73% | 66% | ×1.98 | ×0.79 | ×1.36 |
| ratchet 35/25 at 1x/2x | 18% | 71% | 65% | ×1.98 | ×0.79 | ×1.36 |
| ratchet 35/30/25 at 1x/2x/3x | 15% | 68% | 62% | ×1.82 | ×0.79 | ×1.32 |
| ratchet 35/25/20, 2 closes to confirm | 15% | 69% | 65% | ×1.92 | ×0.79 | ×1.33 |
| ratchet 35/25/20 + below 50-day avg | 6% | 68% | 62% | ×1.89 | ×0.79 | ×1.36 |
| ratchet 35/25/20 + shock cluster -> -20% | 25% | 73% | 66% | ×1.98 | ×0.80 | ×1.37 |
| ratchet 35/25/20 + shock cluster -> -15% | 25% | 73% | 68% | ×1.99 | ×0.80 | ×1.37 |
| ratchet 30/25/20 + below 50-day avg | 15% | 65% | 56% | ×1.83 | ×0.81 | ×1.33 |
| ratchet 25/20/20 + below 50-day avg | 26% | 62% | 51% | ×1.76 | ×0.82 | ×1.28 |
| ratchet 35/25/20 + below 50-day avg + shock cluster -> -20% | 6% | 68% | 62% | ×1.89 | ×0.79 | ×1.36 |
| ratchet 35/20/15 + below 50-day avg | 14% | 66% | 60% | ×1.87 | ×0.79 | ×1.35 |
| ratchet 35/25/20 + below 50-day avg, 2 closes | 4% | 65% | 60% | ×1.85 | ×0.79 | ×1.32 |
| -35% + shock cluster -> -20% (TCB BREAKING logic) | 8% | 62% | 56% | ×1.70 | ×0.80 | ×1.28 |
| -30% + shock cluster -> -20% (TCB as built) | 25% | 65% | 41% | ×1.72 | ×0.82 | ×1.29 |

Cyclical real parabolas only (n=14): kept of peak (median) / knocked out early
- trail -20%: 36% / 79%
- trail -25%: 59% / 50%
- trail -30% (TCB base gate): 66% / 21%
- trail -35%: 62% / 7%
- SAR daily 0.02/0.20 (textbook): 37% / 93%
- SAR daily 0.01/0.10: 47% / 79%
- SAR daily 0.005/0.05: 58% / 57%
- SAR weekly 0.02/0.20: 66% / 36%
- SAR weekly 0.03/0.30: 66% / 43%
- SAR weekly 0.01/0.10: 62% / 21%
- chandelier 4x ATR: 33% / 86%
- chandelier 5x ATR: 40% / 79%
- chandelier 6x ATR: 49% / 64%
- 2 closes below 50-day avg: 61% / 43%
- -20% and not healed in 3 weeks (hard -35%): 67% / 43%
- -20% and not healed in 5 weeks (hard -35%): 63% / 36%
- -35% until doubled, then -20%: 72% / 36%
- -35% until doubled, then -25%: 70% / 21%
- -35% until doubled, then weekly SAR: 64% / 14%
- -35% until doubled, then daily SAR 0.01/0.10: 75% / 29%
- -35% until blow-off (10x/12m or 5x/6m), then -20%: 62% / 57%
- -35% until doubled or blow-off, then -20%: 62% / 57%
- ratchet 35/30/25/20 at 1x/1.5x/2x/3x: 73% / 21%
- ratchet 35/35/25/20 at 1x/1.5x/2x/3x: 73% / 21%
- ratchet 35/25/20 at 1x/2x/3x: 73% / 21%
- ratchet 35/25 at 1x/2x: 70% / 21%
- ratchet 35/30/25 at 1x/2x/3x: 67% / 21%
- ratchet 35/25/20, 2 closes to confirm: 70% / 21%
- ratchet 35/25/20 + below 50-day avg: 70% / 7%
- ratchet 35/25/20 + shock cluster -> -20%: 73% / 21%
- ratchet 35/25/20 + shock cluster -> -15%: 73% / 21%
- ratchet 30/25/20 + below 50-day avg: 68% / 21%
- ratchet 25/20/20 + below 50-day avg: 63% / 43%
- ratchet 35/25/20 + below 50-day avg + shock cluster -> -20%: 70% / 7%
- ratchet 35/20/15 + below 50-day avg: 67% / 21%
- ratchet 35/25/20 + below 50-day avg, 2 closes: 69% / 7%
- -35% + shock cluster -> -20% (TCB BREAKING logic): 62% / 14%
- -30% + shock cluster -> -20% (TCB as built): 67% / 21%

Reference: selling at the exact peak = ×2.94 the brand price (median real parabola); fizzled candidates peaked at a median ×1.30.

## SK Hynix under each rule (brand 2026-02-26 at ₩1,099,000; peak ₩2,919,000)
| rule | exit date | exit price | % of peak kept | vs brand |
|---|---|---|---|---|
| trail -20% | 2026-03-04 | ₩0.85M | 29% | ×0.77 |
| trail -25% | 2026-03-31 | ₩0.81M | 28% | ×0.73 |
| trail -30% (TCB base gate) | 2026-07-13 | ₩1.84M | 63% | ×1.68 |
| trail -35% | 2026-07-13 | ₩1.84M | 63% | ×1.68 |
| SAR daily 0.02/0.20 (textbook) | 2026-03-31 | ₩0.81M | 28% | ×0.73 |
| SAR daily 0.01/0.10 | 2026-06-08 | ₩1.91M | 65% | ×1.74 |
| SAR daily 0.005/0.05 | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| SAR weekly 0.02/0.20 | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| SAR weekly 0.03/0.30 | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| SAR weekly 0.01/0.10 | 2026-07-30 | ₩1.32M | 45% | ×1.20 |
| chandelier 4x ATR | 2026-03-04 | ₩0.85M | 29% | ×0.77 |
| chandelier 5x ATR | 2026-03-04 | ₩0.85M | 29% | ×0.77 |
| chandelier 6x ATR | 2026-07-24 | ₩1.76M | 60% | ×1.60 |
| 2 closes below 50-day avg | 2026-03-31 | ₩0.81M | 28% | ×0.73 |
| -20% and not healed in 3 weeks (hard -35%) | 2026-03-30 | ₩0.87M | 30% | ×0.79 |
| -20% and not healed in 5 weeks (hard -35%) | 2026-04-03 | ₩0.88M | 30% | ×0.80 |
| -35% until doubled, then -20% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| -35% until doubled, then -25% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| -35% until doubled, then weekly SAR | 2026-07-30 | ₩1.32M | 45% | ×1.20 |
| -35% until doubled, then daily SAR 0.01/0.10 | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| -35% until blow-off (10x/12m or 5x/6m), then -20% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| -35% until doubled or blow-off, then -20% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/30/25/20 at 1x/1.5x/2x/3x | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/35/25/20 at 1x/1.5x/2x/3x | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/25/20 at 1x/2x/3x | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/25 at 1x/2x | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/30/25 at 1x/2x/3x | 2026-07-13 | ₩1.84M | 63% | ×1.68 |
| ratchet 35/25/20, 2 closes to confirm | 2026-07-09 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/25/20 + below 50-day avg | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| ratchet 35/25/20 + shock cluster -> -20% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 35/25/20 + shock cluster -> -15% | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| ratchet 30/25/20 + below 50-day avg | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| ratchet 25/20/20 + below 50-day avg | 2026-03-31 | ₩0.81M | 28% | ×0.73 |
| ratchet 35/25/20 + below 50-day avg + shock cluster -> -20% | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| ratchet 35/20/15 + below 50-day avg | 2026-07-08 | ₩2.08M | 71% | ×1.89 |
| ratchet 35/25/20 + below 50-day avg, 2 closes | 2026-07-14 | ₩1.91M | 66% | ×1.74 |
| -35% + shock cluster -> -20% (TCB BREAKING logic) | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
| -30% + shock cluster -> -20% (TCB as built) | 2026-07-02 | ₩2.19M | 75% | ×1.99 |
