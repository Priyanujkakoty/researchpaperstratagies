"""178 -- which cell pays 1:1 and wins more than 60% of the time?

A 1:1 payoff means the average winner and the average loser are the same size.
With that constraint the breakeven win rate is exactly 50%, so a 60% win rate is
a +10 pp margin. That is a different shape of edge from the noise cells, which
win 52% and pay 1.23 -- and it is a shape some people can actually hold through
a drawdown, because it does not depend on a tail arriving.

Every tape in the repo is scanned. The filters are:

  win rate        >= 0.60
  payoff          0.85 .. 1.15   (avg win / avg loss, symmetric)
  n               >= 100         (so the number is not a fluke of 20 trades)

Payoff is computed on the realised trade distribution, not on the nominal
target, because the nominal target is not what the account experiences.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

RES = Path(__file__).resolve().parent.parent / "results"

TAPES = [
    ("152_prop_book_trades.csv", "symbol", "noise:"),
    ("159_paper_trades.csv", "label", "159:"),
    ("163_pairs_trades.csv", "cell", "pairs:"),
    ("164_ovr_newpairs_trades.csv", "label", "ovr:"),
    ("165_donninger_trades.csv", "cell", "donn:"),
    ("167_orb5_trades.csv", "cell", "orb5:"),
]


def load() -> pd.DataFrame:
    out = []
    for fn, lab, pre in TAPES:
        p = RES / fn
        if not p.exists():
            continue
        f = pd.read_csv(p)
        if lab not in f.columns or "r" not in f.columns:
            continue
        out.append(pd.DataFrame({
            "cell": pre + f[lab].astype(str),
            "r": pd.to_numeric(f["r"], errors="coerce"),
        }))
    p = RES / "166_hp_trades.csv"
    if p.exists():
        f = pd.read_csv(p)
        out.append(pd.DataFrame({
            "cell": "hp:" + f["pair"].astype(str) + "|" + f["cell"].astype(str),
            "r": pd.to_numeric(f["r"], errors="coerce"),
        }))
    d = pd.concat(out, ignore_index=True)
    return d[np.isfinite(d["r"])]


def profile(r: np.ndarray) -> dict:
    w, l = r[r > 0], r[r <= 0]
    if len(w) < 5 or len(l) < 5:
        return {}
    return {
        "n": len(r),
        "win": len(w) / len(r),
        "avg_w": w.mean(),
        "avg_l": l.mean(),
        "payoff": abs(w.mean() / l.mean()),
        "exp": r.mean(),
        "worst": r.min(),
        "best": r.max(),
        "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))),
    }


def main() -> None:
    d = load()
    rows = []
    for cell, g in d.groupby("cell"):
        s = profile(g["r"].to_numpy())
        if s:
            s["cell"] = cell
            rows.append(s)
    df = pd.DataFrame(rows)

    print("=" * 104)
    print("CELLS THAT ARE 1:1 (payoff 0.85-1.15) AND WIN >= 60%")
    print("=" * 104)
    hit = df[(df.payoff.between(0.85, 1.15)) & (df.win >= 0.60) & (df.n >= 100)]
    if hit.empty:
        print("none")
    else:
        hit = hit.sort_values("win", ascending=False)
        print(f"{'cell':<44}{'n':>6}{'win%':>7}{'payoff':>8}{'expR':>8}"
              f"{'t':>7}{'worst':>7}")
        for _, r in hit.iterrows():
            print(f"{r['cell']:<44}{int(r['n']):>6}{r['win']*100:>7.1f}"
                  f"{r['payoff']:>8.2f}{r['exp']:>+8.4f}{r['t']:>7.2f}"
                  f"{r['worst']:>7.2f}")

    print()
    print("=" * 104)
    print("ALL CELLS WITH WIN >= 60% (any payoff), n >= 100 -- ranked by win rate")
    print("=" * 104)
    hi = df[(df.win >= 0.60) & (df.n >= 100)].sort_values("win", ascending=False)
    if hi.empty:
        print("none")
    else:
        print(f"{'cell':<44}{'n':>6}{'win%':>7}{'payoff':>8}{'expR':>8}"
              f"{'t':>7}{'worst':>7}")
        for _, r in hi.iterrows():
            print(f"{r['cell']:<44}{int(r['n']):>6}{r['win']*100:>7.1f}"
                  f"{r['payoff']:>8.2f}{r['exp']:>+8.4f}{r['t']:>7.2f}"
                  f"{r['worst']:>7.2f}")

    print()
    print("=" * 104)
    print("HOW CLOSE DOES THE WHOLE SET GET? best payoff-symmetric cells by win")
    print("=" * 104)
    sym = df[df.payoff.between(0.90, 1.10) & (df.n >= 100)].sort_values(
        "win", ascending=False).head(15)
    print(f"{'cell':<44}{'n':>6}{'win%':>7}{'payoff':>8}{'expR':>8}{'t':>7}")
    for _, r in sym.iterrows():
        print(f"{r['cell']:<44}{int(r['n']):>6}{r['win']*100:>7.1f}"
              f"{r['payoff']:>8.2f}{r['exp']:>+8.4f}{r['t']:>7.2f}")


if __name__ == "__main__":
    main()
