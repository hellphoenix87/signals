# USDJPY M1: clock-time slots and tick microstructure (pre-registered)

Status: done (branch `usdjpy-clock-micro`, off master; written 2026-12-11, MVP/POC mode)

## Goal

Every M1 entry hypothesis so far was a price-derived indicator on closed candles (MACD, SMA, RSI, KAMA,
Keltner, Bollinger, ...). All failed against costs. This plan tests two things that are NOT indicators, on
USDJPY, once, with every slot, feature, window and bar fixed below before any outcome is computed:

- **A. Clock-time slots**: does USDJPY drift in a consistent direction at specific, structurally motivated
  times (fixings, session opens, US data time, month-end)?
- **B. Tick microstructure**: do features of the last 60 s of ticks (which candles discard) predict the next
  1-5 minutes?

A pass earns a production-code run (live objects, spread-wait entry, live exits), not a verdict. If both
fail, USDJPY M1 research stops here and is not re-proposed.

## Data (verified 2026-12-11, read-only investor login)

- USDJPY M1 bars from 2010; ticks complete on every sampled weekday 2021-01 .. 2026-12 (36k-570k/day; only
  gap seen: Christmas 2024).
- Analysis range: **2021-01-04 .. 2026-11-30**. **2026-12-01 onward is reserved untouched** for a
  forward check of anything that passes.
- Spread regime varies a lot (zero-spread entries only in 2021-22 and 2026-06..10; 1.8-2.1 pip in
  2025-03-26..2025-08; ~0.4 pip otherwise). Direction effects are measured regardless; **cost is applied
  from the spread actually present** (below).
- Disclosure: these years were already spent on *signal* hypotheses (H1-H3, development run 1) and the
  coarse 08-18 UTC hours finding. No clock-slot or microstructure outcome has been looked at.

## Costs (the same for every hypothesis)

A trade in the hypothesised direction enters at the ask (buy) / bid (sell) and is judged at the exit bid/ask,
i.e. pays the actual spread at entry and at exit, plus **0.09 pip slippage per trade** (EURUSD's measured
value; not measured for USDJPY -- an assumption). Pip = 0.01.

## A. Clock-time slots

Times are **local clock times** converted with `zoneinfo` (DST-correct): Tokyo (no DST), London, New York.
Weekdays only, skipping days where the slot's first or last M1 bar is missing. Return = close of the last
bar minus open of the first bar of the window, from M1 bars, entered/exited at the next-bar prices with the
costs above (spread from the bar `spread` field).

| id | slot (window) | rationale |
|---|---|---|
| C1 | Tokyo 09:40 -> 09:55 | drift into the Tokyo 09:55 fixing |
| C2 | Tokyo 09:55 -> 10:10 | post-fix unwind |
| C3 | London 08:00 -> 08:15 | London open |
| C4 | New York 08:30 -> 08:45 | US data release time |
| C5 | London 15:30 -> 16:00 | drift into the London 16:00 fix |
| C6 | London 15:30 -> 16:00, **last 3 business days of the month only** | month-end rebalancing flow |

Six slots, one window each, no other window length or offset is tried.

**Procedure.** Tune period 2021-01-04 .. 2023-12-31; holdout 2024-01-01 .. 2026-11-30.
1. Direction of each slot = sign of its mean return in the tune period; a slot is **nominated** only if its
   tune |t| >= 2.0 (otherwise it is dropped untested).
2. A nominated slot is judged on the holdout only, trading its fixed direction every day it applies.

**Bar (per nominated slot, judged once):** holdout mean **net** pips/trade > 0 after costs, AND one-sided
t >= 2.4 (Bonferroni for 6 slots at 5%), AND net positive in >= 60% of the holdout calendar quarters that
have >= 20 trades (the holdout spans 11 quarters).

## B. Tick microstructure

Run on the 12 fixed 28-day USDJPY windows from the usdjpy-test plan (2021-04-06, 2021-10-05, 2022-04-05,
2022-10-04, 2023-04-04, 2023-10-03, 2024-04-02, 2024-10-01, 2025-04-01, 2025-10-07, 2026-04-07,
2026-08-04). Tune windows = the first six, holdout = the last six. 2025-04-01 (1.8 pip spread regime) is
reported but excluded from the bar, as before. London/NY hours only (08-18 UTC, DST-correct).

Sample points: every M1 candle close. Features from the ticks in the 60 s before the close:

| id | feature |
|---|---|
| M1 | tick count |
| M2 | tick-direction imbalance: (up-ticks - down-ticks) / (up + down), on mid |
| M3 | spread change: last spread minus first spread of the minute (points) |
| M4 | update acceleration: ticks in the last 15 s x 3 / ticks in the prior 45 s |

Outcome: signed mid return over the next **300 s** (single horizon; 60 s reported, not judged).

**Procedure.** Per feature, in the tune windows compute the Spearman correlation with the outcome; a feature
is nominated if pooled |rho| >= 0.02 and its sign is the same in >= 5 of 6 tune windows. Trade direction =
sign of tune rho, applied to the **top decile** of the feature (by the tune-period decile cut-off).

