"""Post-hoc read on the two clusters that came out positive, from the saved tape."""
import numpy as np
import pandas as pd

t = pd.read_csv("159_paper_trades.csv", parse_dates=["date"])


def st(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def split(df, fam, sym):
    d = df[(df.family == fam) & df.label.str.startswith(sym)].copy()
    d["n"] = d.label.str.extract(r"n=(\d+)").astype(float)
    d["tag"] = d.label.str.extract(r"(pos|neg)")
    d["strat"] = d.label.str.extract(r"(S\d)")
    return d


print("=" * 92)
print("USDJPY overreactions — pooled across both signs")
print("=" * 92)
u = split(t, "OVR", "USDJPY")
for n in (10, 20, 30):
    for s in ("S1", "S2"):
        c = u[(u.n == n) & (u.strat == s)]
        o = c[c.date >= "2025-01-01"]
        print(f"  n={n:2.0f} {s}  all: N={len(c):3d} meanR {c.r.mean():+.3f} "
              f"t {st(c.r):5.2f} win {(c.r > 0).mean()*100:4.0f}%   |   "
              f"OOS: N={len(o):2d} meanR {o.r.mean():+.3f} t {st(o.r):5.2f}")

print()
print("USDJPY OVR n=10 S1, year by year")
c = u[(u.n == 10) & (u.strat == "S1")].assign(yr=lambda x: x.date.dt.year)
print(c.groupby("yr")["r"].agg(["count", "mean", "sum"]).round(3).to_string())

print()
print("=" * 92)
print("XAUUSD overreactions — S1 only, by sign")
print("=" * 92)
x = split(t, "OVR", "XAUUSD")
for n in (10, 20, 30):
    for tag in ("pos", "neg"):
        c = x[(x.n == n) & (x.tag == tag) & (x.strat == "S1")]
        print(f"  n={n:2.0f} {tag}  N={len(c):3d} meanR {c.r.mean():+.3f} "
              f"t {st(c.r):5.2f} win {(c.r > 0).mean()*100:4.0f}%")

print()
print("=" * 92)
print("XAUUSD VP-MACD, the only cell that reached t >= 1.5")
print("=" * 92)
v = t[(t.family == "VPM") & t.label.str.startswith("XAUUSD")].copy()
v["delta"] = v.label.str.extract(r"d=([\d.]+)").astype(float)
for d, g in v.groupby("delta"):
    o = g[g.date >= "2025-01-01"]
    print(f"  delta {d:.2f}  N={len(g):3d} meanR {g.r.mean():+.3f} t {st(g.r):5.2f}  |  "
          f"OOS N={len(o):2d} meanR {o.r.mean():+.3f} t {st(o.r):5.2f}")
print()
g = v[v.delta == 0.94].assign(yr=lambda z: z.date.dt.year)
print("XAUUSD VPM d=0.94, year by year")
print(g.groupby("yr")["r"].agg(["count", "mean", "sum"]).round(3).to_string())
