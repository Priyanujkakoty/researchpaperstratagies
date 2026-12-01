"""174 -- does a zero-edge MIM cell improve the two-cell noise book?

The 172 search ranked `noise:USDJPY + noise:XAUUSD + 159:EURUSD | MIM r1` at
56.52% against the two-cell baseline's 56.13%. That is enough to place in the
top 10, and it is also suspicious: the MIM cell has a mean R of +0.001, which
is not an edge.

A zero-mean cell cannot raise a book's Sharpe. It can raise the probability of
hitting a target before a floor, because that objective is about the shape of
the distribution near two thresholds, not about expected return per unit of
variance. This file measures which effect wins, and at what weight.

Both samples are run. A third cell that only helps in-sample is not help.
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

EUR_MIM = "159:EURUSD | MIM r1"
JPY_MIM = "159:USDJPY | MIM r1&r12"
BASE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
OOS = pd.Timestamp("2025-01-01")
SIMS = 20_000


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    def book(extra=None, w=0.0, oos=False):
        cols = dict(BASE)
        if extra:
            cols[extra] = w
        idx = (wide.index >= OOS) if oos else np.ones(len(wide), bool)
        df = pd.DataFrame({k: wide.loc[idx, k] * (v / 0.01) for k, v in cols.items()},
                          index=wide.index[idx])
        mat, _ = P.book_matrix(df, list(cols))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def row(tag, s):
        if s is None:
            print(f"{tag:<40}  too few days")
            return
        print(f"{tag:<40}{s['pass']:8.2f}{s['fail_daily']:9.2f}"
              f"{s['fail_max']:8.2f}{s['timeout']:9.2f}{s['days']:7.0f}")

    hdr = f"{'book':<40}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'timeout':>9}{'med d':>7}"

    print("=" * 84)
    print("FULL SAMPLE -- base is USDJPY 1.50% + XAUUSD 1.50%")
    print("=" * 84)
    print(hdr)
    row("base 2-cell", book())
    for w in (0.005, 0.0075, 0.010, 0.015, 0.020):
        row(f"+ EURUSD MIM @{w*100:.2f}%", book(EUR_MIM, w))
    for w in (0.005, 0.0075, 0.010, 0.015, 0.020):
        row(f"+ USDJPY MIM @{w*100:.2f}%", book(JPY_MIM, w))

    print()
    print("=" * 84)
    print("OUT OF SAMPLE -- 2025-01-01 onward only")
    print("=" * 84)
    print(hdr)
    row("base 2-cell OOS", book(oos=True))
    for w in (0.005, 0.010, 0.015):
        row(f"+ EURUSD MIM @{w*100:.2f}% OOS", book(EUR_MIM, w, True))
    for w in (0.005, 0.010, 0.015):
        row(f"+ USDJPY MIM @{w*100:.2f}% OOS", book(JPY_MIM, w, True))

    print()
    print("=" * 84)
    print("WHAT THE MIM CELLS ACTUALLY ARE")
    print("=" * 84)
    st = pd.read_csv(RES / "170_cell_daily.csv").set_index("cell")
    for c in (EUR_MIM, JPY_MIM, "noise:USDJPY", "noise:XAUUSD"):
        r = st.loc[c]
        print(f"{c:<32} n {int(r['n']):>5}  /yr {r['per_yr']:>5.0f}  "
              f"meanR {r['mean_R']:+.4f}  sdR {r['sd_R']:.3f}  "
              f"m/d {r['m_over_d']:.4f}")
    print()
    print("daily-R correlation with the two noise cells:")
    for c in (EUR_MIM, JPY_MIM):
        a = wide[c].corr(wide["noise:USDJPY"])
        b = wide[c].corr(wide["noise:XAUUSD"])
        print(f"  {c:<32} vs USDJPY {a:+.3f}   vs XAUUSD {b:+.3f}")


if __name__ == "__main__":
    main()
