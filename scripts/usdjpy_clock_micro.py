"""USDJPY M1: clock-time slots and tick microstructure -- Phase 1 harness.

Plan: docs/plans/todo/usdjpy-clock-micro.md (pre-registered; slots, features, windows and bars are fixed
there). This file holds the exact definitions and the data caches. Phase 1 only fetches, caches and prints
COVERAGE / sanity tables. It deliberately prints no return, correlation or P&L: the outcome functions
(`slot_trades`, `micro_frame`) exist but are only called from Phase 2.

Usage:
    python scripts/usdjpy_clock_micro.py            # fetch (cached) + print the Phase 1 sanity tables
    python scripts/usdjpy_clock_micro.py --refetch  # ignore the caches

Time conventions: MT5 timestamps are broker-labelled (the server wall clock, Config.BROKER_TIMEZONE =
Europe/Athens, labelled as if it were UTC). `broker_to_utc` converts DST-correctly. Ticks stay in
broker-labelled milliseconds; only candle closes are converted when an UTC hour is needed.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import MetaTrader5 as mt5
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.config.settings import Config  # noqa: E402

SYMBOL = "USDJPY"
PIP = 0.01
POINT = 0.001                      # 1 pip = 10 points
SLIPPAGE_PIPS = 0.09               # EURUSD's measured value, an ASSUMPTION for USDJPY (plan: Costs)
BROKER_TZ = ZoneInfo(getattr(Config, "BROKER_TIMEZONE", None) or "Europe/Athens")

# Analysis range (plan: Data). 2026-12-01 onward is reserved untouched -- never fetched here.
RANGE_START = dt.datetime(2021, 1, 4)
RANGE_END = dt.datetime(2026, 12, 1)     # exclusive
TUNE_END = dt.datetime(2024, 1, 1)       # tune < TUNE_END <= holdout

CACHE = ROOT / "backtest_results"
M1_CACHE = CACHE / "usdjpy_m1_2021_2026.pkl"
REFETCH = "--refetch" in sys.argv

# ---- A. clock-time slots (plan table; one window each, nothing else is tried) -----------------------
TZ = {"tokyo": ZoneInfo("Asia/Tokyo"), "london": ZoneInfo("Europe/London"), "ny": ZoneInfo("America/New_York")}
SLOTS = {  # id: (tz, start HH:MM, end HH:MM, month_end_only)
    "C1": ("tokyo", "09:40", "09:55", False),
    "C2": ("tokyo", "09:55", "10:10", False),
    "C3": ("london", "08:00", "08:15", False),
    "C4": ("ny", "08:30", "08:45", False),
    "C5": ("london", "15:30", "16:00", False),
    "C6": ("london", "15:30", "16:00", True),   # last 3 business days (Mon-Fri; holidays ignored)
}

# ---- B. microstructure (plan) ----------------------------------------------------------------------
WINDOWS = ["2021-04-06", "2021-10-05", "2022-04-05", "2022-10-04", "2023-04-04", "2023-10-03",
           "2024-04-02", "2024-10-01", "2025-04-01", "2025-10-07", "2026-04-07", "2026-08-04"]
TUNE_WINDOWS, HOLDOUT_WINDOWS = WINDOWS[:6], WINDOWS[6:]
EXCLUDED_FROM_BAR = {"2025-04-01"}       # 1.8 pip spread regime: reported, not judged
WINDOW_DAYS = 28
GATE_POINTS, GATE_WAIT_S = 5.0, 15.0     # first tick with spread <= 5 points within 15 s
LOOKBACK_S, HORIZON_S = 60, 300
LDN_NY_UTC = range(8, 18 + 1)            # 08-18 UTC (DST-correct via broker_to_utc)


def mt5_init() -> None:
    """Initialise MT5 with the read-only investor login from .env if present (values never printed)."""
    env: dict[str, str] = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    if env.get("INVESTOR") and env.get("LOGIN") and env.get("SERVER"):
        ok = mt5.initialize(path=env.get("MT5_PATH") or None, login=int(env["LOGIN"]),
                            password=env["INVESTOR"], server=env["SERVER"])
    else:
        ok = mt5.initialize()
    if not ok:
        raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
    mt5.symbol_select(SYMBOL, True)


def broker_to_utc(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Broker-labelled naive timestamps -> tz-aware UTC. Ambiguous/nonexistent DST instants become NaT."""
    return idx.tz_localize(BROKER_TZ, ambiguous="NaT", nonexistent="NaT").tz_convert("UTC")


