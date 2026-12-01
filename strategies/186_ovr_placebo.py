"""186 -- placebo on the OVR satellite stack.

`185` found the five distinct OVR satellites lift the noise book from 56.13% to
64.33% pass, with the daily-breach rate falling from 13.47% to 11.44%. Out of
sample it lifts 47.09% to 55.17%.

That is a large number, and `175` already caught a fake lift of exactly this
kind: adding cells perturbs which rows the block bootstrap resamples, and that
perturbation alone moved the pass rate. The MIM cells' entire +0.39pp turned out
to be that artifact.

So the same test is applied here. Each satellite's returns are permuted among
its OWN traded days -- same marginal distribution, timing destroyed -- and the
book is re-scored. If the shuffled book buys the same lift, the lift is the
simulator. If it does not, the cells carry real timing information.

The shuffle is confined to the cell's live days. Permuting across the full union
calendar scatters trades into years the cell never traded, which changes the
book's span and destroys the comparison for an unrelated reason.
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
DRAWS = 10
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
PER = 0.020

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

    def score(cols):
        dfm = pd.DataFrame({c: cols[c] for c in cols}, index=wide.index)
        mat, _ = P.book_matrix(dfm, list(cols))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def build(values=None):
        cols = {c: wide[c] * (w / 0.01) for c, w in NOISE.items()}
        for c in DISTINCT:
            src = wide[c] if values is None else values[c]
            cols[c] = src * (PER / 0.01)
        return cols

    base = score(build())
    print("=" * 100)
    print("PLACEBO -- shuffled OVR satellites, same marginal distribution")
    print("=" * 100)
    print(f"{'variant':<40}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'timeout':>9}")
    print(f"{'noise only':<40}{score({c: wide[c] * (w/0.01) for c, w in NOISE.items()})['pass']:>8.2f}"
          f"{score({c: wide[c] * (w/0.01) for c, w in NOISE.items()})['fail_daily']:>9.2f}"
          f"{score({c: wide[c] * (w/0.01) for c, w in NOISE.items()})['fail_max']:>8.2f}"
          f"{score({c: wide[c] * (w/0.01) for c, w in NOISE.items()})['timeout']:>9.2f}")
    print(f"{'+ 5 OVR satellites REAL':<40}{base['pass']:>8.2f}"
          f"{base['fail_daily']:>9.2f}{base['fail_max']:>8.2f}{base['timeout']:>9.2f}")

    rng = np.random.default_rng(11)
    acc = []
    for d in range(DRAWS):
        shuffled = {}
        for c in DISTINCT:
            vals = wide[c].to_numpy(float)
            live = np.flatnonzero(vals != 0.0)
            out = vals.copy()
            out[live] = vals[live][rng.permutation(len(live))]
            shuffled[c] = pd.Series(out, index=wide.index)
        s = score(build(shuffled))
        if s:
            acc.append(s)

    if acc:
        pa = np.array([s["pass"] for s in acc])
        da = np.array([s["fail_daily"] for s in acc])
        ma = np.array([s["fail_max"] for s in acc])
        print(f"{'+ 5 OVR satellites SHUFFLED x' + str(len(acc)):<40}"
              f"{pa.mean():>8.2f}{da.mean():>9.2f}{ma.mean():>8.2f}")
        print(f"{'  shuffled sd':<40}{pa.std(ddof=1):>8.2f}")
        print()
        print(f"real - shuffled = {base['pass'] - pa.mean():+.2f}pp")
        print()
        print("If that number is small relative to the shuffled sd, the lift is")
        print("the resampling and the satellites earn nothing.")
        print()
        print("=" * 100)
        print("WHAT THE CELLS' OWN DRIFT COULD BUY, ARITHMETICALLY")
        print("=" * 100)
        tot = 0.0
        for c in DISTINCT:
            g = allt[allt["cell"] == c]
            per_yr = len(g) / 4.4
            per60 = per_yr * 60 / 260.25
            exp = g["r"].mean()
            add = per60 * exp * PER * 100
            tot += add
            print(f"{c:<36}{per_yr:>6.1f}/yr{per60:>7.2f}/60d{exp:>+8.3f}R"
                  f"{add:>+8.3f}% of balance")
        print(f"{'total expected contribution per window':<36}{'':>13}{'':>9}"
              f"{'':>8}{tot:>+8.3f}%")


if __name__ == "__main__":
    main()
