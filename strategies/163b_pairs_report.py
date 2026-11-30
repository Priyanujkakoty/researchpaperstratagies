"""Report for ssrn-4771108 from the saved tape, without re-running the screens."""
import numpy as np
import pandas as pd

IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")
COSTS = (0.0, 1.0, 2.0, 5.0)


def tstat(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def gate(s):
    if s["n"] == 0:
        return "NO TRADES"
    f = []
    if s["per_yr"] < 8:
        f.append("few")
    if not s["IS_mean"] > 0:
        f.append("IS<=0")
    if not s["OOS_mean"] > 0:
        f.append("OOS<=0")
    if not s["OOS_t"] >= 1.5:
        f.append("OOSt<1.5")
    if not s["OOS_n"] >= 40:
        f.append("OOSn<40")
    if not s["drag"] <= 0.10:
        f.append("drag>10%")
    return "PASS" if not f else "FAIL: " + ",".join(f)


t = pd.read_csv("163_pairs_trades.csv", parse_dates=["date", "exit_date"])
t["gross_bp"] = t["gross"] * 1e4

print("=" * 128)
print("ssrn-4771108  Cointegration-Based Strategies in Forex Pairs Trading")
print("Lemishko & Landi. 21 unordered pairs, 7 USD crosses, train 257 / test 21,")
print("cost 2 bp round trip. Universe 2010-06-29 -> 2026-11-27 (EURUSD history bound).")
print("=" * 128)
print(f"{'cell':<36}{'n':>6}{'/yr':>6}{'pairs':>6}{'meanR':>8}{'t':>7}{'win':>7}"
      f"{'drag':>7}{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
print("-" * 128)

for cell, g in t.groupby("cell", sort=False):
    g = g.copy()
    g["bp"] = g["gross_bp"] - 2.0
    g["r"] = g["bp"] / (g["atr"] * 1e4)
    g["drag"] = 2.0 / (g["atr"] * 1e4)
    is_ = g[g["date"] <= IS_END]["r"]
    oos = g[g["date"] >= OOS_START]["r"]
    span = max((g["date"].max() - g["date"].min()).days / 365.25, 1e-9)
    s = dict(n=len(g), per_yr=len(g) / span, meanR=g["r"].mean(), t=tstat(g["r"]),
             win=(g["r"] > 0).mean(), drag=g["drag"].median(), bp=g["bp"].mean(),
             IS_mean=is_.mean() if len(is_) else np.nan,
             OOS_n=len(oos), OOS_mean=oos.mean() if len(oos) else np.nan,
             OOS_t=tstat(oos))
    print(f"{cell:<36}{s['n']:>6}{s['per_yr']:>6.0f}{g['pair'].nunique():>6}"
          f"{s['meanR']:>8.3f}{s['t']:>7.2f}{s['win']*100:>6.1f}%"
          f"{s['drag']*100:>6.1f}%{s['bp']:>8.2f}{s['OOS_n']:>7}"
          f"{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}   {gate(s)}")

print()
print("=" * 128)
print("COST GRID — mean bp per trade")
print("=" * 128)
print(f"{'cell':<36}" + "".join(f"{c:>13.0f}bp" for c in COSTS))
for cell, g in t.groupby("cell", sort=False):
    line = f"{cell:<36}"
    for c in COSTS:
        line += f"{g['gross_bp'].mean() - c:>15.3f}"
    print(line)

print()
print("=" * 128)
print("PER-PAIR, cointegration lam=1 exit=cross0 — which crosses carry it")
print("=" * 128)
g = t[t["cell"] == "cointegration lam=1 exit=cross0"].copy()
g["bp"] = g["gross_bp"] - 2.0
g["r"] = g["bp"] / (g["atr"] * 1e4)
rows = []
for pair, h in g.groupby("pair"):
    o = h[h["date"] >= OOS_START]
    rows.append(dict(pair=pair, n=len(h), meanR=h["r"].mean(), t=tstat(h["r"]),
                     win=(h["r"] > 0).mean() * 100, bp=h["bp"].mean(),
                     oos_n=len(o), oos_r=o["r"].mean() if len(o) else np.nan))
r = pd.DataFrame(rows).sort_values("meanR", ascending=False)
print(f"{'pair':<12}{'n':>6}{'meanR':>8}{'t':>7}{'win':>7}{'bp':>9}{'OOS n':>7}{'OOS R':>8}")
for _, x in r.iterrows():
    print(f"{x['pair']:<12}{x['n']:>6.0f}{x['meanR']:>8.3f}{x['t']:>7.2f}"
          f"{x['win']:>6.0f}%{x['bp']:>9.2f}{x['oos_n']:>7.0f}{x['oos_r']:>8.3f}")
print(f"\n{(r['meanR'] > 0).sum()} of {len(r)} pairs positive at 2 bp")
