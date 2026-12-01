"""184 -- the satellite book's failure is a tail filter, not a selection problem.

`183` selected satellites on 2022-2024 and evaluated on 2025+. Pass fell from
47.09% to 40.94% and the daily-breach rate exploded from 13.02% to 34.49%.

That is not the sparse cells being worthless. It is the selection rule being
blind to tail size. `pairs:simple lam=1` has a 2022-2024 mean R of +0.168 and a
worst trade of -34.9R. At a 0.10% satellite weight that single trade is -3.49%
of balance, which alone is most of the 5% daily budget. It was selected, it
fired, and it ended accounts.

The fix is a tail gate on selection: a satellite must not be able to breach a
meaningful share of the daily limit by itself. Then the same walk-forward is run
again.

This is the same lesson as the XAUUSD weight cap in `176`, generalised: size is
set by the worst trade, not by the mean.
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

SIMS = 20_000
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")
TAIL_LIMIT = -4.0     # worst trade in R; at 0.1% risk that is 0.4% of balance


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    is_mask = allt["day"] <= IS_END

    rows = []
    for cell, g in allt.groupby("cell"):
        if cell not in wide.columns:
            continue
        gi = g[is_mask.loc[g.index]]
        r = gi["r"].to_numpy(float)
        r = r[np.isfinite(r)]
        if len(r) < 15:
            continue
        w, l = r[r > 0], r[r <= 0]
        if len(w) < 3 or len(l) < 3:
            continue
        rows.append({
            "cell": cell, "n_is": len(r), "exp_is": r.mean(),
            "worst_is": r.min(), "win_is": len(w) / len(r),
        })

    df = pd.DataFrame(rows)
    clean = df[(df.exp_is >= 0.15) & (df.worst_is >= TAIL_LIMIT)]
    dirty = df[(df.exp_is >= 0.15) & (df.worst_is < TAIL_LIMIT)]
    clean = clean.sort_values("exp_is", ascending=False)

    print("=" * 100)
    print(f"TAIL-GATED SELECTION -- mean R >= 0.15 and worst trade >= {TAIL_LIMIT}R")
    print("=" * 100)
    print(f"{'cell':<40}{'n_is':>6}{'expR_is':>10}{'worst':>8}{'win%':>7}")
    for _, r in clean.iterrows():
        print(f"{r['cell']:<40}{int(r['n_is']):>6}{r['exp_is']:>+10.3f}"
              f"{r['worst_is']:>8.2f}{r['win_is']*100:>7.1f}")

    print()
    print(f"REJECTED ON TAIL ONLY ({len(dirty)} cells that passed the return test):")
    for _, r in dirty.sort_values("worst_is").iterrows():
        print(f"  {r['cell']:<42}{r['exp_is']:>+8.3f}R mean  "
              f"{r['worst_is']:>7.2f}R worst")

    cells = clean["cell"].tolist()
    if not cells:
        print("\nnothing survives the tail gate")
        return

    def score(weights, mask):
        dfm = pd.DataFrame({c: wide.loc[mask, c] * (w / 0.01)
                            for c, w in weights.items()}, index=wide.index[mask])
        mat, _ = P.book_matrix(dfm, list(weights))
        if len(mat) < 100:
            return None
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                      sims=SIMS))

    def show(label, s):
        if s is None:
            print(f"{label:<46}  too few days")
            return
        print(f"{label:<46}{s['pass']:>9.2f}{s['fail_daily']:>9.2f}"
              f"{s['fail_max']:>8.2f}{s['timeout']:>9.2f}{s['days']:>7.0f}")

    hdr = (f"{'book':<46}{'pass%':>9}{'failDay':>9}{'failDD':>8}"
           f"{'timeout':>9}{'med d':>7}")
    oos = wide.index >= OOS_START

    print()
    print("=" * 100)
    print("WALK-FORWARD, TAIL-GATED -- selected on 2022-2024, evaluated on 2025+")
    print("=" * 100)
    print(hdr)
    show("noise only", score(NOISE, oos))
    for per in (0.0010, 0.0020, 0.0030, 0.0050):
        w = dict(NOISE)
        for c in cells:
            w[c] = per
        show(f"noise + {len(cells)} gated sparse @{per*100:.1f}%", score(w, oos))

    print()
    print("=" * 100)
    print("FULL SAMPLE, TAIL-GATED")
    print("=" * 100)
    print(hdr)
    full = np.ones(len(wide), bool)
    show("noise only", score(NOISE, full))
    for per in (0.0010, 0.0020, 0.0030, 0.0050):
        w = dict(NOISE)
        for c in cells:
            w[c] = per
        show(f"noise + {len(cells)} gated sparse @{per*100:.1f}%", score(w, full))


if __name__ == "__main__":
    main()
