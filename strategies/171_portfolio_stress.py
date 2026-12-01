"""171 -- does the portfolio result survive, or is it a tail artifact?

170 established the frontier. This file attacks it, because a pass rate built
on four years of tape and a handful of large winners is a hypothesis wearing a
decimal point.

Four attacks
------------
1. TAIL DELETION. Drop the N largest winners from every cell and re-run. A real
   edge degrades smoothly. A lottery ticket collapses.
2. OUT-OF-SAMPLE. Trades from 2025-01-01 only. The repo's own OOS boundary.
3. ALLOCATION. Equal risk per cell is a choice, not a law. Scan per-cell risk.
4. RULE READING. Compliant (5% / $500 / +10%) and strict (4% / $400 / +8%).

Also reports the cost of the single most under-modelled failure: a gap through
a 1R stop. The tape's worst trade is -2.03R, which at 2% risk is -4.06% against
a 5% daily limit -- one gap away from a breach.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("p170", HERE / "170_portfolio.py")
P = importlib.util.module_from_spec(spec)
sys.modules["p170"] = P
spec.loader.exec_module(P)

BOOK = ["noise:USDJPY", "noise:XAUUSD"]
SINGLE = ["noise:USDJPY"]
OOS_START = pd.Timestamp("2025-01-01")


def run(mat: np.ndarray, risk, rules: dict, days: int = 60, sims: int = 20_000):
    s = P.summarise(P.simulate(mat, risk, rules, days, sims=sims))
    return s


def line(tag: str, s: dict, risk: float) -> str:
    return (f"{tag:<34}{risk*100:6.2f}%{s['pass']:8.2f}{s['fail_daily']:9.2f}"
            f"{s['fail_max']:8.2f}{s['timeout']:9.2f}{s['days']:7.0f}")


def main() -> None:
    parts = P.load_tapes()
    allt, wide_raw, cal = P.build(parts)
    wide, _ = P.dedup(wide_raw)

    hdr = (f"{'':<34}{'risk':>7}{'pass%':>8}{'failDay':>9}{'failDD':>8}"
           f"{'timeout':>9}{'med d':>7}")

    # ---------------------------------------------------------- 1. baseline
    print("=" * 100)
    print("1. BASELINE -- compliant reading, 60 days, 20k paths")
    print("=" * 100)
    print(hdr)
    for cells, tag in ((SINGLE, "USDJPY noise only"), (BOOK, "USDJPY + XAUUSD noise")):
        mat, _ = P.book_matrix(wide, cells)
        for risk in (0.010, 0.0125, 0.015, 0.020, 0.025):
            print(line(tag, run(mat, risk, P.MODELS["compliant"]), risk))

    # ---------------------------------------------------------- 2. tail deletion
    print()
    print("=" * 100)
    print("2. TAIL DELETION -- remove the N largest single-trade winners, then re-run")
    print("=" * 100)
    print(f"{'book':<22}{'dropped':>9}{'R removed':>11}{'mean/day':>10}"
          f"{'pass%':>8}{'failDay':>9}{'failDD':>8}")
    for cells, tag in ((SINGLE, "USDJPY"), (BOOK, "USDJPY+XAUUSD")):
        mat0, _ = P.book_matrix(wide, cells)
        base_total = np.nansum(mat0)
        for drop in (0, 1, 3, 5, 10):
            mat = mat0.copy()
            if drop:
                flat = mat[~np.isnan(mat)]
                cut = np.sort(flat)[-drop:]
                thr = cut.min()
                for t in cut:
                    # blank exactly one occurrence of each of the top trades
                    idx = np.where(mat == t)
                    if len(idx[0]):
                        mat[idx[0][0], idx[1][0]] = np.nan
                _ = thr
            removed = base_total - np.nansum(mat)
            s = run(mat, 0.02 if cells is SINGLE else 0.015,
                    P.MODELS["compliant"])
            print(f"{tag:<22}{drop:>9}{removed:>11.2f}"
                  f"{np.nanmean(mat):>10.4f}{s['pass']:>8.2f}"
                  f"{s['fail_daily']:>9.2f}{s['fail_max']:>8.2f}")

    # ---------------------------------------------------------- 3. out-of-sample
    print()
    print("=" * 100)
    print("3. OUT-OF-SAMPLE -- trades from 2025-01-01 only")
    print("=" * 100)
    print(hdr)
    mask = wide.index >= OOS_START
    for cells, tag in ((SINGLE, "USDJPY noise OOS"), (BOOK, "USDJPY+XAUUSD OOS")):
        sub = wide.loc[mask, cells]
        keep = (sub != 0.0).any(axis=1)
        n = int(keep.sum())
        if n < 60:
            print(f"{tag:<34}  only {n} active days -- cannot simulate")
            continue
        mat, _ = P.book_matrix(sub, cells)
        for risk in (0.010, 0.015, 0.020):
            print(line(tag, run(mat, risk, P.MODELS["compliant"]), risk))

    # ---------------------------------------------------------- 4. allocation
    print()
    print("=" * 100)
    print("4. ALLOCATION -- per-cell risk, 60 days, compliant")
    print("=" * 100)
    print(f"{'USDJPY risk':>12}{'XAUUSD risk':>13}{'pass%':>8}{'failDay':>9}"
          f"{'failDD':>8}{'timeout':>9}{'med d':>7}")
    best = None
    for rj in (0.010, 0.0125, 0.015, 0.020, 0.025):
        for rx in (0.0, 0.005, 0.0075, 0.010, 0.0125, 0.015):
            scaled = pd.DataFrame({
                "noise:USDJPY": wide["noise:USDJPY"] * (rj / 0.01),
                "noise:XAUUSD": wide["noise:XAUUSD"] * (rx / 0.01),
            }, index=wide.index)
            if rx == 0.0:
                scaled = scaled[["noise:USDJPY"]]
            mat, _ = P.book_matrix(scaled, list(scaled.columns))
            if len(mat) < 200:
                continue
            s = run(mat, 0.01, P.MODELS["compliant"])
            print(f"{rj*100:11.2f}%{rx*100:12.2f}%{s['pass']:8.2f}"
                  f"{s['fail_daily']:9.2f}{s['fail_max']:8.2f}"
                  f"{s['timeout']:9.2f}{s['days']:7.0f}")
            if best is None or s["pass"] > best[0]["pass"]:
                best = (s, rj, rx)
    print(f"\n  best: USDJPY {best[1]*100:.2f}% + XAUUSD {best[2]*100:.2f}%"
          f"  ->  {best[0]['pass']:.2f}% pass, median {best[0]['days']:.0f}d,"
          f" failDaily {best[0]['fail_daily']:.2f}%")

    # ---------------------------------------------------------- 4b. third cell
    print()
    print("=" * 100)
    print("4b. DOES A THIRD CELL HELP? -- add each remaining bookable cell at 0.5%")
    print("=" * 100)
    print(f"{'third cell':<36}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'med d':>7}")
    base = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
    mat0, _ = P.book_matrix(
        pd.DataFrame({c: wide[c] * (r / 0.01) for c, r in base.items()},
                     index=wide.index), list(base))
    s0 = run(mat0, 0.01, P.MODELS["compliant"])
    print(f"{'(two-cell baseline)':<36}{s0['pass']:>8.2f}{s0['fail_daily']:>9.2f}"
          f"{s0['fail_max']:>8.2f}{s0['days']:>7.0f}")
    others = [c for c in wide.columns
              if c not in base and (wide[c] != 0).sum() > 100]
    for c in others:
        cols = dict(base)
        cols[c] = 0.005
        scaled = pd.DataFrame({k: wide[k] * (v / 0.01) for k, v in cols.items()},
                              index=wide.index)
        mat, _ = P.book_matrix(scaled, list(cols))
        s = run(mat, 0.01, P.MODELS["compliant"])
        print(f"{c[:35]:<36}{s['pass']:>8.2f}{s['fail_daily']:>9.2f}"
              f"{s['fail_max']:>8.2f}{s['days']:>7.0f}")

    # ---------------------------------------------------------- 5. strict reading
    print()
    print("=" * 100)
    print("5. STRICT READING -- 4% daily / $400 max DD / +8% target")
    print("=" * 100)
    print(hdr)
    for cells, tag in ((SINGLE, "USDJPY noise strict"), (BOOK, "USDJPY+XAUUSD strict")):
        mat, _ = P.book_matrix(wide, cells)
        for risk in (0.010, 0.015, 0.020):
            print(line(tag, run(mat, risk, P.MODELS["strict"]), risk))

    # ---------------------------------------------------------- 6. gap stress
    print()
    print("=" * 100)
    print("6. GAP STRESS -- worst observed trade, and what a worse one does")
    print("=" * 100)
    for cells, tag, risk in ((SINGLE, "USDJPY", 0.02), (BOOK, "USDJPY+XAUUSD", 0.015)):
        mat, _ = P.book_matrix(wide, cells)
        flat = mat[~np.isnan(mat)]
        print(f"{tag:<14} worst {flat.min():+.2f}R -> {flat.min()*risk*100:+.2f}% "
              f"of balance at {risk*100:.2f}% risk   (daily limit 5.00%)")
    print()
    print("  A -2.5R gap at 2.00% risk is -5.00% and breaches the daily limit alone.")
    print("  The tape's worst is -2.03R over 4 years; that is not a bound on the next one.")

    # ---------------------------------------------------------- 7. verdict table
    print()
    print("=" * 100)
    print("7. VERDICT -- best defensible config vs the repo's incumbent")
    print("=" * 100)
    print(f"{'':<32}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'med d':>7}")
    print(f"{'S2+S4 incumbent (repo)':<32}{53.76:>8.2f}{0.00:>9.2f}{39.46:>8.2f}{21:>7}")
    for cells, tag, risk in (
        (SINGLE, "USDJPY noise @2.00%", 0.020),
        (SINGLE, "USDJPY noise @2.50%", 0.025),
        (BOOK, "USDJPY+XAUUSD @1.25%", 0.0125),
        (BOOK, "USDJPY+XAUUSD @1.50%", 0.015),
        (BOOK, "USDJPY+XAUUSD @2.00%", 0.020),
    ):
        mat, _ = P.book_matrix(wide, cells)
        s = run(mat, risk, P.MODELS["compliant"])
        print(f"{tag:<32}{s['pass']:>8.2f}{s['fail_daily']:>9.2f}"
              f"{s['fail_max']:>8.2f}{s['days']:>7.0f}")


if __name__ == "__main__":
    main()
