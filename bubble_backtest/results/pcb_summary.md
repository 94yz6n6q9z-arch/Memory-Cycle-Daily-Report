# Parabola Circuit Breaker — backtest
Candidates: 4x in six months at a 3-year high. Chips = memory + semis: 57 candidates, 18 real parabolas (11 branded 2025-26, 7 earlier). All sectors, cohort to 2024: 71 real parabolas.

| rule | all chips kept | this cycle mean / median | earlier chips | all sectors | lose money | typical loss | worst loss | median result | mean result |
|---|---|---|---|---|---|---|---|---|---|
| plain SAR 0.002 / 0.001 / 0.05 | 59.6% | 62.9% / 67% | 54.5% | 55.4% | 58% | -28% | -36% | x0.88 | x1.55 |
| faster start 0.015, shock days excused | 61.7% | 62.3% / 71% | 60.7% | 56.3% | 49% | -23% | -34% | x1.00 | x1.45 |
| Parabola Circuit Breaker (adds speed 0.10 once doubled) | 64.3% | 63.5% / 75% | 65.6% | 58.0% | 49% | -23% | -34% | x1.00 | x1.48 |

Kept = exit price as a share of the run's peak, real parabolas only. Loss columns = all chip candidates, entry at the brand price,
result = price at the exit (or when the brand lapses) divided by entry.

Market-wide shock days count only S&P sessions that had closed before the stock's own close: for listings outside the US
those of earlier dates. The first version of 1 Jan 2027 let the S&P close of the same date count for every listing, which
a stock in Asia or Europe cannot know at its close. With it the Parabola Circuit Breaker kept 64.5% on all chips,
63.5% / 75% this cycle, 66.1% on earlier chips and 57.5% on all sectors.

## This cycle, name by name (Parabola Circuit Breaker)
| ticker | brand | peak | peak / entry | exit vs peak (sessions) | kept | exit / entry | without the doubled speed: kept |
|---|---|---|---|---|---|---|---|
| MU | 2026-02-02 | 2026-06-25 | x2.77 | +4 | 85% | x2.36 | 77% |
| 000660.KS | 2026-02-26 | 2026-06-22 | x2.66 | +7 | 88% | x2.33 | 71% |
| WDC | 2025-10-06 | 2026-06-18 | x5.97 | -80 | 36% | x2.16 | 79% |
| SNDK | 2026-02-23 | 2026-06-25 | x3.50 | +5 | 75% | x2.62 | 75% |
| 2408.TW | 2025-11-05 | 2026-08-31 | x3.95 | -126 | 52% | x2.07 | 43% |
| 285A.T | 2026-01-07 | 2026-06-22 | x8.57 | +5 | 81% | x6.97 | 70% |
| 2344.TW | 2025-11-10 | 2026-06-22 | x3.49 | -84 | 44% | x1.53 | 41% |
| 2337.TW | 2026-01-28 | 2026-06-22 | x2.21 | -23 | 78% | x1.72 | 73% |
| AXTI | 2025-10-27 | 2026-05-22 | x22.75 | -84 | 13% | x2.89 | 12% |
| 036930.KQ | 2026-04-24 | 2026-06-04 | x2.02 | +11 | 77% | x1.56 | 67% |
| LITE | 2025-11-26 | 2026-10-06 | x3.68 | -111 | 70% | x2.57 | 78% |

## SK Hynix, unadjusted closes (brand 2026-02-26 at ₩1,099,000; peak ₩2,919,000)
- first stop ₩769,300
- 2026-03-31: excused (close ₩807,000, stop ₩862,563, speed 0.015)
- 2026-05-27: doubled (close ₩2,243,000, stop ₩1,264,637, speed 0.1)
- 2026-06-22: peak, stop ₩2,251,692 (23% below), speed 0.1
- 2026-07-01: EXITED at ₩2,560,000 (stop ₩2,599,829) = 87.7% of the peak, x2.33 entry
- plain SAR 0.002 / 0.001 / 0.05: exit 2026-07-13 at ₩1,845,000 (63% of the peak)
- faster start 0.015, shock days excused: exit 2026-07-08 at ₩2,076,000 (71% of the peak)
- brands since: 0; status today: no live brand

Stand-alone entry point on the 57 chip candidates: finds 57 of the study's brand days; same outcome date on 57 of those.
