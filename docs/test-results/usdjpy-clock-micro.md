# USDJPY M1: clock-time slots and tick microstructure

Date: 2026-12-11. Plan: [`docs/plans/done/usdjpy-clock-micro.md`](../plans/done/usdjpy-clock-micro.md)
(pre-registered; every slot, feature, window and bar was fixed before any outcome was computed).
Verdict: **nothing passes. No clock slot and no tick-microstructure feature produced a net-of-cost edge on the
holdout.** The Tokyo-fixing pair (C1/C2) is the one near-miss and is recorded as a lead, not a result.

## Setup

- Symbol/data: USDJPY, M1 bars (bid-based, with the per-bar `spread` field) 2021-01-04 .. 2026-11-30 and
  ticks for 12 fixed 28-day windows. **2026-12-01 onward was never fetched** (reserved forward sample).
- Tools: `scripts/usdjpy_clock_micro.py` (definitions, caches, coverage tables) and
  `scripts/usdjpy_clock_micro_run.py` (the single Phase 2 run). Raw output:
  `backtest_results/usdjpy_clock_micro_phase2.txt` (local, gitignored).
- Time: MT5 stamps are broker-labelled (Europe/Athens); converted DST-correctly. Check on activity only:
  the London 08:00 bar has 1.72x (winter) / 1.73x (summer) the tick volume of the 15 minutes before it.
