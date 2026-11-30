"""Annualised return per cell, from the saved tape.

bp is the trade's net return in basis points of the price paid, spread already
charged. So a year of trades at 100% notional returns:

    annual % = mean_bp * trades_per_year / 100

No leverage, no compounding across trades. This is the strategy's own return on
the notional it deploys.
"""
import numpy as np
import pandas as pd

t = pd.read_csv("159_paper_trades.csv", parse_dates=["date"])

rows = []
for label, g in t.groupby("label"):
    g = g.dropna(subset=["bp"])
    if len(g) < 5:
        continue
    span = max((g["date"].max() - g["date"].min()).days / 365.25, 1e-9)
    per_yr = len(g) / span
    ann = g["bp"].mean() * per_yr / 100.0
    oos = g[g["date"] >= "2025-01-01"]
    oos_span = max((oos["date"].max() - oos["date"].min()).days / 365.25, 1e-9) if len(oos) > 1 else np.nan
    oos_ann = (oos["bp"].mean() * len(oos) / oos_span / 100.0) if len(oos) > 2 else np.nan
    # compounded year-by-year, which is what an account actually sees
    yr = g.assign(y=g["date"].dt.year).groupby("y")["bp"].apply(
        lambda x: (np.prod(1 + x.to_numpy() / 1e4) - 1) * 100)
    rows.append({
        "label": label,
        "family": g["family"].iloc[0],
        "n": len(g),
        "per_yr": per_yr,
        "mean_bp": g["bp"].mean(),
        "ann_pct": ann,
        "oos_ann": oos_ann,
        "win": (g["bp"] > 0).mean() * 100,
        "yrs_pos": int((yr > 0).sum()),
        "yrs": len(yr),
    })

r = pd.DataFrame(rows).sort_values("ann_pct", ascending=False)
r.to_csv("162_annual_returns.csv", index=False)

print("=" * 118)
print("ANNUALISED RETURN PER CELL — 100% notional, spread charged, no leverage")
print("=" * 118)
print(f"{'cell':<34}{'family':<6}{'n':>5}{'/yr':>6}{'bp/trade':>10}{'ann %':>9}"
      f"{'OOS ann %':>11}{'win%':>7}{'pos yrs':>9}")
print("-" * 118)
for _, x in r.iterrows():
    if x["ann_pct"] <= 0:
        continue
    print(f"{x['label']:<34}{x['family']:<6}{x['n']:>5.0f}{x['per_yr']:>6.0f}"
          f"{x['mean_bp']:>10.2f}{x['ann_pct']:>8.2f}%{x['oos_ann']:>10.2f}%"
          f"{x['win']:>6.0f}%{x['yrs_pos']:>5.0f}/{x['yrs']:<3.0f}")

print()
print("-" * 118)
print("NEGATIVE CELLS (for completeness)")
print("-" * 118)
for _, x in r.iterrows():
    if x["ann_pct"] > 0:
        continue
    print(f"{x['label']:<34}{x['family']:<6}{x['n']:>5.0f}{x['per_yr']:>6.0f}"
          f"{x['mean_bp']:>10.2f}{x['ann_pct']:>8.2f}%{x['oos_ann']:>10.2f}%"
          f"{x['win']:>6.0f}%{x['yrs_pos']:>5.0f}/{x['yrs']:<3.0f}")

# Best per instrument, pooled over the sensible variants.
print()
print("=" * 118)
print("POOLED — both overreaction signs together, which is how it would be traded")
print("=" * 118)
o = t[(t.family == "OVR")].copy()
o["n"] = o.label.str.extract(r"n=(\d+)").astype(float)
o["tag"] = o.label.str.extract(r"(pos|neg)")
o["strat"] = o.label.str.extract(r"(S\d)")
for sym in ("USDJPY", "XAUUSD", "EURUSD"):
    for n in (10, 20, 30):
        for s in ("S1", "S2"):
            c = o[(o.label.str.startswith(sym)) & (o.n == n) & (o.strat == s)]
            if len(c) < 5:
                continue
            span = max((c["date"].max() - c["date"].min()).days / 365.25, 1e-9)
            per_yr = len(c) / span
            ann = c["bp"].mean() * per_yr / 100.0
            yr = c.assign(y=c["date"].dt.year).groupby("y")["bp"].apply(
                lambda x: (np.prod(1 + x.to_numpy() / 1e4) - 1) * 100)
            print(f"  {sym} n={n:2d} {s}  n={len(c):3d}  {per_yr:5.1f}/yr  "
                  f"{c['bp'].mean():+7.2f} bp  ->  {ann:+6.2f}%/yr   "
                  f"win {(c['bp'] > 0).mean()*100:3.0f}%   "
                  f"positive years {int((yr > 0).sum())}/{len(yr)}")
