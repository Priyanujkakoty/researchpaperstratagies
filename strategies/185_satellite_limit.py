"""185 -- how far can the tail-gated satellite stack be pushed?

`184` showed the stack working once selection is tail-gated: 10 cells added at
0.50% each lift the noise book from 56.13% to 59.25% on the full sample, and
from 47.09% to 50.05% out of sample, while the daily-breach rate falls.

This file finds where it stops working, and separates two things that `184`
lumped together:

  the full 10-cell set   10 parameterisations of one effect (OVR on USDJPY and
                         AUDUSD). Nearly all of them are the same rule at a
                         different lookback or sign.
  the distinct 5-cell set one lookback per pair per sign per strategy, so no
                         two cells are the same event with a different n.

If the full set beats the distinct set by a wide margin, the extra five cells
are not adding information -- they are adding size to events already covered.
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
OOS_START = pd.Timestamp("2025-01-01")

FULL = [
    "159:USDJPY | OVR n=20 neg S1",
    "159:USDJPY | OVR n=30 pos S1",
    "159:USDJPY | OVR n=20 pos S1",
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "159:USDJPY | OVR n=20 neg S2",
    "ovr:AUDUSD | OVR n=20 neg S2",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]

DISTINCT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    full_mask = np.ones(len(wide), bool)
    oos_mask = wide.index >= OOS_START

    def score(weights, mask):
        dfm = pd.DataFrame({c: wide.loc[mask, c] * (w / 0.01)
                            for c, w in weights.items()}, index=wide.index[mask])
        mat, _ = P.book_matrix(dfm, list(weights))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def row(label, weights):
        a = score(weights, full_mask)
        b = score(weights, oos_mask)
        if a is None or b is None:
            print(f"{label:<44}  too few days")
            return
        print(f"{label:<44}{a['pass']:>8.2f}{a['fail_daily']:>9.2f}"
              f"{a['fail_max']:>8.2f} |{b['pass']:>8.2f}{b['fail_daily']:>9.2f}"
              f"{b['fail_max']:>8.2f}")

    hdr = (f"{'book':<44}{'pass':>8}{'failDay':>9}{'failDD':>8} |"
           f"{'pass':>8}{'failDay':>9}{'failDD':>8}")
    print("=" * 104)
    print("FULL 10-CELL STACK -- 10 parameterisations of one effect")
    print("=" * 104)
    print(f"{'':<44}{'--- full sample ---':>25} | {'--- 2025+ ---':>25}")
    print(hdr)
    row("noise only", NOISE)
    for per in (0.0025, 0.005, 0.0075, 0.010, 0.015):
        w = dict(NOISE)
        for c in FULL:
            w[c] = per
        row(f"+ 10 cells @{per*100:.2f}% each", w)

    print()
    print("=" * 104)
    print("DISTINCT 5-CELL STACK -- one lookback per pair/sign/strategy")
    print("=" * 104)
    print(f"{'':<44}{'--- full sample ---':>25} | {'--- 2025+ ---':>25}")
    print(hdr)
    row("noise only", NOISE)
    for per in (0.005, 0.010, 0.015, 0.020, 0.030):
        w = dict(NOISE)
        for c in DISTINCT:
            w[c] = per
        row(f"+ 5 cells @{per*100:.2f}% each", w)

    print()
    print("=" * 104)
    print("HOW MUCH OF THE 10-CELL SET IS DUPLICATE EXPOSURE?")
    print("=" * 104)
    live = {c: set(allt.loc[allt["cell"] == c, "day"]) for c in FULL}
    tot = sum(len(v) for v in live.values())
    uni = len(set().union(*live.values()))
    print(f"10 cells, summed trade-days {tot}, distinct trade-days {uni}")
    print(f"duplication factor {tot/uni:.2f}x -- {tot-uni} of {tot} trade-days "
          f"are a second cell trading an event already covered")
    live5 = {c: set(allt.loc[allt["cell"] == c, "day"]) for c in DISTINCT}
    tot5 = sum(len(v) for v in live5.values())
    uni5 = len(set().union(*live5.values()))
    print(f"5 cells, summed {tot5}, distinct {uni5}, duplication {tot5/uni5:.2f}x")


if __name__ == "__main__":
    main()
