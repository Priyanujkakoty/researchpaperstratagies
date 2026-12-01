"""192 -- trades per day for the final book.

Counted from the trade tapes, not from the daily R matrix, so a day with two
trades on the same instrument is two trades and not one row.

Reported three ways because they answer different questions:

  per calendar day     how busy the book is over the year
  per business day     how busy it is on days the market is open
  per active day       how busy it is when it trades at all

Plus the concurrency distribution: how often 0, 1, 2, 3+ positions are open on
the same day. That number is what sets the daily-breach rate, because several
satellites firing together is a 5%-limit day.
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

NOISE = ["noise:USDJPY", "noise:XAUUSD"]
SAT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]


def main() -> None:
    parts = P.load_tapes()
    allt = pd.concat(parts, ignore_index=True)
    allt = allt.dropna(subset=["cell", "day", "r"])

    def report(name, cells):
        d = allt[allt["cell"].isin(cells)]
        if d.empty:
            return
        lo, hi = d["day"].min(), d["day"].max()
        span_days = (hi - lo).days
        years = span_days / 365.25
        bdays = len(pd.bdate_range(lo, hi))
        per_day = d.groupby("day").size()

        print(f"\n{name}")
        print(f"  trades total            {len(d):>7}")
        print(f"  span                    {lo.date()} .. {hi.date()} "
              f"({years:.1f} yr)")
        print(f"  trades / calendar day   {len(d)/span_days:>7.2f}")
        print(f"  trades / business day   {len(d)/bdays:>7.2f}")
        print(f"  trades / active day     {len(d)/len(per_day):>7.2f}")
        print(f"  active days             {len(per_day):>7} of {bdays} "
              f"({len(per_day)/bdays*100:.1f}%)")
        print(f"  trades / year           {len(d)/years:>7.0f}")
        print(f"  trades / 60 business d  {len(d)/bdays*60:>7.1f}")

        print(f"  positions open per day:")
        counts = per_day.value_counts().sort_index()
        for k, v in counts.items():
            print(f"    {k:>2} on the same day  {v:>5} days  "
                  f"{v/bdays*100:>6.2f}% of business days")
        print(f"    mean concurrency on active days "
              f"{per_day.mean():.2f}, max {per_day.max()}")

    report("noise cells only", NOISE)
    report("5 OVR satellites only", SAT)
    report("FINAL BOOK -- all 7 cells", NOISE + SAT)

    # ---- what a single day looks like -------------------------------------
    print()
    print("=" * 88)
    print("DAYS THAT TRADE MORE THAN ONE CELL")
    print("=" * 88)
    d = allt[allt["cell"].isin(NOISE + SAT)]
    per_day = d.groupby("day").size()
    bdays = len(pd.bdate_range(d["day"].min(), d["day"].max()))
    print(f"  days with 0 trades  {(per_day.reindex(pd.bdate_range(d['day'].min(), d['day'].max())).fillna(0) == 0).sum():>5}"
          f"  ({(per_day.reindex(pd.bdate_range(d['day'].min(), d['day'].max())).fillna(0) == 0).mean()*100:.1f}%)")
    for k in (1, 2, 3):
        n = (per_day == k).sum()
        print(f"  days with {k} trade{'s' if k > 1 else ' '}  {n:>5}  "
              f"({n/bdays*100:.1f}%)")
    n = (per_day >= 4).sum()
    print(f"  days with 4+ trades {n:>5}  ({n/bdays*100:.1f}%)")

    # ---- does concurrency predict the daily loss? -------------------------
    print()
    print("=" * 88)
    print("DOES CONCURRENCY DRIVE THE DAILY LOSS?")
    print("=" * 88)
    daily = d.groupby("day")["r"].agg(["sum", "count"])
    for k in (1, 2, 3):
        sub = daily[daily["count"] == k]["sum"]
        if len(sub) < 5:
            continue
        print(f"  {k} trade{'s' if k > 1 else ' '}/day  n {len(sub):>5}  "
              f"mean {sub.mean():+.3f}R  sd {sub.std(ddof=1):.3f}R  "
              f"5th pct {sub.quantile(0.05):+.3f}R")
    multi = daily[daily["count"] >= 2]["sum"]
    single = daily[daily["count"] == 1]["sum"]
    print()
    print(f"  single-trade days  n {len(single):>5}  sd {single.std(ddof=1):.3f}R")
    print(f"  multi-trade days   n {len(multi):>5}  sd {multi.std(ddof=1):.3f}R")
    print("  A multi-trade day is the one that can breach a 5% limit at 3% risk")


if __name__ == "__main__":
    main()
