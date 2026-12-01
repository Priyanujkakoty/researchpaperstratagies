"""190 -- score the book under AquaFunded's actual published rules.

Everything up to `189` used MODELS["compliant"]: 5% daily, $500 trailing max
drawdown, +10% target, 60 business days. That is not the rulebook.

From https://www.aquafunded.com/forex-rules (read 2026-12-01):

  Daily drawdown      4% of the previous day's highest balance or equity.
                      Counts closed AND open losses. Resets 00:00 UTC.
  Maximum drawdown    8% of the INITIAL balance. Fixed. Does not trail.
  Profit target       Phase 1 +8%, Phase 2 +5%. Closed profit only.
  Time limit          none -- "no time limits" on the challenge
  Leverage            1:100 forex, 1:20 commodities (evaluation)
  News trading        allowed; profit from trades opened or closed within
                      5 minutes of high-impact news is capped at 0.5% of the
                      starting balance per payout cycle. Cap, not a breach.
  Weekend holding     allowed
  EAs                 allowed
  Hedging             allowed within one account
  Prohibited          tick scalping, HFT, arbitrage

Three of those differ from what was simulated, and two of them make the account
harder:

  daily        5%  -> 4%          tighter
  max DD       $500 trailing -> $400 STATIC   different shape entirely
  target       +10% -> +8%        easier
  horizon      60 days -> unlimited           much easier for sparse cells

The static-vs-trailing difference matters most. A trailing $500 ratchets up with
every new peak; a static $400 never moves. Under trailing, a book that gets to
$5,400 and gives back $500 is dead. Under static, its floor is still $4,600.

This file re-scores the base book and the final book under the real rules, at
both the 60-day horizon used throughout and with no deadline at all.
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

START = 5_000.0
SIMS = 40_000
SEED = 20261201

NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
DISTINCT = [
    "159:USDJPY | OVR n=10 neg S1",
    "159:USDJPY | OVR n=10 pos S1",
    "159:USDJPY | OVR n=10 neg S2",
    "ovr:AUDUSD | OVR n=10 pos S2",
    "ovr:AUDUSD | OVR n=10 neg S2",
]


def simulate_real(mat, risk, daily=0.04, dd_frac=0.08, target_frac=0.08,
                  days=60, sims=SIMS, seed=SEED):
    """The published rulebook, not the one used earlier.

    Daily loss is measured against the day's starting balance, which is the
    closest this tape can get to "previous day's highest balance or equity" --
    the tape has no intraday equity path, so a floating-loss breach cannot be
    modelled here at all. That limitation is stated in the output.
    """
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(mat), size=(sims, days))
    paths = mat[picks]
    k_max = paths.shape[2]

    floor = START * (1.0 - dd_frac)          # static, never moves
    target = START * (1.0 + target_frac)

    bal = np.full(sims, START)
    dead = np.zeros(sims, bool)
    passed = np.zeros(sims, bool)
    why = np.zeros(sims, np.int8)
    day_of = np.full(sims, -1, np.int16)

    for d in range(days):
        day_start = bal.copy()
        limit = daily * day_start
        for k in range(k_max):
            r = paths[:, d, k]
            active = (~dead) & (~passed) & ~np.isnan(r)
            if not active.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(active, bal + rr * risk * bal, bal)

            breach_daily = active & ((day_start - bal) >= limit)
            breach_max = active & ~breach_daily & (bal <= floor)
            hit = active & ~breach_daily & ~breach_max & (bal >= target)

            why = np.where(breach_daily, 1, why)
            why = np.where(breach_max, 2, why)
            why = np.where(hit, 3, why)
            day_of = np.where((hit | breach_daily | breach_max) & (day_of < 0),
                              d, day_of)
            dead |= breach_daily | breach_max
            passed |= hit

    return {"pass": passed, "dead_daily": why == 1, "dead_max": why == 2,
            "final": bal, "day_of_pass": day_of}


def summarise(st):
    ok = np.asarray(st["pass"], bool)
    dd = np.asarray(st["dead_daily"], bool)
    dm = np.asarray(st["dead_max"], bool)
    d = np.asarray(st["day_of_pass"], float)
    passed_days = d[ok]
    return {
        "pass": ok.mean() * 100,
        "fail_daily": dd.mean() * 100,
        "fail_dd": dm.mean() * 100,
        "timeout": (~ok & ~dd & ~dm).mean() * 100,
        "median": float(np.median(passed_days)) if len(passed_days) else float("nan"),
        "p90": float(np.percentile(passed_days, 90)) if len(passed_days) else float("nan"),
    }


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

    for horizon, label in ((60, "60-DAY HORIZON (the assumption used so far)"),
                           (500, "NO TIME LIMIT (the actual rule)")):
        print("=" * 96)
        print(label)
        print("=" * 96)
        print(f"{'book':<32}{'pass%':>8}{'failDay':>9}{'failDD':>8}"
              f"{'timeout':>9}{'med d':>7}{'p90 d':>7}")
        for name, w in books:
            s = summarise(simulate_real(book(w), 0.01, days=horizon))
            print(f"{name:<32}{s['pass']:>8.2f}{s['fail_daily']:>9.2f}"
                  f"{s['fail_dd']:>8.2f}{s['timeout']:>9.2f}"
                  f"{s['median']:>7.0f}{s['p90']:>7.0f}")
        print()

    # ---- how much of the old number was the wrong rulebook? ---------------
    print("=" * 96)
    print("OLD MODEL vs REAL RULES, SAME BOOK, SAME 60 DAYS")
    print("=" * 96)
    print(f"{'model':<44}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'timeout':>9}")
    for name, w in books:
        mat = book(w)
        old = P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], 60,
                                     sims=SIMS))
        new = summarise(simulate_real(mat, 0.01, days=60))
        print(f"{name + ' -- old compliant':<44}{old['pass']:>8.2f}"
              f"{old['fail_daily']:>9.2f}{old['fail_max']:>8.2f}{old['timeout']:>9.2f}")
        print(f"{name + ' -- real rules':<44}{new['pass']:>8.2f}"
              f"{new['fail_daily']:>9.2f}{new['fail_dd']:>8.2f}{new['timeout']:>9.2f}")
        print()

    # ---- the vault's own "strict" model, for reference --------------------
    print("=" * 96)
    print("NOTE -- the vault's `strict` model was already close to correct")
    print("=" * 96)
    print("strict = 4% daily / $400 max DD / +8% target. Only the drawdown")
    print("shape was wrong: it trailed the peak instead of staying fixed.")
    for name, w in books:
        mat = book(w)
        s = P.summarise(P.simulate(mat, 0.01, P.MODELS["strict"], 60, sims=SIMS))
        print(f"{name + ' -- strict, trailing DD':<44}{s['pass']:>8.2f}"
              f"{s['fail_daily']:>9.2f}{s['fail_max']:>8.2f}{s['timeout']:>9.2f}")


if __name__ == "__main__":
    main()