# ---- data --------------------------------------------------------------------------------------------
def load_m1() -> pd.DataFrame:
    """M1 bars (bid-based) with the per-bar `spread` field (points). Index = UTC; cached."""
    if M1_CACHE.exists() and not REFETCH:
        return pd.read_pickle(M1_CACHE)
    mt5_init()
    parts, t = [], RANGE_START - dt.timedelta(days=2)
    stop = RANGE_END + dt.timedelta(days=1)       # margin for the broker/UTC offset; trimmed below
    while t < stop:
        e = min(t + dt.timedelta(days=31), stop)
        r = mt5.copy_rates_range(SYMBOL, mt5.TIMEFRAME_M1, t, e)
        if r is not None and len(r):
            parts.append(pd.DataFrame(r))
        t = e
    mt5.shutdown()
    df = pd.concat(parts).drop_duplicates("time").sort_values("time")
    df.index = pd.to_datetime(df["time"], unit="s")           # broker-labelled naive
    utc = broker_to_utc(df.index)
    df = df[["open", "high", "low", "close", "tick_volume", "spread"]].copy()
    df.index = utc
    df = df[~df.index.isna()]
    df = df[(df.index >= pd.Timestamp(RANGE_START, tz="UTC")) & (df.index < pd.Timestamp(RANGE_END, tz="UTC"))]
    CACHE.mkdir(exist_ok=True)
    df.to_pickle(M1_CACHE)
    return df


def tick_cache(start_s: str) -> Path:
    return CACHE / f"usdjpy_ticks_{start_s}.npz"


def load_ticks(start_s: str) -> dict[str, np.ndarray]:
    """Ticks for one 28-day window (+1 day lookahead), broker-labelled ms. Cached as .npz."""
    p = tick_cache(start_s)
    if p.exists() and not REFETCH:
        z = np.load(p)
        return {k: z[k] for k in z.files}
    mt5_init()
    start = dt.datetime.fromisoformat(start_s)
    end = start + dt.timedelta(days=WINDOW_DAYS + 1)
    assert end <= RANGE_END, "window runs into the reserved forward sample"
    chunks, t = [], start - dt.timedelta(hours=1)
    while t < end:
        e = min(t + dt.timedelta(days=1), end)
        k = mt5.copy_ticks_range(SYMBOL, t, e, mt5.COPY_TICKS_ALL)
        if k is not None and len(k):
            chunks.append(pd.DataFrame(k)[["time_msc", "bid", "ask"]])
        t = e
    mt5.shutdown()
    d = pd.concat(chunks).drop_duplicates().sort_values("time_msc")
    out = {"time_msc": d.time_msc.to_numpy(np.int64), "bid": d.bid.to_numpy(float), "ask": d.ask.to_numpy(float)}
    CACHE.mkdir(exist_ok=True)
    np.savez(p, **out)
    return out


# ---- A. slot definitions -----------------------------------------------------------------------------
def _last_business_days(year: int, month: int, n: int = 3) -> set[dt.date]:
    d = (dt.date(year + (month == 12), month % 12 + 1, 1)) - dt.timedelta(days=1)
    out: list[dt.date] = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return set(out)


def slot_days(m1: pd.DataFrame, slot_id: str) -> pd.DataFrame:
    """One row per weekday the slot applies to AND both boundary bars exist.

    Columns: date (local), t0/t1 (UTC first/last bar), plus the bars' prices and spreads. Outcome-free
    (prices are carried only so `slot_trades` can use them in Phase 2).
    """
    tzn, hs, he, month_end_only = SLOTS[slot_id]
    tz = TZ[tzn]
    h0, m0 = map(int, hs.split(":"))
    h1, m1_ = map(int, he.split(":"))
    first_local, last_local = dt.time(h0, m0), dt.time(h1, m1_)
    rows = []
    d = RANGE_START.date()
    while d < RANGE_END.date():
        if d.weekday() < 5 and (not month_end_only or d in _last_business_days(d.year, d.month)):
            t0 = pd.Timestamp(dt.datetime.combine(d, first_local), tz=tz).tz_convert("UTC")
            # last bar of the window = the bar opening one minute before the window end
            t1 = pd.Timestamp(dt.datetime.combine(d, last_local), tz=tz).tz_convert("UTC") - pd.Timedelta(minutes=1)
            if t0 in m1.index and t1 in m1.index:
                a, b = m1.loc[t0], m1.loc[t1]
                rows.append({"date": d, "t0": t0, "t1": t1, "open0": a.open, "close1": b.close,
                             "spread0": a.spread, "spread1": b.spread})
        d += dt.timedelta(days=1)
    return pd.DataFrame(rows)


