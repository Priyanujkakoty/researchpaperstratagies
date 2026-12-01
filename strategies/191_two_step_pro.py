"""191 -- 2 Step Pro rules, verified against the published article.

Source: help.aquafunded.com/en/articles/15281229-2-step-pro

  Daily drawdown      5% of previous day's highest balance or equity, 00:00 UTC
  Maximum total loss  10% TRAILING from the highest balance/equity, moves up
  Step 1 target       +10%
  Step 2 target       +5%
  Min trading days    none during evaluation
  Time limit          none
  Leverage            1:100 FX, 1:20 indices and commodities (evaluation)
  Consistency         50% (accounts from 2026-08-31; 25% before). Funded stage
                      payouts only -- not an evaluation rule.
  Profit split        90%

That is exactly MODELS["compliant"] in `170_portfolio.py`: daily 5%, maxdd $500
on a $5,000 account, target $5,500, trailing from peak. The `simulate()` peak
tracking is the trailing rule. So the headline numbers were scored correctly
after all, and the previous turn's correction was wrong -- it compared against
the 2 Step Standard page.

What this file adds, because the rules make them relevant:

  1. No time limit. 60 business days was an assumption, and a conservative one.
     Re-scored with no deadline.
  2. The 50% consistency rule. Not a pass condition, but it decides whether the
     funded account can ever pay out. Measured on the passing paths: what share
     of total profit comes from the single best day?
  3. Floating losses count toward the 5% daily limit. The tape has no intraday
     equity path, so this remains unmodelled. Stated, not hidden.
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

SIMS = 40_000
NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
DISTINCT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]


def simulate_daily(mat, risk, rules, days, sims=SIMS, seed=20261201):
    """Same rulebook as P.simulate, but also returns the best-day profit share."""
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(mat), size=(sims, days))
    paths = mat[picks]
    k_max = paths.shape[2]

    bal = np.full(sims, 5_000.0)
    peak = bal.copy()
    dead = np.zeros(sims, bool)
    passed = np.zeros(sims, bool)
    why = np.zeros(sims, np.int8)
    day_of = np.full(sims, -1, np.int16)
    best_day = np.zeros(sims)
    total_profit = np.zeros(sims)

    for d in range(days):
        day_start = bal.copy()
        limit = rules["daily"] * day_start
        for k in range(k_max):
            r = paths[:, d, k]
            active = (~dead) & (~passed) & ~np.isnan(r)
            if not active.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(active, bal + rr * risk * bal, bal)

            breach_daily = active & ((day_start - bal) >= limit)
            peak = np.maximum(peak, bal)
            breach_max = active & ~breach_daily & ((peak - bal) >= rules["maxdd"])
            hit = active & ~breach_daily & ~breach_max & (bal >= rules["target"])

            why = np.where(breach_daily, 1, why)
            why = np.where(breach_max, 2, why)
            why = np.where(hit, 3, why)
            day_of = np.where((hit | breach_daily | breach_max) & (day_of < 0),
                              d, day_of)
            dead |= breach_daily | breach_max
            passed |= hit
        # end-of-day bookkeeping, only for paths that are still alive
        live = (~dead) & (~passed)
        gain = bal - day_start
        best_day = np.where(live, np.maximum(best_day, gain), best_day)
        total_profit = np.where(live, total_profit + gain, total_profit)

    return {"pass": passed, "dead_daily": why == 1, "dead_max": why == 2,
            "day_of_pass": day_of, "best_day": best_day,
            "total_profit": total_profit, "final": bal}


def main() -> None:
    parts = P.load_tapes()
    allt, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    def book(weights):
        dfm = pd.DataFrame({c: wide[c] * (w / 0.01) for c, w in weights.items()},
                           index=wide.index)
        mat, _ = P.book_matrix(dfm, list(weights))
        return mat

    w5 = dict(NOISE)
    for c in DISTINCT:
        w5[c] = 0.030

    books = [("base: noise 1.50/1.50", NOISE),
             ("final: noise + 5 OVR @3.00%", w5)]

    print("=" * 96)
    print("2 STEP PRO -- MODELS['compliant'] is the correct rulebook")
    print("=" * 96)
    print(f"{'book':<32}{'pass%':>8}{'failDay':>9}{'failDD':>8}"
          f"{'timeout':>9}{'med d':>7}")
    for horizon, tag in ((60, "60 business days (assumption)"),
                         (500, "no time limit (the rule)")):
        print(f"\n{tag}")
        for name, w in books:
            st = simulate_daily(book(w), 0.01, P.MODELS["compliant"], horizon)
            ok = st["pass"]
            print(f"{name:<32}{ok.mean()*100:>8.2f}"
                  f"{st['dead_daily'].mean()*100:>9.2f}"
                  f"{st['dead_max'].mean()*100:>8.2f}"
                  f"{(~ok & ~st['dead_daily'] & ~st['dead_max']).mean()*100:>9.2f}"
                  f"{np.median(np.asarray(st['day_of_pass'])[ok]):>7.0f}")

    # ---- consistency rule on the funded stage ------------------------------
    print()
    print("=" * 96)
    print("50% CONSISTENCY RULE -- funded stage, applies to payouts not to passing")
    print("=" * 96)
    print("For paths that pass, what share of total profit came from the single")
    print("best day? Above 50% means no payout until more profit accumulates.")
    print()
    print(f"{'book':<32}{'best day share':>16}{'median':>9}{'p90':>8}"
          f"{'blocked':>9}")
    for name, w in books:
        st = simulate_daily(book(w), 0.01, P.MODELS["compliant"], 500)
        ok = st["pass"]
        tp = st["total_profit"][ok]
        bd = st["best_day"][ok]
        good = tp > 0
        share = np.where(good, bd / np.where(good, tp, 1.0), np.nan)
        share = share[np.isfinite(share)]
        print(f"{name:<32}{'':>16}{np.median(share)*100:>8.1f}%"
              f"{np.percentile(share, 90)*100:>7.1f}%"
              f"{(share >= 0.50).mean()*100:>8.1f}%")

    print()
    print("'blocked' is the share of passing paths whose best day is >= 50% of")
    print("total profit at the moment of passing -- i.e. they reach the target")
    print("but cannot request a payout until they keep trading.")

    print()
    print("=" * 96)
    print("STILL UNMODELLED -- stated, not hidden")
    print("=" * 96)
    print("  Floating (open) losses count toward the 5% daily limit. The tape")
    print("  holds closed daily R only, so a trade that is -5% at 14:00 and flat")
    print("  by 16:00 breaches in reality and not here. Real failDaily is higher.")
    print()
    print("  News: profit from trades opened or closed within 5 minutes of a")
    print("  high-impact release is capped at 0.5% of starting balance per payout")
    print("  cycle. A cap on payout, not a breach. The OVR cells hold to day end")
    print("  and will straddle releases.")
    print()
    print("  Leverage 1:20 on commodities. XAUUSD at 1.5% risk with a 22.4-point")
    print("  1R needs about $670 of margin on a $5,000 account -- 13% of balance,")
    print("  inside the limit. Not binding, but not free either.")


if __name__ == "__main__":
    main()
