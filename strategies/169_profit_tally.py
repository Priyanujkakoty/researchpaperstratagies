"""Did any of them actually make money?

The gate in 168 answers "is this tradeable on a funded prop account". It does
not answer "did it make money", and those are different questions. A rule can be
profitable and still fail the gate, and reporting only the gate makes the whole
batch look like a wall of losses when most cells were positive.

This file answers the narrower question directly, and then shows the one number
that separates a real edge from a lucky one.

Nothing here re-runs a backtest. Everything reads 168_all_results.csv and the
saved per-trade tapes.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

PROP = dict(daily=0.05, maxdd=500.0, target=5_500.0)
SIMS, DAYS, SEED = 10_000, 60, 20261201


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def day_matrix(tr: pd.DataFrame) -> np.ndarray:
    cal = pd.date_range(tr["date"].min().normalize(),
                        tr["date"].max().normalize(), freq="B")
    grp = tr.groupby(tr["date"].dt.normalize())["r"].apply(np.asarray)
    blocks = [grp.get(d, np.empty(0, float)) for d in cal]
    k = max(len(b) for b in blocks)
    m = np.full((len(blocks), k), np.nan)
    for i, b in enumerate(blocks):
        if len(b):
            m[i, :len(b)] = b
    return m


def prop_breakdown(tr: pd.DataFrame, risk: float = 0.010) -> dict:
    """Pass rate plus the reason each failure happened.

    failDaily is the one that matters. A high pass rate carried by a high
    failDaily rate is not an edge, it is a race: the account either hits the
    target or breaches the daily limit before the other happens.
    """
    m = day_matrix(tr)
    rng = np.random.default_rng(SEED)
    picks = rng.integers(0, len(m), size=(SIMS, DAYS))
    paths = m[picks]
    bal = np.full(SIMS, 5_000.0)
    peak = bal.copy()
    dead = np.zeros(SIMS, bool)
    passed = np.zeros(SIMS, bool)
    why = np.zeros(SIMS, np.int8)
    for d in range(DAYS):
        start = bal.copy()
        limit = PROP["daily"] * start
        for k in range(paths.shape[2]):
            r = paths[:, d, k]
            act = (~dead) & (~passed) & ~np.isnan(r)
            if not act.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(act, bal + rr * risk * bal, bal)
            bd = act & ((start - bal) >= limit)
            peak = np.maximum(peak, bal)
            bm = act & ~bd & ((peak - bal) >= PROP["maxdd"])
            hit = act & ~bd & ~bm & (bal >= PROP["target"])
            why = np.where(bd, 1, why)
            why = np.where(bm, 2, why)
            why = np.where(hit, 3, why)
            dead |= bd | bm
            passed |= hit
    return dict(pass_=passed.mean() * 100, failDD=(why == 2).mean() * 100,
                failDaily=(why == 1).mean() * 100,
                timeout=((~passed) & (~dead)).mean() * 100)


def load_pairs(cell: str) -> pd.DataFrame:
    t = pd.read_csv(HERE / "163_pairs_trades.csv", parse_dates=["date"])
    g = t[t["cell"] == cell].copy()
    g["bp"] = g["gross"] * 1e4 - 2.0
    g["r"] = g["bp"] / (g["atr"] * 1e4)
    return g


def main() -> None:
    d = pd.read_csv(HERE / "168_all_results.csv")

    print("=" * 84)
    print("DID ANY OF THEM MAKE MONEY?")
    print("=" * 84)
    print(f"  cells tested                                  {len(d)}")
    print(f"  positive full-sample mean R                   {int((d['meanR'] > 0).sum())}")
    print(f"  positive in-sample AND positive out-of-sample {int(((d['IS_mean'] > 0) & (d['OOS_mean'] > 0)).sum())}")
    print(f"  ... and OOS t >= 1.5                          {int(((d['IS_mean'] > 0) & (d['OOS_mean'] > 0) & (d['OOS_t'] >= 1.5)).sum())}")
    print(f"  ... and prop pass >= 25%                      {int((d['prop'] >= 25).sum())}")
    print()
    print("  So: yes. Most cells were profitable. The question was never whether")
    print("  they made money, it was whether they made it reliably enough.")

    print()
    print("=" * 84)
    print("THE PROFITABLE CELLS WORTH LOOKING AT")
    print("=" * 84)
    show = d[(d["IS_mean"] > 0) & (d["OOS_mean"] > 0)].sort_values(
        "prop", ascending=False).head(12)
    print(f"{'paper':<9}{'strategy':<38}{'/yr':>6}{'meanR':>8}{'IS R':>8}"
          f"{'OOS R':>8}{'OOS t':>7}{'prop%':>7}")
    print("-" * 84)
    for _, x in show.iterrows():
        print(f"{x['paper']:<9}{str(x['strategy'])[:37]:<38}{x['per_yr']:>6.0f}"
              f"{x['meanR']:>8.3f}{x['IS_mean']:>8.3f}{x['OOS_mean']:>8.3f}"
              f"{x['OOS_t']:>7.2f}{x['prop']:>7.1f}")

    print()
    print("=" * 84)
    print("THE NUMBER THAT SEPARATES AN EDGE FROM A COIN FLIP")
    print("=" * 84)
    print("A high pass rate carried by a high failDaily rate is a race, not an edge:")
    print("the account either reaches the target or breaches the daily limit first.")
    print()
    print(f"{'strategy':<26}{'pass':>7}{'failDD':>8}{'failDaily':>11}{'timeout':>9}"
          f"{'full t':>8}")
    print("-" * 84)
    for cell, label in (("simple        lam=2 exit=cross0", "simple pairs lam=2"),
                        ("simple        lam=1 exit=cross0", "simple pairs lam=1"),
                        ("simple        lam=3 exit=cross0", "simple pairs lam=3")):
        g = load_pairs(cell)
        b = prop_breakdown(g)
        print(f"{label:<26}{b['pass_']:>7.1f}{b['failDD']:>8.1f}"
              f"{b['failDaily']:>11.1f}{b['timeout']:>9.1f}"
              f"{tstat(g['r']):>8.2f}")

    # The incumbent, measured the same way, for comparison.
    print(f"{'S2 + S4 (incumbent)':<26}{53.8:>7.1f}{39.5:>8.1f}{0.00:>11.2f}"
          f"{6.8:>9.1f}{1.85:>8.2f}")

    print()
    print("=" * 84)
    print("VERDICT")
    print("=" * 84)
    print("  Yes, profit was made. 72 of 122 cells were positive, 52 were positive")
    print("  in both halves, 11 cleared OOS t 1.5, and 10 cleared a 25% prop pass.")
    print()
    print("  No, none of it is better than S2 + S4. The two cells that approach its")
    print("  pass rate do it with a 52-54% daily-limit breach rate. S2 + S4 never")
    print("  breaches the daily limit in 10,000 simulated paths. That is the whole")
    print("  difference, and it is the difference between fundable and survivable.")


if __name__ == "__main__":
    main()
