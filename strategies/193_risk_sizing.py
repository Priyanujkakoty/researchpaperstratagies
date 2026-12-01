"""193 -- what the book actually risks, per trade and per day.

The weights are per-cell risk, not per-trade risk, and those differ once several
cells fire together. Three numbers matter and only one of them is usually quoted:

  risk per trade        the fraction of balance lost if that trade hits its 1R
  risk per day          what the day can lose if every live cell goes wrong
  worst single trade    the tail, in % of balance, which is the only number that
                        can breach a limit by itself

The third is where this book has a real problem, so it is reported first.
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

NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
SAT = {
    "159:USDJPY | OVR n=10 neg S1": 0.030,
    "159:USDJPY | OVR n=10 pos S1": 0.030,
    "159:USDJPY | OVR n=10 neg S2": 0.030,
    "ovr:AUDUSD | OVR n=10 pos S2": 0.030,
    "ovr:AUDUSD | OVR n=10 neg S2": 0.030,
}
BOOK = {**NOISE, **SAT}
DAILY_LIMIT = 0.05


def main() -> None:
    parts = P.load_tapes()
    allt = pd.concat(parts, ignore_index=True).dropna(subset=["cell", "day", "r"])

    print("=" * 92)
    print("RISK PER TRADE, AS CONFIGURED")
    print("=" * 92)
    print(f"{'cell':<36}{'risk':>7}{'n':>6}{'worst R':>9}{'worst %':>9}"
          f"{'breach?':>9}")
    for cell, risk in BOOK.items():
        g = allt[allt["cell"] == cell]
        if g.empty:
            continue
        worst_r = g["r"].min()
        worst_pct = worst_r * risk
        print(f"{cell:<36}{risk*100:>6.2f}%{len(g):>6}{worst_r:>9.2f}"
              f"{worst_pct*100:>8.2f}%"
              f"{'YES' if abs(worst_pct) >= DAILY_LIMIT else '-':>9}")

    print()
    print("'worst %' is the balance lost by that cell's worst trade at its own")
    print("weight. Anything at or beyond -5.00% breaches the daily limit alone.")

    # ---- the XAUUSD problem ----------------------------------------------
    print()
    print("=" * 92)
    print("THE SINGLE-TRADE PROBLEM")
    print("=" * 92)
    g = allt[allt["cell"] == "noise:XAUUSD"]
    worst = g["r"].min()
    print(f"  noise:XAUUSD worst trade   {worst:+.2f}R")
    for risk in (0.0050, 0.0075, 0.0100, 0.0125, 0.0150):
        pct = worst * risk
        print(f"    at {risk*100:>4.2f}% risk -> {pct*100:>6.2f}% of balance "
              f"{'BREACH' if abs(pct) >= DAILY_LIMIT else 'ok'}")
    safe = DAILY_LIMIT / abs(worst)
    print(f"  largest weight that cannot breach alone: {safe*100:.2f}%")

    # ---- risk per day -----------------------------------------------------
    print()
    print("=" * 92)
    print("RISK PER DAY -- what is at stake when several cells are live")
    print("=" * 92)
    d = allt[allt["cell"].isin(BOOK)]
    d = d.assign(risk=d["cell"].map(BOOK), pct=d["r"] * d["cell"].map(BOOK))
    per_day = d.groupby("day").agg(
        trades=("r", "size"),
        risk_sum=("risk", "sum"),
        worst_case=("risk", "sum"),
        pnl=("pct", "sum"),
    )
    bdays = len(pd.bdate_range(d["day"].min(), d["day"].max()))
    print(f"  business days {bdays}")
    print(f"  mean risk deployed per day      {per_day['risk_sum'].mean()*100:>6.2f}%")
    print(f"  mean risk on days that trade    "
          f"{per_day.loc[per_day['trades'] > 0, 'risk_sum'].mean()*100:>6.2f}%")
    print(f"  max risk deployed in one day    {per_day['risk_sum'].max()*100:>6.2f}%")
    print()
    print(f"{'cells live':<12}{'days':>7}{'risk that day':>15}{'share of 5%':>13}")
    for k in range(0, 6):
        sub = per_day[per_day["trades"] == k]
        if sub.empty:
            continue
        r = sub["risk_sum"].mean()
        print(f"{k:<12}{len(sub):>7}{r*100:>14.2f}%{r/DAILY_LIMIT*100:>12.0f}%")

    print()
    print(f"  days where deployed risk alone exceeds the 5% limit: "
          f"{(per_day['risk_sum'] >= DAILY_LIMIT).sum()} "
          f"({(per_day['risk_sum'] >= DAILY_LIMIT).mean()*100:.1f}%)")

    # ---- what actually happened -------------------------------------------
    print()
    print("=" * 92)
    print("WHAT ACTUALLY HAPPENED -- realised daily P&L, not the risk taken")
    print("=" * 92)
    pnl = per_day["pnl"]
    print(f"  mean daily P&L          {pnl.mean()*100:+.3f}% of balance")
    print(f"  sd                      {pnl.std(ddof=1)*100:.3f}%")
    print(f"  worst day               {pnl.min()*100:+.2f}%")
    print(f"  1st percentile          {pnl.quantile(0.01)*100:+.2f}%")
    print(f"  5th percentile          {pnl.quantile(0.05)*100:+.2f}%")
    print(f"  days at or past -5%     {(pnl <= -DAILY_LIMIT).sum()} "
          f"({(pnl <= -DAILY_LIMIT).mean()*100:.2f}%)")

    # ---- the honest sizing -------------------------------------------------
    print()
    print("=" * 92)
    print("SIZING THAT CANNOT BREACH ON ONE TRADE")
    print("=" * 92)
    print(f"{'cell':<36}{'worst R':>9}{'max weight':>12}{'current':>9}")
    for cell in BOOK:
        g = allt[allt["cell"] == cell]
        if g.empty:
            continue
        w = g["r"].min()
        cap = DAILY_LIMIT / abs(w) if w < 0 else np.inf
        print(f"{cell:<36}{w:>9.2f}{cap*100:>11.2f}%{BOOK[cell]*100:>8.2f}%")
    print()
    print("  A weight at the cap still breaches if a second cell loses that day.")
    print("  The cap is a floor on safety, not a target.")


if __name__ == "__main__":
    main()