**Bar (per nominated feature, judged once on the holdout):** top-decile net pips/trade > 0 after costs with
the entry gate "first tick with spread <= 5 points within 15 s" (the usdjpy-test gate), AND t >= 2.4, AND net
positive in >= 4 of the 5 usable holdout windows, AND the edge over the same-tick random direction > 0.

## Phases

### Phase 1: Data and harness
- `scripts/usdjpy_clock_micro.py`: M1 bars (with spread) cache for the analysis range, tick pull per window
  (cached under `backtest_results/`), the slot and feature definitions exactly as above.
- Acceptance: re-running reproduces the same numbers (windows pinned by date); a printed sanity table of
  slot counts (days per slot) and feature coverage per window. No outcome is evaluated against the bar yet.

### Phase 2: Run A and B once
- One run, results written to the QA section unchanged. No slot, window, feature or threshold is changed
  after seeing results; a change would need a new, separately registered plan.

### Phase 3: Verdict and write-up
- `docs/test-results/usdjpy-clock-micro.md` (what was tested, all numbers, pass/fail per slot/feature),
  update `docs/test-results/README.md`, move this plan to `docs/plans/done/`.
- Anything that passes: a production-code run (live objects, spread-wait, live exits) on the holdout windows
  and then the reserved 2026-12 forward sample; nothing is added to `Config.SYMBOLS` here.
- Everything fails: record it and stop USDJPY M1 research.
- One PR at the end, the user merges.

## QA
- Phase 1 (harness `scripts/usdjpy_clock_micro.py`; coverage/sanity only, no outcome evaluated; caches in
  `backtest_results/`): re-run from the caches prints identical tables.
  - M1 bars 2,201,497, 2021-01-04 .. 2026-11-30 UTC (2026-12 never fetched).
  - Slot days (both boundary bars present): C1 1531, C2 1530, C3 1532, C4 1532, C5 1532, C6 213 (tune ~777 /
    holdout ~754; C6 108 / 105), roughly 258-260 per full year.
  - Timezone check on activity only: London 08:00 bar tick volume is 1.72x the prior 15 min in winter and
    1.73x in summer, so broker -> UTC -> local conversion is DST-correct. Volume by UTC hour peaks 13-14
    (NY) and 7-8 (London), troughs 21-22.
  - Microstructure windows (13,200 London/NY closes each): features present on 99.9-100% of closes; gated
    entry (spread <= 5 pts within 15 s) 94-100% in 2021-22, 2024-10, 2025-10, 2026; 53.6% in 2023-10,
    68.1% in 2024-04, 0.1% in 2025-04 (excluded from the bar, as registered).
  - Caveat: C6 holiday handling is Mon-Fri only (holidays ignored); M1 `spread` is the bar's recorded spread.
- Phase 3: write-up docs/test-results/usdjpy-clock-micro.md, README entry, plan moved to done.
- Phase 2 (run once, `scripts/usdjpy_clock_micro_run.py`, raw output `backtest_results/usdjpy_clock_micro_phase2.txt`):
  **nothing passes.**

  A. Clock slots (tune 2021-23 sets the direction; holdout 2024-26-11 judged, bar: net > 0, one-sided t >= 2.4,
  >= 60% of holdout quarters positive):

  | slot | tune mean gross (pip), t | nominated | holdout net pip/trade, t | quarters + | verdict |
  |---|---|---|---|---|---|
  | C1 Tokyo 09:40-09:55 | +1.441, +3.95 (BUY) | yes | +0.246, +0.61 (n=754) | 58% | FAIL |
  | C2 Tokyo 09:55-10:10 | -1.768, -5.24 (SELL) | yes | +0.722, +1.77 (n=753) | 58% | FAIL |
  | C3 London 08:00-08:15 | -0.716, -2.06 (SELL) | yes | -0.012, -0.03 (n=754) | 42% | FAIL |
  | C4 NY 08:30-08:45 | +0.586, +0.72 | no | -- | -- | dropped |
  | C5 London 15:30-16:00 | +0.282, +0.53 | no | -- | -- | dropped |
  | C6 month-end 15:30-16:00 | +0.334, +0.18 (n=108) | no | -- | -- | dropped |

  B. Microstructure (tune = first 6 windows, nominate if pooled |rho| >= 0.02 and sign agrees in >= 5/6):

  | feature | tune pooled rho (300 s) | sign agreement | verdict |
  |---|---|---|---|
  | M1 tick count | +0.0170 | 4/6 | dropped |
  | M2 tick imbalance | -0.0114 | 6/6 | dropped (|rho| < 0.02) |
  | M3 spread change | -0.0028 | 3/6 | dropped |
  | M4 update acceleration | -0.0001 | 4/6 | dropped |

  60 s horizon (reported only): tune/holdout rho M1 +0.011/+0.001, M2 -0.005/-0.014, M3 +0.000/-0.006,
  M4 +0.005/+0.004. No holdout test ran for B because no feature was nominated.

  Cost model notes: slot costs use the M1 bar `spread` field (buy pays the first bar's spread, sell the last
  bar's) + 0.09 pip; B uses the full entry spread (half in, half out) + 0.09 pip, with random-direction gross
  edge taken as exactly 0.
