# Seven majors: does an H4 or daily trend predict the next 4-16 hours? (pre-registered)

Status: done -- all three rules fail (written and run 2026-12-22, MVP/POC mode).
Replaces the USDJPY-only plan merged in PR #87, before that plan was run.

## Goal

The M1 work failed on costs: effects were a few hundredths of a pip against a cost of about 0.09 pip or more.
Holding for hours makes cost small relative to the move. This plan asks one question, once: **does a plain
price trend on H4 or D1, traded across seven majors together, predict the next few hours net of cost, well
enough to be worth running?**

## Expected result: still most likely a fail

- The pace bar below needs an annual Sharpe of roughly 1.0 for the combined book.
- Seven USD pairs are correlated, so pooling helps much less than seven independent bets would.

A pass would mean a strong effect. A fail does **not** show that no trend effect exists, only that there is
none here worth running.

## Data

- Pairs: EURUSD, GBPUSD, USDJPY, AUDUSD, USDCHF, USDCAD, NZDUSD.
- D1 and H4 bars from MT5 (read-only investor login), broker time (Europe/Athens). All seven have complete
  bars from 2010 (checked 2026-12-22, coverage and spread only).
- Outcomes: 2011-01-03 .. 2026-11-30. 2010 is indicator warm-up only.
- **2026-12-01 onward is not fetched** (reserved forward sample).
- Two periods, judged separately: **P1 = 2011-2020**, **P2 = 2021 .. 2026-11**.
- Disclosure: 2015-2020 data for six of these pairs (not NZDUSD) was used by the M5-H1 cross-timeframe
  screen. 2021-2026 was used heavily for EURUSD and USDJPY, and in short recent windows for other majors.
  2011-2014 is untouched. No H4/daily trend outcome has been looked at. The broad path of the dollar is
  public knowledge, hence the drift adjustment and the requirement to pass in both periods.

## Hypotheses (textbook parameters, no tuning, no other variants)

Each rule runs on every pair with the same parameters.

| id | direction | entry | exit |
|---|---|---|---|
| T1 | sign(D1 close[d-1] - D1 close[d-21]) | open of day d's 04:00 H4 bar | close of the 16:00 H4 bar (20:00) |
| T2 | D1 EMA20 above (buy) / below (sell) D1 EMA50, closes through d-1 | same | same |
| T3 | sign(H4 close[b-1] - H4 close[b-31]), b-1 = last completed bar | open of bar b, b opening 04/08/12/16 | close of bar b |

A zero sign or a missing entry/exit bar means no trade. Nothing is held past 20:00 broker time, so there is
no swap and no entry or exit at the rollover.

## Units and combining pairs

- A trade's result = (price move in the trade's direction - cost) / ATR20, where ATR20 is the mean true range
  of the 20 D1 bars ending d-1. This gives each pair the same risk weight.
- Day result = sum over all pairs and all that day's trades. Week = sum of its days.

## Costs

A buy pays the entry bar's spread, a sell pays the exit bar's spread. Spread = max(recorded bar spread, the
floor below), because the recorded value is often 0. Plus 0.09 pip slippage. The floors and slippage are
assumptions, not measurements.

| pair | EURUSD | USDJPY | AUDUSD | GBPUSD | USDCHF | USDCAD | NZDUSD |
|---|---|---|---|---|---|---|---|
| spread floor (pips) | 0.5 | 0.5 | 0.8 | 1.0 | 1.0 | 1.0 | 1.2 |

## Bar (per rule; every line must hold)

1. Mean net result per trade > 0 in P1 **and** in P2.
2. Edge over drift > 0 in P1 and in P2: per pair mean(s x g) - mean(s) x mean(g), with s the direction and g
   the gross move / ATR20, averaged over pairs by trade count. This removes what a fixed long or short bias
   would have earned.
3. 2011-2026 one-sided t >= 2.13 (3 rules at 5%) on **daily** totals, so correlated same-day trades are not
   counted as independent.
