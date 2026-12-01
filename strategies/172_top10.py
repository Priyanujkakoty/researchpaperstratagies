"""172 -- every paper book, ranked by phase-1 pass rate. No incumbent.

The first version of this file swept all 55 eligible cells against all 5 risk
levels across singles, pairs and triples: 139,875 simulations, ~20 minutes, and
an unbounded matrix cache that reached 2.2 GB before it was killed.

That search was wrong in design, not just slow. Enumerating C(55,3) = 26,235
books is not a search, it is a census of books that cannot win. A cell with
m/d below the best cell's cannot improve a book's m/d unless its correlation is
negative enough to compensate, and no cell in this corpus is.

So: rank by daily Sharpe first (cheap, no simulation), keep the top POOL cells,
and search exhaustively inside that. The pruning rule is stated so it can be
argued with.

Cost: ~5,500 sims instead of 140,000, no cache, hard wall-clock cap.

Ranking is pass rate. Every row carries failDaily and failDD, because a pass
rate bought with a 45% daily-breach rate is a coin flip and the number alone
will not say so.
"""

from __future__ import annotations

import importlib.util
import itertools
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
spec = importlib.util.spec_from_file_location("p170", HERE / "170_portfolio.py")
P = importlib.util.module_from_spec(spec)
sys.modules["p170"] = P
spec.loader.exec_module(P)

DAYS = 60
RISKS = (0.010, 0.015, 0.020, 0.025, 0.030)
SCREEN_SIMS = 3_000
FINAL_SIMS = 20_000
MIN_N = 40
POWERED = 200             # trades a cell needs to enter a *book*, not just the table
POOL = 14                 # cells allowed into the combination search
MAX_K = 4                 # deepest book searched
WALL_CAP = 240.0          # seconds; report what is done rather than run forever

# Repo has already shown these are a long position in the S&P with a rule on
# top (S&P long-beta trap: excess t 0.36-1.02). Shown, flagged, not hidden.
LONG_BETA = {"donn:ORB", "donn:GapFade", "donn:SidGap", "donn:Rebound",
             "orb5:as_written", "orb5:long_only", "orb5:short_only",
             "orb5:reversed"}


def main() -> None:
    t0 = time.time()
    parts = P.load_tapes()
    allt, wide_raw, cal = P.build(parts)
    wide, alias = P.dedup(wide_raw)
    print(f"loaded {time.time()-t0:.2f}s   deduplicated cells {len(wide.columns)}"
          f"   collapsed {len(alias)}")

    n_by = allt.groupby("cell")["r"].count()
    pool_all = [c for c in wide.columns if int(n_by.get(c, 0)) >= MIN_N]

    # ---- stage 0: rank by daily Sharpe, no simulation
    rank = []
    for c in pool_all:
        mat, d = P.book_matrix(wide, [c])
        sd = float(np.std(d, ddof=1))
        if sd > 0:
            rank.append((c, float(np.mean(d) / sd)))
    rank.sort(key=lambda x: -x[1])
    # A cell with 50 trades over ten years cannot be distinguished from noise.
    # It may sit in the single-cell table, it may not enter a book.
    rank = [(c, v) for c, v in rank if int(n_by.get(c, 0)) >= POWERED]
    pool = [c for c, _ in rank[:POOL]]

    print(f"\neligible cells {len(pool_all)}   searching top {POOL} by daily Sharpe:")
    for c, v in rank[:POOL]:
        print(f"   {v:.4f}  {c}")
    print(f"   ... {len(rank)-POOL} more cells excluded from combination search")

    rules = P.MODELS["compliant"]
    rows = []
    stop = False

    def run(cells, risk, sims):
        mat, _ = P.book_matrix(wide, list(cells))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, risk, rules, DAYS, sims=sims))

    for k in range(1, MAX_K + 1):
        combos = list(itertools.combinations(pool, k))
        print(f"\nsize {k}: {len(combos):,} books x {len(RISKS)} risks "
              f"= {len(combos)*len(RISKS):,} sims   [{time.time()-t0:.0f}s]")
        for i, combo in enumerate(combos):
            mat, _ = P.book_matrix(wide, list(combo))
            if len(mat) < 100:
                continue
            for risk in RISKS:
                s = P.summarise(P.simulate(mat, risk, rules, DAYS,
                                           sims=SCREEN_SIMS))
                rows.append({"k": k, "book": " + ".join(combo), "risk": risk,
                             **s})
            if time.time() - t0 > WALL_CAP:
                print(f"  wall cap hit after {i+1}/{len(combos)} books")
                stop = True
                break
        if stop:
            break

    sweep = pd.DataFrame(rows)
    sweep.to_csv(RES / "172_sweep.csv", index=False)
    print(f"\nsweep rows {len(sweep):,}   {time.time()-t0:.1f}s")

    # ---- confirm the top at full path count
    top = sweep.sort_values("pass", ascending=False).head(40)
    final = []
    for _, r in top.iterrows():
        s = run(r["book"].split(" + "), float(r["risk"]), FINAL_SIMS)
        if s:
            final.append({"k": int(r["k"]), "book": r["book"],
                          "risk": float(r["risk"]), **s})
    final = pd.DataFrame(final).sort_values("pass", ascending=False)
    final.to_csv(RES / "172_top.csv", index=False)

    print()
    print("=" * 118)
    print("TOP 10 BY PHASE-1 PASS RATE -- paper strategies only, 60 days, compliant")
    print("=" * 118)
    print(f"{'#':>3} {'book':<60}{'k':>3}{'risk':>7}{'pass%':>8}"
          f"{'failDay':>9}{'failDD':>8}{'med d':>7}")
    for i, (_, r) in enumerate(final.head(10).iterrows(), 1):
        lb = " *LB" if any(c in LONG_BETA for c in r["book"].split(" + ")) else ""
        print(f"{i:>3} {(r['book'] + lb)[:59]:<60}{r['k']:>3}"
              f"{r['risk']*100:6.2f}%{r['pass']:8.2f}{r['fail_daily']:9.2f}"
              f"{r['fail_max']:8.2f}{r['days']:7.0f}")

    print("\n*LB = long-beta cell. Scores, does not hold: excess over buy-and-hold"
          " is t 0.36-1.02.")

    clean = final[~final["book"].apply(
        lambda b: any(c in LONG_BETA for c in b.split(" + ")))]
    clean = clean[clean["fail_daily"] < 25.0]
    if len(clean):
        b = clean.iloc[0]
        print()
        print("=" * 118)
        print("BEST CLEAN BOOK -- no long-beta cell, daily breach under 25%")
        print("=" * 118)
        print(f"  {b['book']}")
        print(f"  risk {b['risk']*100:.2f}%/cell   pass {b['pass']:.2f}% "
              f"+-{b['se']:.2f}   daily {b['fail_daily']:.2f}%   "
              f"dd {b['fail_max']:.2f}%   timeout {b['timeout']:.2f}%   "
              f"median {b['days']:.0f}d")
    print(f"\ntotal wall {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
