# USDJPY: does an H4 or daily trend predict the next 4-16 hours? (pre-registered)

Status: todo (written 2026-12-22, MVP/POC mode). Nothing has been run; no outcome has been computed.

## Goal

The M1 work failed on costs: effects were a few hundredths of a pip against a cost of about 0.09 pip or more.
Holding for hours makes cost small relative to the move. This plan asks one question, once: **does a plain
price trend on H4 or D1 predict the next few hours of USDJPY, net of cost, well enough to be worth running?**

## Expected result: most likely a fail

- The pace bar below (drawdown <= 52 weeks of average profit) needs an annual Sharpe of roughly 1.6 over this
  span. That is unusual for a single-pair trend rule.
- Power is limited: over 15.9 years an annual Sharpe of 0.5 gives t of about 2.0, just under the bar.

So a pass would mean an unusually strong effect, and a fail does **not** show that no trend effect exists. It
shows there is none here that is worth running on its own.

## Data

- USDJPY D1 and H4 bars from MT5 (read-only investor login), bars in broker time (Europe/Athens).
- Outcomes: 2011-01-03 .. 2026-11-30. 2010 is indicator warm-up only. Before 2011 the recorded spread looks
  like a placeholder (flat 30-50 points), so it is not used.
- **2026-12-01 onward is not fetched** (reserved forward sample).
- Two periods, judged separately: **P1 = 2011-2020**, **P2 = 2021 .. 2026-11**.
- Disclosure: 2015-2020 USDJPY was used by the M5-H1 cross-timeframe screen, and 2021-2026 by the M1 work;
  2011-2014 is untouched. No H4/daily trend outcome has been looked at. The broad path of USDJPY (a large
  yen fall from 2021) is public knowledge, which flatters trend rules in P2; hence the drift adjustment and
  the requirement to pass in P1 too.

## Hypotheses (textbook parameters, no tuning, no other variants)

| id | direction | entry | exit |
|---|---|---|---|
| T1 | sign(D1 close[d-1] - D1 close[d-21]) | open of day d's 04:00 H4 bar | close of the 16:00 H4 bar (20:00) |
| T2 | D1 EMA20 above (buy) / below (sell) D1 EMA50, closes through d-1 | same | same |
| T3 | sign(H4 close[b-1] - H4 close[b-31]), b-1 = last completed bar | open of bar b, b opening 04/08/12/16 | close of bar b |

A zero sign means no trade. Nothing is held past 20:00 broker time, so there is no swap and no entry or exit
at the rollover, where spreads spike.

## Costs

A buy pays the entry bar's spread, a sell pays the exit bar's spread. Spread = max(recorded bar spread,
0.5 pip), because the recorded value is often 0. Plus 0.09 pip slippage (EURUSD's measured value, an
assumption for USDJPY). Pip = 0.01.

## Bar (per hypothesis; every line must hold)

1. Mean net pips per trade > 0 in P1 **and** in P2.
2. Edge over drift > 0 in P1 and in P2: mean(s x r) - mean(s) x mean(r), with s the signal direction and r
   the gross move over the same trade. This removes what a fixed long or short bias would have earned.
3. Pooled 2011-2026 one-sided t >= 2.13 (3 hypotheses at 5%), computed on **daily** net totals so T3's
   same-day trades are not counted as independent.
4. **Pace:** maximum drawdown of the cumulative daily net <= 52 x the mean weekly net.

Reported, not judged: trades per week, net pips per trade, $ per week at a size where one standard deviation
of a day's result is $10 (1% of the $1,000 sizing basis), drawdown in weeks of profit, and a yearly table.

The 52-week line is a proposal based on the rejected M5 fade (about 57 weeks). It can be changed before the
run, not after.

## Phases

### Phase 1: Harness
- `scripts/usdjpy_trend_h4_d1.py`: fetch and cache the bars, build T1-T3 exactly as above.
- Acceptance: prints bar and trade counts per year and the share of days skipped for a missing bar. No
  return, P&L or correlation is printed.

### Phase 2: Run once
- Results go to the QA section unchanged. No hypothesis, parameter, period or bar changes after seeing them.

### Phase 3: Verdict
- `docs/test-results/usdjpy-trend-h4-d1.md`, a README entry, plan moved to `docs/plans/done/`, PR for the
  user to merge.
- A pass earns a production-code run and then a forward demo, not a live setting.
- A fail ends price-only signal research on USDJPY. News logging or pooling several pairs would be a new,
  separate decision.

This is a candle-based screen, not production code.

## QA
(filled in as the phases run)