- Costs: a trade pays the actual spread plus 0.09 pip slippage. Slippage is EURUSD's measured value --
  **an assumption for USDJPY**. Slot trades use the M1 bar `spread` field (buy pays the first bar's, sell
  the last bar's); microstructure trades use the full entry spread; random direction has zero gross edge.
- Disclosure: these years were already spent on signal hypotheses (H1-H3, development run 1) and on the
  coarse 08-18 UTC hours finding; no slot or microstructure outcome had been looked at.

### A. Clock slots (local times, DST-correct)

Tune 2021-01..2023-12 sets the direction (sign of the mean) and nominates a slot only if tune |t| >= 2.0.
A nominated slot is judged once on 2024-01..2026-11. Bar: holdout net > 0, one-sided t >= 2.4 (6 slots,
5%), and >= 60% of the holdout quarters with >= 20 trades net positive.

### B. Microstructure

12 fixed windows (2021-04-06 .. 2026-08-04); tune = first six, holdout = last six, 2025-04-01 (1.8 pip
spread) excluded from the bar. At each London/NY M1 close, features from the last 60 s of ticks; entry =
first tick within 15 s with spread <= 5 points; outcome = mid move over the next 300 s. A feature is
nominated if pooled tune |rho| >= 0.02 and the sign agrees in >= 5/6 tune windows; judged on its top decile
in the holdout (net > 0, t >= 2.4, >= 4/5 windows positive, gross edge over random > 0).

## Results

### A

| slot | tune mean gross (pip), t | nominated | holdout net pip/trade, t | quarters + | verdict |
|---|---|---|---|---|---|
| C1 Tokyo 09:40-09:55 | +1.441, +3.95 (BUY) | yes | +0.246, +0.61 (n=754) | 58% | FAIL |
| C2 Tokyo 09:55-10:10 | -1.768, -5.24 (SELL) | yes | +0.722, +1.77 (n=753) | 58% | FAIL |
| C3 London 08:00-08:15 | -0.716, -2.06 (SELL) | yes | -0.012, -0.03 (n=754) | 42% | FAIL |
| C4 NY 08:30-08:45 | +0.586, +0.72 | no | -- | -- | dropped |
| C5 London 15:30-16:00 | +0.282, +0.53 | no | -- | -- | dropped |
| C6 month-end 15:30-16:00 | +0.334, +0.18 (n=108) | no | -- | -- | dropped |

### B

| feature | tune pooled rho (300 s) | sign agreement | verdict |
|---|---|---|---|
| M1 tick count | +0.0170 | 4/6 | dropped |
| M2 tick-direction imbalance | -0.0114 | 6/6 | dropped (|rho| < 0.02) |
| M3 spread change | -0.0028 | 3/6 | dropped |
| M4 update acceleration | -0.0001 | 4/6 | dropped |

60 s horizon (reported only): tune/holdout rho M1 +0.011/+0.001, M2 -0.005/-0.014, M3 +0.000/-0.006,
M4 +0.005/+0.004. No feature was nominated, so B's holdout never ran.

## Findings

1. **Tick microstructure carries nothing at M1.** Every feature's |rho| is at most 0.017 on 70,000
   in-hours samples, with unstable signs, and the 60 s read agrees. This matches the earlier result that no
   entry-state feature predicts follow-through (AUC ~0.50).
2. **Most clock slots are noise.** Of six, three were never distinguishable from zero in the tune period; of
   the three that were, none held up in the holdout.
3. **The Tokyo fixing is the one structure.** A pre-fix buy (C1) and a post-fix sell (C2) are opposite legs
   of the same pattern, which is the shape a fixing flow would produce. The tune effects were large (+1.4 /
   -1.8 pip) and the holdout effects shrank to +0.25 / +0.72 net pip per trade. C2's holdout t = 1.77
   would pass an uncorrected one-sided 5% test but not the registered 2.4, and only 58% of holdout quarters
   were positive. The decay from tune to holdout is itself informative: whatever it was, it weakened.
4. **Per the plan's stop rule, USDJPY M1 research ends here.** The fixing is recorded as a lead only.

## What is not claimed

- No claim that the fixing effect is real or absent. The registered test did not confirm it, and the only
  untouched data (2026-12 onward, about three weeks) is far too small to settle a 0.7 pip effect.
- The 0.09 pip slippage is not measured for USDJPY.
- Holidays are not excluded from the month-end slot (Mon-Fri only); the M1 `spread` field is the bar's
  recorded spread, an approximation of the spread at entry.
- One session per slot window was tried; other lengths or offsets were deliberately not explored.

## If the fixing lead is pursued

It needs its own pre-registered plan: Tokyo fix only, a single window pair, a holdout that is genuinely new
(forward demo or the 2026-12+ data once there is enough of it), and a bar set on a realistic gain pace
(dollars per week against drawdown), not trade count.

## Appendix: earlier USDJPY result carried over from the deleted `usdjpy-test` branch

That branch (never merged, last commit 2026-09-26) pre-registered three lab hypotheses on USDJPY and ran them
once. They are recorded here so the result is not lost when the branch is deleted. The lab adaptation
(`scripts/signal_lab.py --symbol=USDJPY`, `--windows=jpy`, `--gate-points`, `--hypotheses`) is **not**
preserved; it lived only on that branch.

- Setup: 12 fixed 28-day windows (2021-04-06 .. 2026-08-04, every ~6 months), London/NY 08-18 UTC, entry =
  first tick with spread <= 5 points within 15 s (the live 0.5-point gate fired on ~0% in 2023-10..2026-04),
  EURUSD slippage reused (stops 0.09 pip past, targets 0.04 pip short; unmeasured for USDJPY).
- Bar, per hypothesis: pooled net pips/trade > 0 after slippage, AND edge over same-tick random > 0, AND net
  positive in >= 2/3 of the windows with >= 50 trades. Judged once.

| hypothesis | trades | win % | net pip/trade | edge vs random | windows net + | verdict |
|---|---|---|---|---|---|---|
| H1 live single-timeframe vote (MACD 1.0 + SMA 5/20 1.0 + RSI(7) 2.5), M1, +3/-3 pip | 32,025 | 47.18 | -0.236 | +0.082 | 1/11 | FAIL |
| H2 KAMA(10,2,30) 3-bar slope + ATR10/ATR100 >= 1.3, M1, +3/-3 pip | 11,558 | 45.93 | -0.311 | +0.012 | 1/11 | FAIL |
| H3 same as H2 on M5 bars, +5/-5 pip | 4,588 | 46.64 | -0.402 | -0.089 | 2/11 | FAIL |
| random direction, M1 ticks, +3/-3 | 132,128 | 46.06 | -0.304 | 0 | 0/11 | -- |
| random direction, M5 ticks, +5/-5 | 26,458 | 47.23 | -0.343 | 0 | 0/11 | -- |

The 2025-04 window (1.8 pip spread regime) gave 7 / 0 / 2 trades and counted as a window with no trades.
The planned H4 arm (the live configuration through `backtest_exit_strategy.py --full-lifecycle` with a 5-point
spread-wait gate on the same 12 windows) was never run. Read together with this report: the live-vote signal
beats random by +0.08 pip at best, below the roughly 0.09 pip slippage plus up to 0.5 pip spread it pays.
