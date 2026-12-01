"""198 -- what the book actually returns in a year, with the stop in it.

Two different numbers get called "return" in prop trading and they are not
close to each other:

  account return   what the balance compounds at. This is the number the
                   strategy produces, and it is what a scaling plan keys off.
  fee return       what you make against what you paid for the challenge.
                   A $5,000 account that returns 40% a year is worth $2,000
                   of profit; if the challenge cost $300, that is a 6.7x on
                   the fee, and if it cost $1,500 it is 1.3x.

This file computes the first honestly, then states the second as a function of
a fee the reader supplies, because the fee is not in the tape.

Method: the daily return of the book is the weighted sum of each cell's daily R,
because the simulator sizes every trade at `risk * balance` and the weight is
that risk. So

    daily return = sum over cells of (cell daily R * cell weight)

and the year is the product of (1 + daily return) over the business days in it.
No compounding assumption is smuggled in: it is compounded because the account
compounds, and the arithmetic sum is printed next to it for comparison.

The stop is the 1.5 ATR stop on the OVR cells from 197, and gold is at 0.90%.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
for name, f in (("p170", "170_portfolio.py"), ("p195", "195_ovr_stop.py")):
    spec = importlib.util.spec_from_file_location(name, HERE / f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)

P = sys.modules["p170"]
p195 = sys.modules["p195"]

STOP_K = 1.5
XAU = 0.0090
SAT = 0.030
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": XAU}
DISTINCT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]
BOOK = {**NOISE, **{c: SAT for c in DISTINCT}}
SPLIT = 0.90


def stopped_columns(wide: pd.DataFrame, k: float) -> dict[str, pd.Series]:
    cols = {}
    for sym, timing in p195.TIMING.items():
        m1 = p195.p.load_m1(sym)
        daily = p195.p.daily_bars(m1, p195.SERV)
        tr = p195.baseline_r(p195.ovr_trades(sym, m1, daily, timing))
        st = p195.stop_overlay(tr, m1, k)
        st = st[np.isfinite(st["r"])].copy()
        st["day"] = p195.trade_day(st["t_in"])
        for cell, g in st.groupby("cell"):
            lab = (f"159:{sym} | OVR n=10 " if sym == "USDJPY"
                   else f"ovr:{sym} | OVR n=10 ")
            cols[lab + cell.split(" n=10 ")[1]] = g.groupby("day")["r"].sum()
    return {c: s.reindex(wide.index).fillna(0.0) for c, s in cols.items()}


def main() -> None:
    parts = P.load_tapes()
    _, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)
    stop_cols = stopped_columns(wide, STOP_K)

    def daily_series(use_stop: bool) -> pd.Series:
        out = pd.Series(0.0, index=wide.index)
        for c, w in BOOK.items():
            s = stop_cols[c] if (use_stop and c in stop_cols) else wide[c]
            out = out + s * w
        return out

    live = daily_series(True)
    lo = wide.loc[:, list(BOOK)].replace(0.0, np.nan).dropna(how="all").index
    lo, hi = lo.min(), lo.max()
    live = live.loc[lo:hi]
    bdays = pd.bdate_range(lo, hi)
    live = live.reindex(bdays).fillna(0.0)

    print("=" * 92)
    print("THE BOOK WITH THE STOP -- return on the account balance")
    print("=" * 92)
    print(f"span {lo.date()} .. {hi.date()}   {len(live)} business days "
          f"({len(live)/252:.2f} yr)")

    for tag, use in (("with stop", True), ("without stop", False)):
        s = daily_series(use).loc[lo:hi].reindex(bdays).fillna(0.0)
        yrs = len(s) / 252
        total = (1 + s).prod()
        cagr = total ** (1 / yrs) - 1
        arith = s.mean() * 252
        print(f"\n{tag}")
        print(f"  mean daily return        {s.mean()*100:>+8.4f}%")
        print(f"  sd daily                 {s.std(ddof=1)*100:>8.3f}%")
        print(f"  annualised, arithmetic   {arith*100:>+8.2f}%")
        print(f"  annualised, compounded   {cagr*100:>+8.2f}%")
        print(f"  total over the span      {(total-1)*100:>+8.1f}%")
        print(f"  Sharpe (252)             {s.mean()/s.std(ddof=1)*np.sqrt(252):>8.2f}")

    # ---- year by year ------------------------------------------------------
    print()
    print("=" * 92)
    print("YEAR BY YEAR -- realised, compounded, with the stop")
    print("=" * 92)
    s = live
    print(f"{'year':<8}{'days':>6}{'trades':>8}{'return':>10}{'max DD':>9}"
          f"{'best day':>10}{'worst day':>11}")
    for y, g in s.groupby(s.index.year):
        if len(g) < 20:
            continue
        eq = (1 + g).cumprod()
        dd = (eq / eq.cummax() - 1).min()
        print(f"{y:<8}{len(g):>6}{'':>8}{(eq.iloc[-1]-1)*100:>+9.1f}%"
              f"{dd*100:>8.1f}%{g.max()*100:>9.2f}%{g.min()*100:>10.2f}%")

    # ---- a year, bootstrapped ---------------------------------------------
    print()
    print("=" * 92)
    print("ONE YEAR AT A TIME -- 40,000 bootstrap years of 252 business days")
    print("=" * 92)
    rng = np.random.default_rng(20261201)
    arr = s.to_numpy(float)
    sims = 40_000
    picks = rng.integers(0, len(arr), size=(sims, 252))
    paths = arr[picks]
    eq = np.cumprod(1 + paths, axis=1)
    yr = eq[:, -1] - 1
    dds = (eq / np.maximum.accumulate(eq, axis=1) - 1).min(axis=1)

    print(f"  mean annual return       {yr.mean()*100:>+8.1f}%")
    print(f"  median                   {np.median(yr)*100:>+8.1f}%")
    print(f"  sd                       {yr.std(ddof=1)*100:>8.1f}%")
    print(f"  5th percentile           {np.percentile(yr, 5)*100:>+8.1f}%")
    print(f"  25th                     {np.percentile(yr, 25)*100:>+8.1f}%")
    print(f"  75th                     {np.percentile(yr, 75)*100:>+8.1f}%")
    print(f"  95th                     {np.percentile(yr, 95)*100:>+8.1f}%")
    print(f"  P(losing year)           {(yr < 0).mean()*100:>8.1f}%")
    print(f"  median max drawdown      {np.median(dds)*100:>+8.1f}%")
    print(f"  worst 5% max drawdown    {np.percentile(dds, 5)*100:>+8.1f}%")

    # ---- the funded stage is the same book, minus the split ----------------
    print()
    print("=" * 92)
    print("WHAT YOU KEEP -- 90% profit split on a $5,000 account")
    print("=" * 92)
    for q, lab in ((5, "bad year (5th pct)"), (50, "median year"),
                   (95, "good year (95th pct)")):
        r = np.percentile(yr, q)
        gross = 5_000 * r
        print(f"  {lab:<22} account {r*100:>+7.1f}%   "
              f"profit ${gross:>7,.0f}   you keep ${gross*SPLIT:>7,.0f}")

    print()
    print("  The consistency rule caps a single day at 50% of total profit")
    print("  before a payout can be requested. On a year-long run that is")
    print("  rarely binding -- it bites in the first weeks, when one fat day")
    print("  can be most of what the account has made.")

    # ---- does the funded account even survive the year? --------------------
    print()
    print("=" * 92)
    print("SURVIVAL -- the funded account carries the same 10% trailing limit")
    print("=" * 92)
    peak = np.maximum.accumulate(eq, axis=1)
    trail = eq / peak - 1.0
    breach = (trail <= -0.10).any(axis=1)
    first = np.where(breach, (trail <= -0.10).argmax(axis=1), 252)
    print(f"  P(10% trailing breach within a year)   {breach.mean()*100:>6.1f}%")
    print(f"  median day of breach                   {np.median(first[breach]):>6.0f}"
          if breach.any() else "")
    surv = ~breach
    if surv.any():
        print(f"  return if it survives the year         "
              f"{np.median(yr[surv])*100:>+6.1f}% (median)")
    dead = eq[np.arange(len(eq)), np.clip(first, 0, eq.shape[1] - 1)] - 1.0
    print(f"  return at the moment of breach         "
          f"{np.median(dead[breach])*100:>+6.1f}% (median)")
    print()
    print(f"  median max drawdown over a year        "
          f"{np.median(dds)*100:>+6.1f}%")
    print("  The limit is -10%. A median drawdown worse than the limit means")
    print("  the account dies in most years regardless of the annual return.")

    # ---- what one account is actually worth ---------------------------------
    print()
    print("=" * 92)
    print("WHAT ONE ACCOUNT IS WORTH -- profit realised before it dies")
    print("=" * 92)
    terminal = np.where(breach, dead, yr)
    print(f"  median profit per account   {np.median(terminal)*100:>+7.1f}%"
          f"   ${np.median(terminal)*5_000:>7,.0f} gross")
    print(f"  mean profit per account     {terminal.mean()*100:>+7.1f}%"
          f"   ${terminal.mean()*5_000:>7,.0f} gross")
    print(f"  5th percentile              {np.percentile(terminal, 5)*100:>+7.1f}%"
          f"   ${np.percentile(terminal, 5)*5_000:>7,.0f} gross")
    print(f"  95th percentile             {np.percentile(terminal, 95)*100:>+7.1f}%"
          f"   ${np.percentile(terminal, 95)*5_000:>7,.0f} gross")
    print()
    print(f"  after the 90% split, median ${np.median(terminal)*5_000*SPLIT:>7,.0f}")
    print("  That is the number to compare a challenge fee against, not the")
    print("  annualised return. The account does not get to compound for a")
    print("  year often enough for the annual number to mean anything.")

    # ---- what the fee has to be to make it worth it ------------------------
    print()
    print("=" * 92)
    print("AGAINST THE CHALLENGE FEE")
    print("=" * 92)
    med = np.median(yr) * 5_000 * SPLIT
    print(f"  median year, net of the split: ${med:,.0f} on a $5,000 account")
    print()
    print(f"{'fee':>10}{'break-even':>14}{'median year ROI':>18}")
    for fee in (200, 300, 400, 500, 800):
        print(f"${fee:>9,}{'1 yr':>14}{med/fee:>17.1f}x")
    print()
    print("  'break-even' is how long the median year takes to cover the fee.")
    print("  A challenge that costs more than the median year's net profit")
    print("  is a bet on a good year, not on the edge.")


if __name__ == "__main__":
    main()