def slot_trades(m1: pd.DataFrame, slot_id: str, direction: int) -> pd.DataFrame:
    """PHASE 2 ONLY. Net pips per slot-day trading `direction` (+1 buy / -1 sell).

    M1 bars are bid-based: a buy enters at the ask (bid + spread of the first bar) and exits at the bid; a
    sell enters at the bid and exits at the ask (bid + spread of the last bar). Plus SLIPPAGE_PIPS.
    """
    d = slot_days(m1, slot_id)
    if d.empty:
        return d
    gross = (d.close1 - d.open0) / PIP * direction
    spread_pips = np.where(direction > 0, d.spread0, d.spread1) * POINT / PIP
    d["net_pips"] = gross - spread_pips - SLIPPAGE_PIPS
    d["period"] = np.where(d.t0 < pd.Timestamp(TUNE_END, tz="UTC"), "tune", "holdout")
    return d


# ---- B. microstructure definitions -------------------------------------------------------------------
def m1_closes(m1: pd.DataFrame, start_s: str) -> pd.DatetimeIndex:
    """UTC candle-close times inside the window, London/NY hours only."""
    start = pd.Timestamp(start_s, tz="UTC")
    end = start + pd.Timedelta(days=WINDOW_DAYS)
    idx = m1.index[(m1.index >= start) & (m1.index < end)]
    closes = idx + pd.Timedelta(minutes=1)
    return closes[(closes.dayofweek < 5) & closes.hour.isin(LDN_NY_UTC)]


