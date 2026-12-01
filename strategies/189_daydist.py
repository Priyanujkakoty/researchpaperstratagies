"""189 -- day-of-pass distribution for the final book and the base.

`188` found the median: 20 days for the five-satellite book, 23 for the base.
A median hides the shape. This reads `day_of_pass` straight out of the simulator
and reports the full distribution, because "64% pass" means something different
depending on whether those passes cluster at day 8 or day 55.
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


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    def run(weights):
        dfm = pd.DataFrame({c: wide[c] * (w / 0.01) for c, w in weights.items()},
                           index=wide.index)
        mat, _ = P.book_matrix(dfm, list(weights))
        return P.simulate(mat, 0.01, P.MODELS["compliant"], 60, sims=SIMS)

    w5 = dict(NOISE)
    for c in DISTINCT:
        w5[c] = 0.030

    books = [("base: noise 1.50/1.50", NOISE),
             ("final: noise + 5 OVR @3.00%", w5)]

    print("=" * 90)
    print("DAY OF PASS -- 60,000 trials, all outcomes")
    print("=" * 90)
    print(f"{'book':<30}{'pass%':>7}{'p25':>6}{'med':>6}{'p75':>6}{'p90':>6}"
          f"{'p95':>6}{'max':>6}")
    for label, w in books:
        st = run(w)
        d = np.asarray(st["day_of_pass"], float)
        ok = np.asarray(st["pass"], bool)
        dd = d[ok]
        if len(dd) == 0:
            continue
        print(f"{label:<30}{ok.mean()*100:>7.2f}"
              f"{np.percentile(dd, 25):>6.0f}{np.median(dd):>6.0f}"
              f"{np.percentile(dd, 75):>6.0f}{np.percentile(dd, 90):>6.0f}"
              f"{np.percentile(dd, 95):>6.0f}{dd.max():>6.0f}")

    print()
    print("=" * 90)
    print("WHEN THE PASSES LAND -- share of ALL trials, by 10-day bucket")
    print("=" * 90)
    hdr = f"{'book':<30}" + "".join(f"{f'{a}-{b}':>8}" for a, b in
                                    ((1, 10), (11, 20), (21, 30), (31, 40),
                                     (41, 50), (51, 60)))
    print(hdr)
    for label, w in books:
        st = run(w)
        d = np.asarray(st["day_of_pass"], float)
        ok = np.asarray(st["pass"], bool)
        row = []
        for a, b in ((1, 10), (11, 20), (21, 30), (31, 40), (41, 50), (51, 60)):
            row.append(((d >= a) & (d <= b) & ok).mean() * 100)
        print(f"{label:<30}" + "".join(f"{v:>8.2f}" for v in row))

    print()
    print("=" * 90)
    print("ALL OUTCOMES, FINAL BOOK")
    print("=" * 90)
    st = run(w5)
    ok = np.asarray(st["pass"], bool)
    dd = np.asarray(st["dead_daily"], bool)
    dm = np.asarray(st["dead_max"], bool)
    fin = np.asarray(st["final"], float)
    print(f"  pass                 {ok.mean()*100:>6.2f}%")
    print(f"  failed daily limit   {dd.mean()*100:>6.2f}%")
    print(f"  failed max drawdown  {dm.mean()*100:>6.2f}%")
    print(f"  timed out flat       {(~ok & ~dd & ~dm).mean()*100:>6.2f}%")
    print(f"  median ending balance (timeouts included) "
          f"${np.median(fin):,.0f}")

    print()
    print("  among timeouts, median final balance "
          f"${np.median(fin[~ok & ~dd & ~dm]):,.0f}")

    print()
    print("=" * 90)
    print("THE QUESTION BEHIND THE QUESTION -- 60 days is the limit, not the plan")
    print("=" * 90)
    print(f"  {ok.mean()*100:.0f}% pass; of those, "
          f"{(np.asarray(st['day_of_pass'])[ok] <= 30).mean()*100:.0f}% are done "
          f"by day 30")
    print(f"  the other {(np.asarray(st['day_of_pass'])[ok] > 30).mean()*100:.0f}% "
          f"need 31-60 days")
    print(f"  {dd.mean()*100 + dm.mean()*100:.0f}% end in a breach, "
          f"{(~ok & ~dd & ~dm).mean()*100:.0f}% end flat")


if __name__ == "__main__":
    main()