4. **Breadth:** net > 0 over 2011-2026 in at least 5 of the 7 pairs.
5. **Pace:** the median, over all rolling 104-week windows, of the maximum drawdown inside the window is
   <= 52 x the mean weekly net of the whole span.

About line 5: the standard comes from the rejected M5 fade (about 57 weeks of profit, measured over about
two years). Drawdowns grow with the length of the record, so applying it to 16 years would be far stricter
than the standard itself (Sharpe about 1.5 instead of 1.0 in a random-walk simulation). The limit can be
changed before the run, not after.

Reported, not judged: trades per week; per-pair results; maximum drawdown over the whole span; a yearly
table; results without 2015-01-15 (the Swiss franc floor removal; the judged numbers include it); and
$ per week at a size where one standard deviation of a day is $10 (1% of the $1,000 sizing basis), with the
lot that implies per pair (it may be below the broker's 0.01 minimum).

## Phases

### Phase 1: Harness
- `scripts/majors_trend_h4_d1.py`: fetch and cache the bars, build T1-T3 exactly as above.
- Acceptance: prints bar and trade counts per pair and year, and the share of days skipped for a missing bar.
  No return, P&L or correlation is printed.

### Phase 2: Run once
- Results go to the QA section unchanged. No rule, parameter, pair, period or bar changes after seeing them.

### Phase 3: Verdict
- `docs/test-results/majors-trend-h4-d1.md`, a README entry, plan moved to `docs/plans/done/`, PR for the
  user to merge.
- A pass earns a production-code run and then a forward demo, not a live setting. `Config.SYMBOLS` is not
  changed here.
- A fail ends price-only signal research. News logging would be a new, separate decision.

This is a candle-based screen, not production code.

## QA
- Phase 1 (harness `scripts/majors_trend_h4_d1.py`, counts only, committed before the run): all seven pairs
  have about 4,133 days from 2011-01-03; 11-13 days per pair (0.3%) lack a 04:00 or 16:00 H4 bar. About 259
  T1/T2 trades and 1,036 T3 trades per pair and full year, stable across 2011-2026.
- Phase 2 (run once, `scripts/majors_trend_h4_d1.py --run` at commit 2bbfe4c; raw output
  `backtest_results/majors_trend_h4_d1_phase2.txt`): **all three rules fail.** Net is per trade in ATR units.

  | rule | trades | net P1 / P2 | edge over drift P1 / P2 | daily t | pairs positive | lines passed | verdict |
  |---|---|---|---|---|---|---|---|
  | T1 D1 20-day momentum | 28,841 | -0.0184 / -0.0217 | -0.0037 / -0.0095 | -3.75 | 0/7 | none | FAIL |
  | T2 D1 EMA20/50 | 28,848 | -0.0172 / -0.0269 | -0.0029 / -0.0159 | -3.88 | 0/7 | none | FAIL |
  | T3 H4 30-bar momentum | 115,514 | -0.0128 / -0.0130 | +0.0020 / +0.0009 | -9.71 | 0/7 | 2 (drift) | FAIL |

  - No mean week is positive, so the pace line has no drawdown ratio. At a day SD of $10 the rules lose
    $2.90, $3.00 and $7.51 per week.
  - Excluding 2015-01-15 changes nothing material (reported only).
  - Lot sizes at that risk are 0.004-0.0065 per pair, below the broker's 0.01 minimum.
- Post-run split (descriptive, judges nothing): cost is about 0.0142-0.0148 ATR per trade. Gross direction
  is -0.0035 / -0.0076 (T1), -0.0024 / -0.0127 (T2) and +0.0020 / +0.0012 (T3) in P1 / P2. So the daily
  rules were slightly wrong even before cost, and the H4 rule's gross is about 1/7 to 1/12 of cost.
- Phase 3: write-up docs/test-results/majors-trend-h4-d1.md, README entry, plan moved to done.
