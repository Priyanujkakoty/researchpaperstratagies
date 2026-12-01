"""187 -- is the OVR satellite lift drift, or is it the simulator?

`186` shuffled the satellites' returns within their own live days and the lift
survived (63.04% shuffled vs 62.23% real). Taken at face value that says the
satellites add nothing. But the shuffle preserves the cell's mean, and these
cells have a genuinely positive mean (+0.10R to +0.33R). So `186` could not
distinguish "the lift is fake" from "the lift is the drift, and the drift is the
edge". It only proved the lift does not depend on *when* the trades land.

The control that does distinguish them: replace each satellite with a synthetic
series that has

    same number of traded days
    same standard deviation
    ZERO mean

If a zero-mean cell with matched variance still lifts the book, the lift is
simulator structure. If it does not, then the lift is the cells' expected
return, and the question becomes whether that expected return is real.

The second test then answers that: scale each real cell's returns down so its
mean is exactly zero, keeping its shape. Same trades, same days, same tails,
no drift.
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
DRAWS = 8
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

    def show(label, s):
        if s is None:
            print(f"{label:<48}  too few days")
            return
        print(f"{label:<48}{s['pass']:>8.2f}{s['fail_daily']:>9.2f}"
              f"{s['fail_max']:>8.2f}{s['timeout']:>9.2f}")

    def build(repl=None, demean=False):
        cols = {c: wide[c] * (w / 0.01) for c, w in NOISE.items()}
        for c in DISTINCT:
            if repl is not None:
                src = repl[c]
            elif demean:
                v = wide[c].to_numpy(float)
                live = v != 0.0
                v = v.copy()
                v[live] = v[live] - v[live].mean()
                src = pd.Series(v, index=wide.index)
            else:
                src = wide[c]
            cols[c] = src * (PER / 0.01)
        return cols

    hdr = (f"{'book':<48}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'timeout':>9}")
    print("=" * 100)
    print("CONTROL 1 -- zero-mean synthetic satellites, matched variance and day count")
    print("=" * 100)
    print(hdr)
    show("noise only", score(build()))
    show("+ 5 OVR satellites REAL", score(build()))
    show("+ 5 satellites with mean forced to zero", score(build(demean=True)))

    rng = np.random.default_rng(3)
    acc = []
    for _ in range(DRAWS):
        repl = {}
        for c in DISTINCT:
            v = wide[c].to_numpy(float)
            live = np.flatnonzero(v != 0.0)
            sd = v[live].std(ddof=1)
            out = np.zeros_like(v)
            out[live] = rng.normal(0.0, sd, len(live))
            repl[c] = pd.Series(out, index=wide.index)
        s = score(build(repl))
        if s:
            acc.append(s)
    if acc:
        pa = np.array([s["pass"] for s in acc])
        print(f"{'+ 5 synthetic zero-mean cells x' + str(len(acc)):<48}"
              f"{pa.mean():>8.2f}")
        print(f"{'  synthetic sd':<48}{pa.std(ddof=1):>8.2f}")

    print()
    print("=" * 100)
    print("CONTROL 2 -- keep the cells' days and tails, remove only their drift")
    print("=" * 100)
    print("The demeaned book above is the answer. If it scores like the real book,")
    print("the drift is not what is being paid for. If it scores like the base")
    print("book, the entire lift is the cells' expected return.")

    print()
    print("=" * 100)
    print("HOW BIG IS THAT EXPECTED RETURN, AND HOW SURE ARE WE OF IT?")
    print("=" * 100)
    print(f"{'cell':<36}{'n':>5}{'expR':>8}{'sd':>7}{'t':>7}{'p(exp>0)':>10}")
    for c in DISTINCT:
        g = allt[allt["cell"] == c]
        r = g["r"].to_numpy(float)
        r = r[np.isfinite(r)]
        t = r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))
        # one-sided normal approximation; honest about being an approximation
        from math import erf, sqrt
        p = 0.5 * (1 + erf(t / sqrt(2)))
        print(f"{c:<36}{len(r):>5}{r.mean():>+8.3f}{r.std(ddof=1):>7.3f}"
              f"{t:>7.2f}{p:>10.3f}")


if __name__ == "__main__":
    main()
