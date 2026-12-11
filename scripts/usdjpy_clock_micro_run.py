"""USDJPY clock/micro -- Phase 2: run A and B ONCE exactly as pre-registered in
docs/plans/todo/usdjpy-clock-micro.md. Definitions live in scripts/usdjpy_clock_micro.py.

Holdout numbers are printed only for slots/features nominated in the tune period.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import usdjpy_clock_micro as h  # noqa: E402

T_BAR = 2.4          # one-sided, Bonferroni for 6 slots / 4 features at 5%
NOMINATE_T = 2.0     # slots: tune |t|
NOMINATE_RHO = 0.02  # features: pooled tune |rho|


def tstat(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 2 and x.std(ddof=1) > 0 else float("nan")


def run_a(m1: pd.DataFrame) -> dict[str, bool]:
    print("=" * 78 + "\nA. CLOCK-TIME SLOTS\n" + "=" * 78)
    verdicts = {}
    for sid, (tz, s, e, me) in h.SLOTS.items():
        d = h.slot_trades(m1, sid, +1)       # +1: used only for the gross series; direction set below
        tune = d[d.period == "tune"]
        gross = (tune.close1 - tune.open0) / h.PIP
        t = tstat(gross.to_numpy())
        direction = 1 if gross.mean() > 0 else -1
        nominated = abs(t) >= NOMINATE_T
        print(f"\n{sid} {tz} {s}-{e}{' month-end' if me else ''}: tune n={len(tune)} mean gross {gross.mean():+.3f} pip "
              f"t={t:+.2f} -> direction {'BUY' if direction > 0 else 'SELL'}, "
              f"{'NOMINATED' if nominated else 'dropped (|t| < 2.0)'}")
        if not nominated:
            verdicts[sid] = False
            continue
        j = h.slot_trades(m1, sid, direction)
        hold = j[j.period == "holdout"].copy()
        hold["q"] = hold.t0.dt.tz_localize(None).dt.to_period("Q")
        qs = hold.groupby("q").net_pips.agg(["count", "mean"])
        qs = qs[qs["count"] >= 20]
        frac = float((qs["mean"] > 0).mean()) if len(qs) else float("nan")
        mean, tt = hold.net_pips.mean(), tstat(hold.net_pips.to_numpy())
        ok = bool(mean > 0 and tt >= T_BAR and len(qs) > 0 and frac >= 0.6)
        print(f"   HOLDOUT n={len(hold)} net {mean:+.3f} pip/trade  t={tt:+.2f} (bar {T_BAR})  "
              f"quarters(>=20 trades)={len(qs)} positive={frac if len(qs) else float('nan'):.0%}  -> {'PASS' if ok else 'FAIL'}")
        verdicts[sid] = ok
    return verdicts


def build_micro(m1: pd.DataFrame, horizon_s: int) -> dict[str, pd.DataFrame]:
    h.HORIZON_S = horizon_s
    out = {}
    for w in h.WINDOWS:
        f = h.micro_frame(h.load_ticks(w), h.m1_closes(m1, w))
        f["window"] = w
        out[w] = f
    return out


FEATS = ["m1_ticks", "m2_imbalance", "m3_spread_chg", "m4_accel"]


def run_b(m1: pd.DataFrame) -> dict[str, bool]:
    print("\n" + "=" * 78 + "\nB. TICK MICROSTRUCTURE (300 s outcome; gated entry)\n" + "=" * 78)
    frames = build_micro(m1, h.HORIZON_S)           # 300 s
    tune = pd.concat([frames[w] for w in h.TUNE_WINDOWS])
    hold_all = pd.concat([frames[w] for w in h.HOLDOUT_WINDOWS if w not in h.EXCLUDED_FROM_BAR])
    verdicts = {}
    for ft in FEATS:
        tv = tune[[ft, "outcome_pips"]].dropna()
        rho, _ = stats.spearmanr(tv[ft], tv.outcome_pips)
        per_w = []
        for w in h.TUNE_WINDOWS:
            x = frames[w][[ft, "outcome_pips"]].dropna()
            per_w.append(stats.spearmanr(x[ft], x.outcome_pips)[0])
        same = sum(np.sign(r) == np.sign(rho) for r in per_w)
        nominated = abs(rho) >= NOMINATE_RHO and same >= 5
        print(f"\n{ft}: tune n={len(tv)} pooled rho {rho:+.4f}; per-window sign agrees in {same}/6 "
              f"({', '.join(f'{r:+.3f}' for r in per_w)}) -> {'NOMINATED' if nominated else 'dropped'}")
        if not nominated:
            verdicts[ft] = False
            continue
        direction = 1 if rho > 0 else -1
        cut = tune[ft].dropna().quantile(0.90)
        sel = hold_all[(hold_all[ft] >= cut) & hold_all.outcome_pips.notna()].copy()
        cost = sel.entry_spread_pts * h.POINT / h.PIP + h.SLIPPAGE_PIPS     # full entry spread (half in, half out)
        gross = direction * sel.outcome_pips
        sel["net"] = gross - cost
        wins = sel.groupby("window").net.agg(["count", "mean"]).reindex(
            [w for w in h.HOLDOUT_WINDOWS if w not in h.EXCLUDED_FROM_BAR])
        pos = int((wins["mean"] > 0).sum())
        mean, tt, edge = sel.net.mean(), tstat(sel.net.to_numpy()), gross.mean()   # random direction has gross E=0
        ok = bool(mean > 0 and tt >= T_BAR and pos >= 4 and edge > 0)
        print(f"   HOLDOUT top decile (>= {cut:.3f}, {'BUY' if direction > 0 else 'SELL'}): n={len(sel)} net {mean:+.3f} "
              f"pip/trade t={tt:+.2f} (bar {T_BAR}); gross edge vs random {edge:+.3f}; windows net+ {pos}/5 "
              f"[{', '.join(f'{v:+.2f}' if v == v else 'n/a' for v in wins['mean'])}] -> {'PASS' if ok else 'FAIL'}")
        verdicts[ft] = ok

    # 60 s horizon: reported only, never judged
    f60 = build_micro(m1, 60)
    t60 = pd.concat([f60[w] for w in h.TUNE_WINDOWS])
    h60 = pd.concat([f60[w] for w in h.HOLDOUT_WINDOWS if w not in h.EXCLUDED_FROM_BAR])
    print("\n60 s horizon (reported, not judged): Spearman rho tune / holdout")
    for ft in FEATS:
        a = t60[[ft, "outcome_pips"]].dropna()
        b = h60[[ft, "outcome_pips"]].dropna()
        print(f"   {ft}: {stats.spearmanr(a[ft], a.outcome_pips)[0]:+.4f} / {stats.spearmanr(b[ft], b.outcome_pips)[0]:+.4f}")
    return verdicts


if __name__ == "__main__":
    m1 = h.load_m1()
    va = run_a(m1)
    vb = run_b(m1)
    print("\n" + "=" * 78 + "\nVERDICT (per the pre-registered bars)\n" + "=" * 78)
    print("A slots   :", {k: ("PASS" if v else "no") for k, v in va.items()})
    print("B features:", {k: ("PASS" if v else "no") for k, v in vb.items()})
    print("Anything passes:", any(va.values()) or any(vb.values()))
