"""182 -- sparse cells as satellites, not as a book.

`181` stacked 18 high-expectancy sparse cells at equal risk. Calendar coverage
went from ~50 trade-days to 560, which is real throughput. The prop result got
worse, not better: 29.07% pass at 28.66% daily breach. That is the race pattern.

Two explanations, and they call for different fixes:

  (a) the cells are correlated, so the stack is one bet at 18x size
  (b) the cells are uncorrelated but each is high-variance, so any day where
      several fire sums to a large loss regardless

`181` already showed daily-R correlation is low (mean +0.08, median 0.00), so
(a) is not it. This file tests (b) directly by matching the stack's daily
volatility to the noise book's, and then by adding the stack to the noise book
as a satellite position rather than running it standalone.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
spec = importlib.util.spec_from_file_location("p170", HERE / "170_portfolio.py")
P = importlib.util.module_from_spec(spec)
sys.modules["p170"] = P
spec.loader.exec_module(P)

SIMS = 20_000
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}

SPARSE = [
    "159:XAUUSD | OVR n=20 neg S1",
    "159:USDJPY | OVR n=20 neg S1",
    "159:USDJPY | OVR n=10 neg S1",
    "159:XAUUSD | OVR n=10 neg S1",
    "159:USDJPY | OVR n=20 neg S2",
    "159:USDJPY | OVR n=30 neg S2",
    "159:XAUUSD | VPM d=0.94",
    "159:EURUSD | VPM d=0.90",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=20 pos S1",
]


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    have = [c for c in SPARSE if c in wide.columns]

    def book(weights):
        df = pd.DataFrame({c: wide[c] * (w / 0.01) for c, w in weights.items()},
                          index=wide.index)
        mat, _ = P.book_matrix(df, list(weights))
        return mat

    def score(mat):
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def show(label, s, extra=""):
        print(f"{label:<46}{s['pass']:>9.2f}{s['fail_daily']:>9.2f}"
              f"{s['fail_max']:>8.2f}{s['timeout']:>9.2f}{s['days']:>7.0f}  {extra}")

    hdr = (f"{'book':<46}{'pass%':>9}{'failDay':>9}{'failDD':>8}"
           f"{'timeout':>9}{'med d':>7}")

    # ---- volatility-matched comparison ------------------------------------
    print("=" * 104)
    print("MATCHED DAILY VOLATILITY -- same risk taken per day, different sources")
    print("=" * 104)
    print(hdr)

    base_mat = book(NOISE)
    base_sd = np.nanstd(base_mat.sum(axis=1))
    print(f"{'noise 2-cell 1.50/1.50':<46}", end="")
    show("", score(base_mat), f"daily sd {base_sd*100:.2f}%")

    # scale the sparse stack so its daily-R sd equals the noise book's
    stack_mat = book({c: 0.01 for c in have})
    stack_sd = np.nanstd(stack_mat.sum(axis=1))
    scale = base_sd / stack_sd
    print(f"{'sparse stack, sd-matched':<46}", end="")
    show("", score(book({c: 0.01 * scale for c in have})),
         f"per-cell {scale*100:.3f}%, daily sd {base_sd*100:.2f}%")

    print()

    # ---- satellites --------------------------------------------------------
    print("=" * 104)
    print("SPARSE CELLS AS SATELLITES ON THE NOISE BOOK")
    print("=" * 104)
    print(hdr)
    show("noise only", score(base_mat))
    for per in (0.0010, 0.0020, 0.0030, 0.0050):
        w = dict(NOISE)
        for c in have:
            w[c] = per
        tot = sum(w.values())
        print(f"{'noise + ' + str(len(have)) + ' sparse':<46}", end="")
        show("", score(book(w)), f"total {tot*100:.1f}%")

    print()
    print("=" * 104)
    print("ONE SATELLITE ONLY -- the best-powered sparse cell, added alone")
    print("=" * 104)
    print(hdr)
    for cell in ("159:USDJPY | OVR n=10 neg S1", "159:XAUUSD | VPM d=0.94"):
        if cell not in wide.columns:
            continue
        for per in (0.0010, 0.0025, 0.0050, 0.0075):
            w = dict(NOISE)
            w[cell] = per
            print(f"{cell[:34] + ' @' + f'{per*100:.2f}%':<46}", end="")
            show("", score(book(w)))

    # ---- what the satellite contributes ------------------------------------
    print()
    print("=" * 104)
    print("DOES THE SATELLITE PAY? expected R added per 60 days, at each weight")
    print("=" * 104)
    for cell in have[:5]:
        g = allt[allt["cell"] == cell]
        per_yr = len(g) / 4.4
        per60 = per_yr * 60 / 260.25
        print(f"{cell:<40}{per_yr:>6.1f} tr/yr{per60:>7.2f} tr/60d"
              f"{g['r'].mean():>+9.3f}R{per60*g['r'].mean():>+9.3f}R/window")

    # ---- the honest check: does it survive out of sample? ------------------
    print()
    print("=" * 104)
    print("OUT OF SAMPLE -- 2025-01-01 onward, the satellite book vs the base")
    print("=" * 104)
    print(hdr)
    oos = wide.index >= pd.Timestamp("2025-01-01")

    def oos_score(weights):
        df = pd.DataFrame({c: wide.loc[oos, c] * (w / 0.01)
                           for c, w in weights.items()}, index=wide.index[oos])
        mat, _ = P.book_matrix(df, list(weights))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    s = oos_score(NOISE)
    if s:
        show("noise only OOS", s)
    for per in (0.0010, 0.0020, 0.0030):
        w = dict(NOISE)
        for c in have:
            w[c] = per
        s = oos_score(w)
        if s:
            show(f"noise + {len(have)} sparse @{per*100:.1f}% OOS", s)


if __name__ == "__main__":
    main()
