"""181 -- can sparse high-expectancy cells be stacked into throughput?

The idea is sound: eleven trades a year is too few, so find ten rules that each
trade eleven times a year and run them together. The question is whether those
ten rules are ten different bets or the same bet wearing ten parameter sets.

This matters because the overreaction family is one event per day per pair. A
negative overreaction day at n=10, n=20 and n=30 is largely the same set of
days. Stacking them adds risk to one event, not trades to the calendar.

Measured here:
  - how many DISTINCT instrument-days the candidate set actually covers
  - pairwise same-day overlap between candidates
  - the combined book's daily-R correlation structure
  - the prop simulation, which is the only number that decides anything
"""

from __future__ import annotations

import importlib.util
import itertools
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
MIN_EXP = 0.15      # mean R a candidate must clear
MIN_N = 20          # trades it must have


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    # ---- candidates: sparse but strong ------------------------------------
    rows = []
    for cell, g in allt.groupby("cell"):
        r = g["r"].to_numpy(float)
        r = r[np.isfinite(r)]
        if len(r) < MIN_N:
            continue
        w, l = r[r > 0], r[r <= 0]
        if len(w) < 3 or len(l) < 3:
            continue
        exp = r.mean()
        if exp < MIN_EXP:
            continue
        rows.append({
            "cell": cell,
            "n": len(r),
            "exp": exp,
            "win": len(w) / len(r),
            "payoff": abs(w.mean() / l.mean()),
            "t": exp / (r.std(ddof=1) / np.sqrt(len(r))),
            "days": g["day"].nunique(),
        })
    cand = pd.DataFrame(rows).sort_values("exp", ascending=False)
    # dedup() drops cells that are duplicates of a better one; a candidate that
    # did not survive that cannot be booked, so it cannot be stacked either
    cand = cand[cand["cell"].isin(wide.columns)].reset_index(drop=True)

    print("=" * 100)
    print(f"CANDIDATES -- mean R >= {MIN_EXP}, n >= {MIN_N}")
    print("=" * 100)
    print(f"{'cell':<40}{'n':>5}{'expR':>8}{'win%':>7}{'payoff':>8}"
          f"{'t':>7}{'days':>6}")
    for _, r in cand.iterrows():
        print(f"{r['cell']:<40}{int(r['n']):>5}{r['exp']:>+8.3f}"
              f"{r['win']*100:>7.1f}{r['payoff']:>8.2f}{r['t']:>7.2f}"
              f"{int(r['days']):>6}")

    cells = cand["cell"].tolist()
    if len(cells) < 2:
        print("\nnot enough candidates to combine")
        return

    # ---- are they different bets? ----------------------------------------
    print()
    print("=" * 100)
    print("SAME-DAY OVERLAP -- share of days where both cells trade")
    print("=" * 100)
    live = {c: set(allt.loc[allt["cell"] == c, "day"]) for c in cells}
    print(f"{'pair':<62}{'overlap':>10}{'jaccard':>9}")
    worst = []
    for a, b in itertools.combinations(cells, 2):
        inter = len(live[a] & live[b])
        if inter == 0:
            continue
        jac = inter / len(live[a] | live[b])
        worst.append((jac, a, b, inter))
    worst.sort(reverse=True)
    for jac, a, b, inter in worst[:10]:
        print(f"{a[:30] + ' | ' + b[:28]:<62}{inter:>10}{jac:>9.2f}")

    union_days = len(set().union(*live.values()))
    print()
    print(f"candidates {len(cells)}, summed trade-days {sum(len(v) for v in live.values())}")
    print(f"distinct trade-days across all of them: {union_days}")
    print(f"diversity gain: {union_days / max(len(v) for v in live.values()):.2f}x "
          f"over the single busiest cell")

    # ---- the combined book -------------------------------------------------
    print()
    print("=" * 100)
    print("PROP SIMULATION -- the sparse cells stacked at a fixed total risk")
    print("=" * 100)

    def run(cells_used, per_cell_risk, label):
        df = pd.DataFrame({c: wide[c] * (per_cell_risk / 0.01) for c in cells_used},
                          index=wide.index)
        mat, _ = P.book_matrix(df, list(cells_used))
        if len(mat) < 100:
            return None
        s = P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                   sims=SIMS))
        print(f"{label:<44}{per_cell_risk*100:>6.2f}%{s['pass']:>9.2f}"
              f"{s['fail_daily']:>9.2f}{s['fail_max']:>8.2f}"
              f"{s['timeout']:>9.2f}{s['days']:>7.0f}")
        return s

    hdr = (f"{'book':<44}{'risk':>7}{'pass%':>9}{'failDay':>9}"
           f"{'failDD':>8}{'timeout':>9}{'med d':>7}")
    print(hdr)
    # every candidate, equal risk each
    for per in (0.0025, 0.005, 0.0075, 0.010):
        run(cells, per, f"all {len(cells)} candidates, equal risk")

    print()
    # the same total risk spent on the two noise cells, for comparison
    base = ["noise:USDJPY", "noise:XAUUSD"]
    for per in (0.0075, 0.010, 0.015):
        run(base, per, "noise 2-cell, per cell")

    # ---- correlation of the stacked book -----------------------------------
    print()
    print("=" * 100)
    print("IS THE STACK ONE BET? daily-R correlation of the candidates")
    print("=" * 100)
    corr = wide[cells].corr()
    off = corr.where(~np.eye(len(cells), dtype=bool)).stack()
    print(f"mean pairwise correlation  {off.mean():+.3f}")
    print(f"median                    {off.median():+.3f}")
    print(f"max                       {off.max():+.3f}")
    print()
    print("A stack of near-identical cells has a high mean correlation and adds")
    print("risk without adding calendar coverage. That is the thing to check.")


if __name__ == "__main__":
    main()