def micro_frame(ticks: dict[str, np.ndarray], closes_utc: pd.DatetimeIndex) -> pd.DataFrame:
    """Features M1-M4, the gated entry and the 300 s outcome per candle close.

    Features use only ticks in [close-60 s, close). Entry = first tick in [close, close+15 s] with spread
    <= GATE_POINTS (NaN if none). Outcome (PHASE 2 ONLY) = mid at close+entry+300 s minus mid at entry, in pips.
    """
    tm, bid, ask = ticks["time_msc"], ticks["bid"], ticks["ask"]
    mid = (bid + ask) / 2.0
    spr = (ask - bid) / POINT
    dm = np.diff(mid, prepend=mid[0])
    cum_up = np.concatenate([[0], np.cumsum(dm > 0)])
    cum_dn = np.concatenate([[0], np.cumsum(dm < 0)])

    # closes_utc -> broker-labelled ms (tick clock): UTC instant -> Athens wall clock -> naive ms
    wall = closes_utc.tz_convert(BROKER_TZ).tz_localize(None)
    close_ms = ((wall - pd.Timestamp("1970-01-01")) // pd.Timedelta(milliseconds=1)).to_numpy(np.int64)

    i_close = np.searchsorted(tm, close_ms, side="left")
    i_60 = np.searchsorted(tm, close_ms - LOOKBACK_S * 1000, side="left")
    i_15 = np.searchsorted(tm, close_ms - 15_000, side="left")
    n60, n15, n45 = i_close - i_60, i_close - i_15, i_15 - i_60
    up = cum_up[i_close] - cum_up[i_60]
    dn = cum_dn[i_close] - cum_dn[i_60]
    ok = (n60 >= 2) & (i_close < len(tm))
    with np.errstate(divide="ignore", invalid="ignore"):
        f = pd.DataFrame({
            "close_utc": closes_utc,
            "m1_ticks": np.where(ok, n60, np.nan),
            "m2_imbalance": np.where(ok & ((up + dn) > 0), (up - dn) / (up + dn), np.nan),
            "m3_spread_chg": np.where(ok, spr[np.minimum(i_close, len(tm)) - 1] - spr[np.minimum(i_60, len(tm) - 1)], np.nan),
            "m4_accel": np.where(ok & (n45 > 0), n15 * 3.0 / n45, np.nan),
        })
    # gated entry within 15 s, then the 300 s outcome from that tick
    i_end = np.searchsorted(tm, close_ms + int(GATE_WAIT_S * 1000), side="right")
    entry = np.full(len(f), -1, dtype=np.int64)
    for k in range(len(f)):
        if i_close[k] < i_end[k] <= len(tm):
            hit = np.flatnonzero(spr[i_close[k]:i_end[k]] <= GATE_POINTS)
            if len(hit):
                entry[k] = i_close[k] + hit[0]
    f["entry_ok"] = entry >= 0
    j = np.searchsorted(tm, np.where(entry >= 0, tm[np.maximum(entry, 0)], 0) + HORIZON_S * 1000, side="right") - 1
    valid = (entry >= 0) & (j < len(tm)) & (j > entry)
    f["entry_spread_pts"] = np.where(entry >= 0, spr[np.maximum(entry, 0)], np.nan)
    f["outcome_pips"] = np.where(valid, (mid[np.minimum(j, len(tm) - 1)] - mid[np.maximum(entry, 0)]) / PIP, np.nan)
    return f


# ---- Phase 1 output: coverage / sanity only (no returns, no correlations) -----------------------------
def sanity() -> None:
    m1 = load_m1()
    print(f"M1 bars: {len(m1):,}  {m1.index[0]} -> {m1.index[-1]}  (UTC)")
    exp = m1.groupby(m1.index.year).size()
    print("bars per year:", {int(k): int(v) for k, v in exp.items()})

    print("\nSlot coverage (days per slot; both boundary bars present):")
    rows = []
    for sid in SLOTS:
        d = slot_days(m1, sid)
        by = d.groupby(pd.to_datetime(d.date).dt.year).size() if len(d) else pd.Series(dtype=int)
        tune = int((d.t0 < pd.Timestamp(TUNE_END, tz="UTC")).sum()) if len(d) else 0
        rows.append({"slot": sid, "days": len(d), "tune": tune, "holdout": len(d) - tune,
                     **{str(y): int(by.get(y, 0)) for y in range(2021, 2027)}})
    print(pd.DataFrame(rows).to_string(index=False))

    # Timezone check on ACTIVITY only (tick_volume), never on returns: the London-open bar (08:00 local)
    # should be busier than the 15 minutes before it in BOTH DST states if broker->UTC->local is right.
    print("\nDST check (mean tick_volume, London 08:00 bar vs 07:45-07:59 bars):")
    tz = TZ["london"]
    for label, months in (("winter (Dec-Feb)", (12, 1, 2)), ("summer (Jun-Aug)", (6, 7, 8))):
        ratios = []
        for d in pd.date_range(RANGE_START, RANGE_END - pd.Timedelta(days=1), freq="B"):
            if d.month not in months:
                continue
            t0 = pd.Timestamp(dt.datetime.combine(d.date(), dt.time(8, 0)), tz=tz).tz_convert("UTC")
            pre = m1.loc[t0 - pd.Timedelta(minutes=15): t0 - pd.Timedelta(minutes=1), "tick_volume"]
            if t0 in m1.index and len(pre) >= 10 and pre.mean() > 0:
                ratios.append(m1.at[t0, "tick_volume"] / pre.mean())
        print(f"  {label}: median ratio {np.median(ratios):.2f} over {len(ratios)} days")

    print("\nMean M1 tick_volume by UTC hour (expect a trough ~21-23 and a peak ~13-15):")
    print(m1.groupby(m1.index.hour).tick_volume.mean().round(0).astype(int).to_dict())

    print("\nMicrostructure windows (ticks cached; London/NY candle closes):")
    out = []
    for w in WINDOWS:
        tk = load_ticks(w)
        cl = m1_closes(m1, w)
        f = micro_frame(tk, cl)
        feat = f[["m1_ticks", "m2_imbalance", "m3_spread_chg", "m4_accel"]].notna().all(axis=1)
        out.append({"window": w, "role": "tune" if w in TUNE_WINDOWS else "holdout" + ("*" if w in EXCLUDED_FROM_BAR else ""),
                    "ticks": len(tk["time_msc"]), "closes": len(f), "features_ok%": round(100 * feat.mean(), 1),
                    "gated_entry%": round(100 * f.entry_ok.mean(), 1),
                    "outcome_ok%": round(100 * f.outcome_pips.notna().mean(), 1)})
    print(pd.DataFrame(out).to_string(index=False))
    print("\n(* = excluded from the bar: 1.8 pip spread regime.) No outcomes were evaluated against any bar.")


if __name__ == "__main__":
    sanity()
