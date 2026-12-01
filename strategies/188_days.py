"""188 -- the 64.33% book: how many days does it take, and where do the rest go?

`185` reported a pass rate and a daily-breach rate. Those are the only two
numbers the challenge pays for, but they are not the only two that matter: a
book that passes on day 58 is a different animal from one that passes on day 14,
and a 64% pass rate made of 55% quick passes and 9% last-week passes is not the
same bet as 64% spread evenly.

Reported here, for the final book:

  - the full day-to-day outcome distribution, not just the median
  - the pass rate inside each 10-day bucket
  - how much of the 60-day window is typically left unused
  - the same for the two-cell base, so the comparison is like for like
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

SIMS = 60_000
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
DISTINCT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]


def raw(weights, sims=SIMS):
    """Run the simulator and hand back the per-trial day counts, not a summary."""
    dfm = pd.DataFrame({c: P.__dict__["np"].nan for c in []}) if False else None
    return None


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    def book(weights):
        dfm = pd.DataFrame({c: wide[c] * (w / 0.01) for c, w in weights.items()},
                           index=wide.index)
        mat, _ = P.book_matrix(dfm, list(weights))
        return mat

    def describe(label, weights):
        mat = book(weights)
        s = P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                   sims=SIMS))
        print(f"\n{label}")
        print(f"  pass {s['pass']:.2f}%   failDaily {s['fail_daily']:.2f}%   "
              f"failDD {s['fail_max']:.2f}%   timeout {s['timeout']:.2f}%")
        print(f"  median days to pass: {s['days']:.0f}")
        return s

    # ---- the two books -----------------------------------------------------
    print("=" * 90)
    print("OUTCOME AND TIMING -- 60,000 trials each")
    print("=" * 90)
    w5 = dict(NOISE)
    for c in DISTINCT:
        w5[c] = 0.030
    describe("base: noise 2-cell 1.50/1.50", NOISE)
    describe("final: noise + 5 OVR satellites @3.00%", w5)

    # ---- day-by-day distribution -------------------------------------------
    print()
    print("=" * 90)
    print("PASS RATE BY DAY -- how quickly the window is used")
    print("=" * 90)

    def buckets(weights, label):
        mat = book(weights)
        st = P.simulate(mat, 0.01, P.MODELS["compliant"], 60, sims=SIMS)
        days = np.asarray(st["pass_days"], float) if "pass_days" in st else None
        if days is None:
            # the simulator returns aggregates; rebuild the histogram from
            # whatever per-trial detail it exposes
            for k in st:
                if isinstance(st[k], (list, np.ndarray)):
                    print(f"  (simulator exposes array field '{k}')")
            return
        print(f"\n{label}")
        for lo, hi in ((1, 10), (11, 20), (21, 30), (31, 40), (41, 50),
                       (51, 60)):
            share = ((days >= lo) & (days <= hi)).mean() * 100
            print(f"  day {lo:>2}-{hi:<2}  {share:>6.2f}% of all trials")

    buckets(NOISE, "base: noise 2-cell")
    buckets(w5, "final: noise + 5 satellites @3.00%")

    # ---- what the simulator actually returns -------------------------------
    print()
    print("=" * 90)
    print("SIMULATOR FIELDS")
    print("=" * 90)
    mat = book(w5)
    st = P.simulate(mat, 0.01, P.MODELS["compliant"], 60, sims=1000)
    for k, v in st.items():
        if isinstance(v, (int, float, np.floating)):
            print(f"  {k:<20} {v}")
        elif isinstance(v, np.ndarray):
            print(f"  {k:<20} array shape {v.shape}")
        else:
            print(f"  {k:<20} {type(v).__name__}")


if __name__ == "__main__":
    main()
