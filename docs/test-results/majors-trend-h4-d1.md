# Seven majors: H4 and daily trend rules

Date: 2026-12-22. Plan: [`docs/plans/done/majors-trend-h4-d1.md`](../plans/done/majors-trend-h4-d1.md)
(pre-registered; rules, pairs, costs and bar were fixed before any outcome was computed).
Verdict: **all three rules fail.** They lose money in both periods and on all seven pairs.

## Setup

- Pairs: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCHF, USDCAD, NZDUSD. D1 and H4 bars, broker time.
- Outcomes 2011-01-03 .. 2026-11-30; P1 = 2011-2020, P2 = 2021 onward. 2026-12 onward was not fetched.
- Command: `PYTHONPATH=. pipenv run python scripts/majors_trend_h4_d1.py --run`, run once at commit
  `2bbfe4c`. Raw output `backtest_results/majors_trend_h4_d1_phase2.txt` (local, gitignored).
- Candle screen, not production code.

| rule | direction | holding |
|---|---|---|
| T1 | sign of the 20-day D1 change | 04:00 to 20:00 broker time |
| T2 | D1 EMA20 vs EMA50 | 04:00 to 20:00 |
| T3 | sign of the 30-bar H4 change | one H4 bar, opening 04/08/12/16 |

- Each trade is scaled by the pair's 20-day ATR. Cost = max(recorded spread, a per-pair floor of 0.5-1.2
  pips) + 0.09 pip slippage. Floors and slippage are assumptions, not measurements.
- Bar (all five): net > 0 in P1 and P2; edge over drift > 0 in P1 and P2; daily t >= 2.13; net positive in
  >= 5/7 pairs; median rolling 2-year drawdown <= 52 weeks of average profit.

## Results

Net and edge are per trade in ATR units.

| rule | trades | net P1 / P2 | edge over drift P1 / P2 | daily t | pairs positive | $/week at day SD $10 | verdict |
|---|---|---|---|---|---|---|---|
| T1 | 28,841 | -0.0184 / -0.0217 | -0.0037 / -0.0095 | -3.75 | 0/7 | -2.90 | FAIL |
| T2 | 28,848 | -0.0172 / -0.0269 | -0.0029 / -0.0159 | -3.88 | 0/7 | -3.00 | FAIL |
| T3 | 115,514 | -0.0128 / -0.0130 | +0.0020 / +0.0009 | -9.71 | 0/7 | -7.51 | FAIL |

- T3 passes only the drift line. No rule has a positive mean week, so the pace line has no ratio.
- Without 2015-01-15 (Swiss franc floor removal) the picture is the same (t -3.67, -3.79, -9.69).
- Lot sizes at that risk are 0.004-0.0065 per pair, below the broker's 0.01 minimum, so this book could not
  be sized at a $1,000 basis even if it had passed.

## Where the loss comes from

Split made after the run, as a description only; it judges nothing. Per trade in ATR units:

| rule | gross P1 / P2 | cost P1 / P2 |
|---|---|---|
| T1 | -0.0035 / -0.0076 | 0.0148 / 0.0142 |
| T2 | -0.0024 / -0.0127 | 0.0148 / 0.0142 |
| T3 | +0.0020 / +0.0012 | 0.0148 / 0.0142 |

The daily rules were slightly wrong even before cost. The H4 rule leans the right way by about 1/7 to 1/12
of what a trade costs. Reversing any rule would still lose, because the direction effect is smaller than cost.

## What is not claimed

- Only these three rules with intraday holds (4 to 16 hours) were tested. Multi-day and multi-week trend
  following, which holds through swaps, was not tested.
- Costs are assumed. Even at zero cost, T1 and T2 would have lost and T3's lean is very small.
- This does not show that no trend effect exists in these pairs, only that none here is worth running.

## Consequence

Per the plan's stop rule, price-only signal research on this bot ends here. A news-logging experiment would
be a new, separate decision.
