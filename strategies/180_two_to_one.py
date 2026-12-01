"""180 -- the 2:1 cells, scored the way the account scores them.

`178`/`179` establish that a 1:1 payoff with a 60% win rate does not exist here.
A 1:2 payoff (risk 1, reward 2) with a 50%+ win rate does -- but only inside the
overreaction family, and only on the negative-overreaction subsets.

A 2:1 payoff at a 58% win rate is +0.33R per trade. That is four times the best
cell in the repo. It also trades about eleven times a year, which is the number
that decides whether it can pass a 60-business-day phase at all.

So this file does two things: ranks the 2:1 cells on their own numbers, then
runs each one through the prop simulator at every risk the rules allow, and
reports what risk would actually be needed to reach +10% inside the window.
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

RISKS = (0.0025, 0.005, 0.0075, 0.010, 0.015, 0.020)
SIMS = 20_000
TARGET = 0.10
DAILY_CAP = 0.05


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    # every cell that is roughly 2:1 with a 50%+ win rate
    cand = []
    for cell, g in allt.groupby("cell"):
        r = g["r"].to_numpy(float)
        r = r[np.isfinite(r)]
        if len(r) < 20:
            continue
        w, l = r[r > 0], r[r <= 0]
        if len(w) < 3 or len(l) < 3:
            continue
        payoff = abs(w.mean() / l.mean())
        win = len(w) / len(r)
        if payoff >= 1.8 and win >= 0.50:
            cand.append({
                "cell": cell, "n": len(r), "win": win, "payoff": payoff,
                "exp": r.mean(), "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))),
                "trades_yr": len(r) / 4.4,
            })

    df = pd.DataFrame(cand).sort_values("n", ascending=False)
    print("=" * 96)
    print("CELLS WITH PAYOFF >= 1.8 AND WIN RATE >= 50%")
    print("=" * 96)
    print(f"{'cell':<40}{'n':>5}{'win%':>7}{'payoff':>8}{'expR':>8}"
          f"{'t':>7}{'tr/yr':>7}")
    for _, r in df.iterrows():
        print(f"{r['cell']:<40}{int(r['n']):>5}{r['win']*100:>7.1f}"
              f"{r['payoff']:>8.2f}{r['exp']:>+8.3f}{r['t']:>7.2f}"
              f"{r['trades_yr']:>7.1f}")

    print()
    print("=" * 96)
    print("WHAT 60 BUSINESS DAYS ACTUALLY CONTAINS")
    print("=" * 96)
    print(f"{'cell':<40}{'tr/yr':>7}{'tr/60d':>8}{'R/60d':>8}"
          f"{'risk needed':>13}{'legal?':>9}")
    for _, r in df.iterrows():
        per60 = r["trades_yr"] * 60 / 260.25
        driftR = per60 * r["exp"]
        need = TARGET / driftR if driftR > 0 else np.inf
        print(f"{r['cell']:<40}{r['trades_yr']:>7.1f}{per60:>8.2f}"
              f"{driftR:>+8.2f}{need*100:>12.1f}%"
              f"{'yes' if need <= DAILY_CAP else 'NO':>9}")

    print()
    print("risk needed = the per-trade risk that turns the expected R over the")
    print("window into +10%. Above 5% it is illegal: one loss breaches the day.")

    print()
    print("=" * 96)
    print("PROP SIMULATION -- the best-powered 2:1 cells")
    print("=" * 96)
    best = df[df["n"] >= 40].head(3)
    hdr = (f"{'cell':<34}{'risk':>7}{'pass%':>8}{'failDay':>9}"
           f"{'failDD':>8}{'timeout':>9}{'med d':>7}")
    for _, r in best.iterrows():
        cell = r["cell"]
        print()
        print(cell)
        print(hdr)
        for risk in RISKS:
            dfm = pd.DataFrame({cell: wide[cell] * (risk / 0.01)}, index=wide.index)
            mat, _ = P.book_matrix(dfm, [cell])
            if len(mat) < 100:
                continue
            s = P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                       sims=SIMS))
            print(f"{'':<34}{risk*100:>6.2f}%{s['pass']:>8.2f}"
                  f"{s['fail_daily']:>9.2f}{s['fail_max']:>8.2f}"
                  f"{s['timeout']:>9.2f}{s['days']:>7.0f}")


if __name__ == "__main__":
    main()
