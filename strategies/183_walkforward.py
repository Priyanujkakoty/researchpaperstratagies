"""183 -- clean walk-forward: pick the satellites on 2022-2024, test on 2025+.

`182` found that ten sparse cells added at 0.30% each lift the two-cell noise
book from 56.13% to 59.15% pass, with the daily-breach rate *falling* from
13.47% to 12.87%. Out of sample it also improved, 47.09% to 50.60%.

That out-of-sample number is not clean. The satellites were chosen because
their mean R was high on the full sample, and the full sample contains 2025 and
2026. Choosing a cell for its 2025 performance and then measuring 2025 is not a
test.

This file does it properly:

  selection window   2022-01-01 .. 2024-12-31
  selection rule     mean R >= 0.15, n >= 15   (looser n, because the window
                     is shorter, so more cells qualify on less evidence)
  evaluation window  2025-01-01 .. end

Nothing from 2025 or 2026 touches the selection. If the lift survives this, it
is a property of the strategy. If it does not, `182` was overfitting.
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
        if r.mean() < 0.15:
            continue
        rows.append({"cell": cell, "n_is": len(r), "exp_is": r.mean(),
                     "win_is": len(w) / len(r)})

    sel = pd.DataFrame(rows).sort_values("exp_is", ascending=False)
    print("=" * 100)
    print("SELECTED ON 2022-2024 ONLY -- mean R >= 0.15, n >= 15")
    print("=" * 100)
    print(f"{'cell':<40}{'n_is':>6}{'expR_is':>10}{'win%_is':>9}")
    for _, r in sel.iterrows():
        print(f"{r['cell']:<40}{int(r['n_is']):>6}{r['exp_is']:>+10.3f}"
              f"{r['win_is']*100:>9.1f}")
    if sel.empty:
        print("none")
        return

    cells = sel["cell"].tolist()

    def score(weights, mask):
        df = pd.DataFrame({c: wide.loc[mask, c] * (w / 0.01)
                           for c, w in weights.items()}, index=wide.index[mask])
        mat, _ = P.book_matrix(df, list(weights))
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
    print("EVALUATION ON 2025+ ONLY -- cells chosen without seeing 2025")
    print("=" * 100)
    print(hdr)
    show("noise only", score(NOISE, oos))
    for per in (0.0010, 0.0020, 0.0030, 0.0050):
        w = dict(NOISE)
        for c in cells:
            w[c] = per
        show(f"noise + {len(cells)} sparse @{per*100:.1f}%", score(w, oos))

    print()
    print("=" * 100)
    print("SAME BOOK, FULL SAMPLE -- for reference")
    print("=" * 100)
    print(hdr)
    full = np.ones(len(wide), bool)
    show("noise only", score(NOISE, full))
    for per in (0.0020, 0.0030):
        w = dict(NOISE)
        for c in cells:
            w[c] = per
        show(f"noise + {len(cells)} sparse @{per*100:.1f}%", score(w, full))

    print()
    print("=" * 100)
    print("HOW MANY OF THE 2025 WINNERS WERE PICKED IN ADVANCE?")
    print("=" * 100)
    # rank every bookable cell by 2025 mean R, then show where the pre-selected
    # cells land in that ranking
    oos_rows = []
    for cell in wide.columns:
        r = wide.loc[oos, cell].to_numpy(float)
        r = r[r != 0.0]
        if len(r) < 10:
            continue
        oos_rows.append({"cell": cell, "n_oos": len(r), "exp_oos": r.mean()})
    od = pd.DataFrame(oos_rows).sort_values("exp_oos", ascending=False)
    od["rank"] = range(1, len(od) + 1)
    chosen = od[od["cell"].isin(cells)]
    print(f"{len(cells)} cells selected on IS; {len(chosen)} of them appear in "
          f"the 2025 ranking of {len(od)} cells")
    if not chosen.empty:
        print(f"their 2025 ranks: min {int(chosen['rank'].min())}, "
              f"median {int(chosen['rank'].median())}, max {int(chosen['rank'].max())}")
        print(f"median 2025 mean R: {chosen['exp_oos'].median():+.4f}")
    print(f"median 2025 mean R of all cells: {od['exp_oos'].median():+.4f}")
    print(f"share of all cells with positive 2025 mean R: "
          f"{(od['exp_oos'] > 0).mean()*100:.1f}%")


if __name__ == "__main__":
    main()
