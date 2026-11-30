"""VWAP trend trading, one trade per session — robustness probe on SSRN 4631351.

Why a second script
-------------------
155_vwap_pct.py ran the paper exactly as published and found the system takes
5,400-6,800 trades a year on these instruments, because the paper's stop is the
VWAP line and the book re-enters on the opposite side the moment it is touched.
Median hold is 3 minutes. Gross edge is -0.12 to +0.06 basis points per trade;
the broker's spread is 0.19 to 0.57 basis points. The strategy is a coin flip
paying a toll.

This probe answers the fair follow-up: was the churn the problem, or is there no
edge at all? Same entry, same stop rule, same exit — but one position per
session, held to the stop or to 16:00, with no re-entry.

With a single entry per day the risk denominator is well defined again:
R = |entry - VWAP at the entry minute|, exactly the convention used for the
Noise Area study. That makes this variant measurable in the prop frame.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


v155 = _load("v155", HERE / "155_vwap_pct.py")


def run_once(m1: pd.DataFrame, start_min: int, end_min: int) -> pd.DataFrame:
    t_et = m1["time"].dt.tz_convert(v155.ET)
    mod = (t_et.dt.hour * 60 + t_et.dt.minute).to_numpy()
    day = t_et.dt.normalize().dt.tz_localize(None).to_numpy()

    keep = (mod >= start_min) & (mod <= end_min)
    if not keep.any():
        return pd.DataFrame()

    sub = m1.loc[keep].copy()
    sub["day"] = day[keep]

    rows = []
    for d, g in sub.groupby("day", sort=True):
        o = g["open"].to_numpy(float)
        h = g["high"].to_numpy(float)
        l = g["low"].to_numpy(float)
        c = g["close"].to_numpy(float)
        sp = g["spread"].to_numpy(float)
        v = g["vol"].to_numpy(float)
        tm = g["time"].to_numpy()
        n = len(g)
        if n < 5:
            continue

        tp = (h + l + c) / 3.0
        pv = np.cumsum(tp * v)
        vv = np.cumsum(v)
        with np.errstate(divide="ignore", invalid="ignore"):
            vwap = np.where(vv > 0, pv / vv, np.nan)
        vwap = pd.Series(vwap).ffill().to_numpy()
        if not np.isfinite(vwap[0]) or c[0] == vwap[0]:
            continue

        pos = 1 if c[0] > vwap[0] else -1
        entry = o[1]
        entry_i = 1
        risk = abs(entry - vwap[0])
        if risk <= 0:
            continue

        exit_i = n - 1
        exit_px = c[-1]
        for i in range(2, n):
            through = ((pos > 0 and c[i - 1] < vwap[i - 1]) or
                       (pos < 0 and c[i - 1] > vwap[i - 1]))
            if through:
                exit_i, exit_px = i, o[i]
                break

        gross = (exit_px - entry) * pos
        cost = sp[entry_i]
        rows.append({
            "day": d, "side": pos, "entry_time": tm[entry_i], "exit_time": tm[exit_i],
            "entry": entry, "exit": exit_px, "risk": risk,
            "r": (gross - cost) / risk,
            "drag": cost / risk,
            "bars_held": exit_i - entry_i,
        })

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["date"] = pd.to_datetime(out["day"])
    return out


def gate(s: dict) -> str:
    if s["n"] == 0:
        return "NO TRADES"
    f = []
    if s["per_yr"] < 8:
        f.append("few trades")
    if not s["IS_mean"] > 0:
        f.append("IS<=0")
    if not s["OOS_mean"] > 0:
        f.append("OOS<=0")
    if not s["OOS_t"] >= 1.5:
        f.append("OOS t<1.5")
    if not s["OOS_n"] >= 40:
        f.append("OOS n<40")
    if not s["drag"] <= 0.10:
        f.append("drag>10%")
    return "PASS" if not f else "FAIL: " + ",".join(f)


def stats(tr: pd.DataFrame, label: str) -> dict:
    if tr.empty:
        return {"label": label, "n": 0}
    is_ = tr[tr["date"] <= v155.IS_END]["r"]
    oos = tr[tr["date"] >= v155.OOS_START]["r"]
    span = (tr["date"].max() - tr["date"].min()).days / 365.25
    return {
        "label": label, "n": len(tr), "per_yr": len(tr) / span,
        "meanR": tr["r"].mean(), "t": v155.tstat(tr["r"]),
        "win": (tr["r"] > 0).mean(), "drag": tr["drag"].median(),
        "bars": tr["bars_held"].median(),
        "IS_n": len(is_), "IS_mean": is_.mean() if len(is_) else np.nan,
        "IS_t": v155.tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": v155.tstat(oos),
    }


def main() -> None:
    syms = {s: v155.load(s) for s in ("XAUUSD", "EURUSD", "USDJPY")}

    print("=" * 112)
    print("VWAP trend trading, ONE trade per session — SSRN 4631351 robustness probe")
    print("entry on the first close vs VWAP, exit on a VWAP close or 16:00, no re-entry")
    print("=" * 112)

    cells = []
    for s, m1 in syms.items():
        for sess, (a, b) in v155.SESSIONS.items():
            tr = run_once(m1, a, b)
            cells.append((stats(tr, f"{s} | {sess}"), tr))

    print()
    print("-" * 112)
    print(f"{'cell':<30}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
          f"{'drag':>7}{'bars':>6}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}")
    print("-" * 112)
    for s, _ in cells:
        if s["n"] == 0:
            print(f"{s['label']:<30}{'0':>6}")
            continue
        print(f"{s['label']:<30}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
              f"{s['bars']:>6.0f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}")

    print()
    print("-" * 112)
    print("GATES")
    print("-" * 112)
    for s, _ in cells:
        print(f"{s['label']:<30}{gate(s)}")

    allt = []
    for s, tr in cells:
        if tr.empty:
            continue
        t = tr.copy()
        t["label"] = s["label"]
        allt.append(t)
    if allt:
        pd.concat(allt).to_csv(HERE / "156_vwap_once_trades.csv", index=False)
        print("\nper-trade tape -> 156_vwap_once_trades.csv")


if __name__ == "__main__":
    main()
