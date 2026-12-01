"""175 -- is the MIM third-cell gain a signal or a bootstrap artifact?

174 measured `+ EURUSD MIM` at +0.39pp and `+ USDJPY MIM` at +0.97pp over the
two-cell noise book. Neither number is credible on its face:

- USDJPY MIM's mean R is +0.0021 at t ~ 0.5. Over 60 days that is ~0.05R of
  drift, or 0.05% of balance at 1% risk. It cannot move pass probability by a
  full point.
- The pass rate does not respond to the cell's weight. 0.50% and 2.00% give
  56.45% and 56.52%. A real contribution should scale.

So the gain is probably not coming from the cell's returns. It is coming from
the book having more occupied slots per day, which changes which rows the
block bootstrap resamples and how the daily breach test splits.

The test: replace the MIM cell with the same returns **shuffled across days**.
That keeps the marginal distribution exactly and destroys any real timing
dependence. If the shuffled cell delivers the same lift, the lift is structure.

Also tested: a pure zero cell that never trades, to isolate the effect of the
extra slot count alone.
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

BASE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
EUR_MIM = "159:EURUSD | MIM r1"
JPY_MIM = "159:USDJPY | MIM r1&r12"
SIMS = 20_000
DRAWS = 12


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    def score(df, cols):
        mat, _ = P.book_matrix(df, cols)
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def build(extra, w, values=None):
        cols = dict(BASE)
        if extra:
            cols[extra] = w
        df = pd.DataFrame({k: wide[k] * (v / 0.01) for k, v in cols.items()},
                          index=wide.index)
        if extra and values is not None:
            df[extra] = values
        return df, list(cols)

    df0, c0 = build(None, 0)
    base = score(df0, c0)
    print("=" * 88)
    print("PLACEBO TEST -- can a shuffled or fake third cell buy the same lift?")
    print("=" * 88)
    print(f"{'variant':<44}{'pass%':>8}{'daily':>8}{'dd':>8}{'timeout':>9}")
    print(f"{'baseline 2-cell':<44}{base['pass']:8.2f}{base['fail_daily']:8.2f}"
          f"{base['fail_max']:8.2f}{base['timeout']:9.2f}")

    for name, cell in (("EURUSD MIM", EUR_MIM), ("USDJPY MIM", JPY_MIM)):
        w = 0.015
        df, cols = build(cell, w)
        real = score(df, cols)
        print()
        print(f"{name} @1.50% -- REAL                "
              f"{real['pass']:8.2f}{real['fail_daily']:8.2f}"
              f"{real['fail_max']:8.2f}{real['timeout']:9.2f}")

        vals = wide[cell].to_numpy(float)
        live = np.flatnonzero(vals != 0.0)
        rng = np.random.default_rng(7)
        sh = []
        for _ in range(DRAWS):
            # permute only among the cell's OWN traded days. Permuting across
            # the full union index would scatter its trades into 1991 and
            # stretch the book's live span to 35 years, which collapses the
            # pass rate for a reason that has nothing to do with the cell.
            perm = rng.permutation(len(live))
            out = vals.copy()
            out[live] = vals[live][perm]
            d = pd.Series(out * (w / 0.01), index=wide.index)
            df, cols = build(cell, w, values=d)
            s = score(df, cols)
            if s:
                sh.append(s)
        if sh:
            pa = np.array([s["pass"] for s in sh])
            da = np.array([s["fail_daily"] for s in sh])
            ma = np.array([s["fail_max"] for s in sh])
            print(f"{name} @1.50% -- SHUFFLED x{DRAWS:<3}         "
                  f"{pa.mean():8.2f}{da.mean():8.2f}{ma.mean():8.2f}"
                  f"      {'':>0}")
            print(f"{'':<44}  real - shuffled = {real['pass']-pa.mean():+.2f}pp "
                  f"(shuffled sd {pa.std(ddof=1):.2f}pp)")

    # a cell that never trades: isolates the effect of the slot count alone
    df, cols = build(EUR_MIM, 0.0)
    df[EUR_MIM] = 0.0
    dead = score(df, cols)
    if dead:
        print()
        print(f"{'third slot present but never trades':<44}{dead['pass']:8.2f}"
              f"{dead['fail_daily']:8.2f}{dead['fail_max']:8.2f}"
              f"{dead['timeout']:9.2f}")

    print()
    print("=" * 88)
    print("HOW MUCH WOULD THE MIM CELL'S OWN DRIFT BUY, ARITHMETICALLY?")
    print("=" * 88)
    st = pd.read_csv(RES / "170_cell_daily.csv").set_index("cell")
    for c in (EUR_MIM, JPY_MIM):
        r = st.loc[c]
        per_yr = r["per_yr"]
        trades_60 = per_yr * 60 / 260.25
        drift_R = trades_60 * r["mean_R"]
        print(f"{c:<32} {trades_60:5.1f} trades/60d x {r['mean_R']:+.4f}R "
              f"= {drift_R:+.4f}R  -> {drift_R*1.5:+.3f}% of balance at 1.5% risk")
    print()
    print("If the measured lift is much larger than that last column, the lift is")
    print("not the cell's edge -- it is the resampling.")


if __name__ == "__main__":
    main()
