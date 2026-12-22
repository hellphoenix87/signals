"""Seven majors, H4/D1 trend rules -- candle screen, not production code.

Plan: docs/plans/todo/majors-trend-h4-d1.md (pre-registered: rules, pairs, costs and bar are fixed there).

Usage:
    python scripts/majors_trend_h4_d1.py          # Phase 1: fetch/cache, print bar and trade counts only
    python scripts/majors_trend_h4_d1.py --run    # Phase 2: the one judged run
    add --refetch to ignore the bar caches
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import usdjpy_clock_micro as h  # noqa: E402  (MT5 login from .env, cache folder)

# pair: spread floor in pips (plan: Costs)
PAIRS = {"EURUSD": 0.5, "USDJPY": 0.5, "AUDUSD": 0.8, "GBPUSD": 1.0, "USDCHF": 1.0, "USDCAD": 1.0, "NZDUSD": 1.2}
RULES = ("T1", "T2", "T3")
SLIPPAGE_PIPS = 0.09
FETCH_START = dt.datetime(2010, 1, 1)
OUT_START = pd.Timestamp("2011-01-03")
END = pd.Timestamp("2026-12-01")          # exclusive; 2026-12 onward is reserved
P2_START = pd.Timestamp("2021-01-01")
T_BAR, BREADTH_BAR, PACE_WEEKS, ROLL_WEEKS = 2.13, 5, 52, 104
SNB_DAY = pd.Timestamp("2015-01-15")
REFETCH = "--refetch" in sys.argv


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("JPY") else 0.0001


def load(pair: str, name: str) -> pd.DataFrame:
    """D1 or H4 bars, broker-labelled time index, cached."""
    path = h.CACHE / f"majors_{pair}_{name}.pkl"
    if path.exists() and not REFETCH:
        return pd.read_pickle(path)
    h.mt5_init()
    mt5.symbol_select(pair, True)
    tf = {"D1": mt5.TIMEFRAME_D1, "H4": mt5.TIMEFRAME_H4}[name]
    r = mt5.copy_rates_range(pair, tf, FETCH_START, END.to_pydatetime())
    mt5.shutdown()
    d = pd.DataFrame(r)
    d.index = pd.to_datetime(d["time"], unit="s")
    d = d[d.index < END][["open", "high", "low", "close", "spread"]]
    h.CACHE.mkdir(exist_ok=True)
    d.to_pickle(path)
    return d


def daily_inputs(d1: pd.DataFrame) -> pd.DataFrame:
    """Per D1 bar d: T1/T2 direction and ATR20, all from bars ending d-1."""
    c = d1.close
    prev = c.shift(1)
    tr = pd.concat([d1.high - d1.low, (d1.high - prev).abs(), (d1.low - prev).abs()], axis=1).max(axis=1)
    out = pd.DataFrame(index=d1.index)
    out["atr"] = tr.rolling(20).mean().shift(1)
    out["T1"] = np.sign(c - c.shift(20)).shift(1)
    out["T2"] = np.sign(c.ewm(span=20, adjust=False).mean() - c.ewm(span=50, adjust=False).mean()).shift(1)
    return out


def trades_for(pair: str) -> tuple[pd.DataFrame, dict]:
    """All T1-T3 trades of one pair (ATR units), plus coverage counts."""
    d1, h4 = load(pair, "D1"), load(pair, "H4")
    days = daily_inputs(d1)
    days = days[days.index >= OUT_START]
    pip, floor = pip_size(pair), PAIRS[pair]
    point = pip / 10

    # T1 / T2: enter at the open of the 04:00 H4 bar, exit at the close of the 16:00 H4 bar
    e = h4.reindex(days.index + pd.Timedelta(hours=4))
    x = h4.reindex(days.index + pd.Timedelta(hours=16))
    e.index, x.index = days.index, days.index
    have = e.open.notna() & x.close.notna()
    frames = []
    for rule in ("T1", "T2"):
        frames.append(pd.DataFrame({"rule": rule, "date": days.index, "s": days[rule], "atr": days.atr,
                                    "entry": e.open, "exit": x.close, "spr_in": e.spread, "spr_out": x.spread}))

    # T3: each H4 bar b opening 04/08/12/16, direction from close[b-1] - close[b-31]
    sig = np.sign(h4.close.shift(1) - h4.close.shift(31))
    b = h4[h4.index.hour.isin((4, 8, 12, 16)) & (h4.index >= OUT_START)]
    day = b.index.normalize()
    frames.append(pd.DataFrame({"rule": "T3", "date": day, "s": sig.reindex(b.index).to_numpy(),
                                "atr": days.atr.reindex(day).to_numpy(), "entry": b.open.to_numpy(),
                                "exit": b.close.to_numpy(), "spr_in": b.spread.to_numpy(),
                                "spr_out": b.spread.to_numpy()}))
    t = pd.concat(frames, ignore_index=True)
    t = t.dropna(subset=["s", "atr", "entry", "exit"])
    t = t[(t.s != 0) & (t.atr > 0)].copy()

    spread = np.maximum(np.where(t.s > 0, t.spr_in, t.spr_out) * point, floor * pip)
    move = t.exit - t.entry
    t["g"] = move / t.atr
    t["net"] = (t.s * move - spread - SLIPPAGE_PIPS * pip) / t.atr
    t["pair"] = pair
    cov = {"days": len(days), "days_missing_bar": int((~have).sum()), "d1_bars": len(d1), "h4_bars": len(h4)}
    return t[["rule", "pair", "date", "s", "g", "net", "atr", "entry"]], cov


def phase1(all_trades: pd.DataFrame, cov: dict) -> None:
    print("Coverage (days = D1 bars from 2011-01-03; missing = no 04:00 or 16:00 H4 bar):")
    for p, c in cov.items():
        print(f"  {p}: D1 {c['d1_bars']}  H4 {c['h4_bars']}  days {c['days']}  "
              f"missing {c['days_missing_bar']} ({100 * c['days_missing_bar'] / c['days']:.2f}%)")
    for rule in RULES:
        t = all_trades[all_trades.rule == rule]
        print(f"\n{rule} trade counts per pair and year:")
        print(t.groupby([t.date.dt.year, "pair"]).size().unstack().to_string())


# ---- Phase 2 -----------------------------------------------------------------------------------------
def max_dd(weekly: np.ndarray) -> float:
    cum = np.concatenate([[0.0], np.cumsum(weekly)])
    return float((np.maximum.accumulate(cum) - cum).max())


def drift_edge(t: pd.DataFrame) -> float:
    """Trade-count-weighted mean over pairs of mean(s*g) - mean(s)*mean(g)."""
    total = 0.0
    for _, p in t.groupby("pair"):
        total += len(p) * ((p.s * p.g).mean() - p.s.mean() * p.g.mean())
    return total / len(t)


def metrics(t: pd.DataFrame) -> dict:
    daily = t.groupby("date").net.sum()
    weekly = daily.resample("W").sum()
    w = weekly.to_numpy()
    rolls = [max_dd(w[i:i + ROLL_WEEKS]) for i in range(len(w) - ROLL_WEEKS + 1)]
    mean_w = float(w.mean())
    p1, p2 = t[t.date < P2_START], t[t.date >= P2_START]
    by_pair = t.groupby("pair").net.sum()
    return {
        "n": len(t), "daily": daily, "weekly": weekly,
        "p1": p1.net.mean(), "p2": p2.net.mean(), "d1": drift_edge(p1), "d2": drift_edge(p2),
        "t": daily.mean() / (daily.std(ddof=1) / np.sqrt(len(daily))),
        "breadth": int((by_pair > 0).sum()),
        "mean_w": mean_w,
        "roll_dd_weeks": float(np.median(rolls) / mean_w) if mean_w > 0 else float("nan"),
        "full_dd_weeks": max_dd(w) / mean_w if mean_w > 0 else float("nan"),
    }


def phase2(all_trades: pd.DataFrame) -> None:
    verdicts = {}
    for rule in RULES:
        t = all_trades[all_trades.rule == rule]
        m = metrics(t)
        checks = {
            "1 net>0 in P1 and P2": m["p1"] > 0 and m["p2"] > 0,
            "2 drift edge>0 in P1 and P2": m["d1"] > 0 and m["d2"] > 0,
            "3 daily t>=2.13": m["t"] >= T_BAR,
            "4 breadth>=5/7": m["breadth"] >= BREADTH_BAR,
            "5 pace<=52 weeks": m["mean_w"] > 0 and m["roll_dd_weeks"] <= PACE_WEEKS,
        }
        verdicts[rule] = all(checks.values())
        days = m["daily"]
        k = 10.0 / days.std(ddof=1)                       # $ per ATR unit so one day's SD = $10
        weeks = len(m["weekly"])
        print("\n" + "=" * 90 + f"\n{rule}: trades {m['n']:,} ({m['n'] / weeks:.1f}/week)\n" + "=" * 90)
        print(f"  net per trade (ATR units)   P1 {m['p1']:+.5f}   P2 {m['p2']:+.5f}")
        print(f"  edge over drift             P1 {m['d1']:+.5f}   P2 {m['d2']:+.5f}")
        print(f"  daily t {m['t']:+.2f}   pairs net positive {m['breadth']}/7   mean week {m['mean_w']:+.4f} ATR units")
        print(f"  rolling 2-year median drawdown {m['roll_dd_weeks']:.0f} weeks of profit; full span "
              f"{m['full_dd_weeks']:.0f} weeks (nan = mean week not positive)")
        print(f"  at day SD = $10: ${m['mean_w'] * k:+.2f}/week; full-span max drawdown "
              f"${max_dd(m['weekly'].to_numpy()) * k:.0f}")
        for name, ok in checks.items():
            print(f"    [{'pass' if ok else 'FAIL'}] {name}")
        print(f"  VERDICT: {'PASS' if verdicts[rule] else 'FAIL'}")

        print("  per pair (net per trade):")
        for pair in PAIRS:
            p = t[t.pair == pair]
            a, b = p[p.date < P2_START], p[p.date >= P2_START]
            # USD value of a 1-ATR move for 1.00 lot: quote USD -> atr*100000, base USD -> also / price
            value = p.atr * 100_000 / (p.entry if pair.startswith("USD") else 1.0)
            print(f"    {pair}: P1 {a.net.mean():+.5f}  P2 {b.net.mean():+.5f}  total {p.net.sum():+8.1f}  "
                  f"median lot at that size {(k / value).median():.4f}")
        yearly = t.groupby(t.date.dt.year).net.sum()
        print("  yearly net (ATR units): " + "  ".join(f"{y}:{v:+.0f}" for y, v in yearly.items()))
        x = metrics(t[t.date != SNB_DAY])
        print(f"  without 2015-01-15 (reported only): net/trade P1 {x['p1']:+.5f} P2 {x['p2']:+.5f}  "
              f"t {x['t']:+.2f}  breadth {x['breadth']}/7")
    print("\nVERDICT per rule:", {r: ("PASS" if v else "FAIL") for r, v in verdicts.items()})


if __name__ == "__main__":
    parts, coverage = [], {}
    for pair in PAIRS:
        tr, coverage[pair] = trades_for(pair)
        parts.append(tr)
    trades = pd.concat(parts, ignore_index=True)
    if "--run" in sys.argv:
        phase2(trades)
    else:
        phase1(trades, coverage)
