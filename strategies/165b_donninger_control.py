"""ssrn-2488539 addendum — is the S&P result anything but long beta?

The four Donninger rules are all long-only. Over 2012-2026 the S&P went from
1400 to 7350, so any long-only intraday rule inherits a large slice of that.
The question the first table cannot answer is whether the rules add anything to
simply being long the index from the 9:30 open to the 16:00 close every day.

This file answers it three ways:

  1. buy-and-hold control   long at 9:30, out at 16:00, every session, same R
                            convention (stop = 0.8% below entry, so R is
                            comparable and the control is not flattered)
  2. excess over control    strategy mean R minus control mean R, with a
                            two-sample t on the difference
  3. economic magnitude     annualised return on notional, and how many years
                            the edge would need to clear a 10% prop target

No new rules. Nothing here is a new strategy.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location("d165", HERE / "165_donninger.py")
m = importlib.util.module_from_spec(_spec)
sys.modules["d165"] = m
_spec.loader.exec_module(m)

load_m1 = m.load_m1
session_days = m.session_days
trade = m.trade
IS_END = m.IS_END
OOS_START = m.OOS_START
SYM = m.SYM


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def welch(a, b) -> float:
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if len(a) < 3 or len(b) < 3:
        return float("nan")
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    if va + vb <= 0:
        return float("nan")
    return (a.mean() - b.mean()) / np.sqrt(va + vb)


def control(m1: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """Long at the 9:30 open, out at the 16:00 close, every session."""
    rows = []
    for _, d in days.iterrows():
        i0, i1 = int(d["i0"]), int(d["i1"])
        entry = m1["open"].to_numpy()[i0]
        stop = entry * (1 - 0.008)
        r = trade(m1, d, i0, +1, entry, stop, None, None, "BuyHold")
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


def main() -> None:
    m1 = load_m1(SYM)
    days = session_days(m1)
    print(f"{SYM}: {len(m1):,} M1 bars, {len(days):,} cash sessions", flush=True)

    cells = {}
    for name, fn in (("ORB", m.orb), ("GapFade", m.gap_fade),
                     ("SidGap", m.sid_gap), ("Rebound", m.rebound)):
        cells[name] = fn(m1, days)
    bh = control(m1, days)

    span = (days["date"].max() - days["date"].min()).days / 365.25
    bh_ann = bh["r"].mean() * (len(bh) / span) * 0.008 * 100.0

    print()
    print("=" * 112)
    print("CONTROL — long 9:30 open, flat 16:00 close, every session")
    print("=" * 112)
    print(f"  n {len(bh):,}   mean {bh['r'].mean():+.4f}R   t {tstat(bh['r']):.2f}   "
          f"win {(bh['r'] > 0).mean() * 100:.1f}%   "
          f"annualised on notional {bh_ann:+.2f}%/yr")

    print()
    print("=" * 112)
    print("STRATEGY vs CONTROL")
    print("=" * 112)
    print(f"{'strategy':<11}{'n':>6}{'meanR':>9}{'ctrlR':>9}{'excess':>9}{'t(exc)':>8}"
          f"{'ann%':>8}{'yrs to +10%':>13}   verdict")
    print("-" * 112)
    for name, tr in cells.items():
        if tr.empty:
            print(f"{name:<11}{'0':>6}   NO TRADES")
            continue
        exc = welch(tr["r"], bh["r"])
        diff = tr["r"].mean() - bh["r"].mean()
        ann = tr["r"].mean() * (len(tr) / span) * 0.008 * 100.0
        yrs = 10.0 / ann if ann > 0 else float("inf")
        if diff <= 0:
            verdict = "FAIL: no edge over long beta"
        elif not exc >= 1.5:
            verdict = "FAIL: excess not significant"
        elif ann < 5.0:
            verdict = "FAIL: edge too small to compound"
        else:
            verdict = "CANDIDATE"
        ys = f"{yrs:.1f}" if np.isfinite(yrs) else "never"
        print(f"{name:<11}{len(tr):>6}{tr['r'].mean():>9.4f}{bh['r'].mean():>9.4f}"
              f"{diff:>+9.4f}{exc:>8.2f}{ann:>8.2f}{ys:>13}   {verdict}")

    print()
    print("=" * 112)
    print("WHAT THE EDGE WOULD HAVE TO BE")
    print("=" * 112)
    print("  prop target +10% on $5,000 in 60 trading days at 0.8% risk per trade.")
    print("  that needs 12.5R in 60 days. at the observed trade counts:")
    for name, tr in cells.items():
        if tr.empty:
            continue
        tpd = len(tr) / len(days)
        need = 12.5 / (tpd * 60)
        print(f"    {name:<10} {tpd:5.2f} trades/day  needs {need:+.3f}R/trade  "
              f"has {tr['r'].mean():+.4f}R  "
              f"{'clears' if tr['r'].mean() >= need else 'short by %.0fx' % (need / max(tr['r'].mean(), 1e-9))}")

    allt = [bh.assign(cell="BuyHold")]
    for name, tr in cells.items():
        if not tr.empty:
            allt.append(tr.assign(cell=name))
    pd.concat(allt).to_csv(HERE / "165b_donninger_control.csv", index=False)
    print("\ntape -> 165b_donninger_control.csv")


if __name__ == "__main__":
    main()
