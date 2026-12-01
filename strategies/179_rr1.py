"""179 -- force the noise rule to 1:1 and see what the win rate becomes.

The request is a 1:1 payoff with a win rate above 60%. No cell in the vault
delivers that on its own tapes (`178_one_to_one.py`: zero hits at n >= 100).

The noise rule can be reshaped into a 1:1 book by putting a take profit at the
same distance as the stop. That is a real, mechanical change: it caps every
winner at +1R and therefore raises the hit rate, because a trade that would
have run to +3R now books at +1R. The question is whether the raised hit rate
pays for the winners it truncates.

Same data, same rule, same session, same spread. Only the exit changes.
Every combination is run so the answer is not a single tuned cell.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
spec = importlib.util.spec_from_file_location("m151", HERE / "151_intraday_momentum.py")
M = importlib.util.module_from_spec(spec)
sys.modules["m151"] = M
spec.loader.exec_module(M)

LONDON = (3 * 60, 11 * 60)
US = (9 * 60 + 30, 16 * 60)
IS_END = pd.Timestamp("2024-12-31")


def stats(tr: pd.DataFrame) -> dict:
    r = tr["r"].to_numpy(float)
    r = r[np.isfinite(r)]
    if len(r) < 20:
        return {}
    w, l = r[r > 0], r[r <= 0]
    if len(w) < 3 or len(l) < 3:
        return {}
    return {
        "n": len(r),
        "win": len(w) / len(r),
        "payoff": abs(w.mean() / l.mean()),
        "exp": r.mean(),
        "sd": r.std(ddof=1),
        "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r))),
        "worst": r.min(),
        "trades_yr": len(r) / 4.4,
    }


def main() -> None:
    fx = M.load_fx("USDJPY")
    gold = M.load_gold()

    print("=" * 100)
    print("TAKE PROFIT AT k x R, STOP AT 1R -- same rule, only the exit changes")
    print("=" * 100)

    for name, data, sess in (("USDJPY London", fx, LONDON), ("XAUUSD US", gold, US)):
        print()
        print(f"--- {name}")
        print(f"{'TP':>6}{'n':>7}{'win%':>8}{'payoff':>8}{'expR':>9}"
              f"{'t':>7}{'worst':>7}{'trades/yr':>11}")
        for tp in (None, 3.0, 2.0, 1.5, 1.0, 0.75, 0.5):
            tr = M.run(data, sess[0], sess[1], 1.0, tp)
            s = stats(tr)
            if not s:
                continue
            lab = "none" if tp is None else f"{tp:.2f}R"
            print(f"{lab:>6}{s['n']:>7}{s['win']*100:>8.1f}{s['payoff']:>8.2f}"
                  f"{s['exp']:>+9.4f}{s['t']:>7.2f}{s['worst']:>7.2f}"
                  f"{s['trades_yr']:>11.0f}")

    print()
    print("=" * 100)
    print("1:1 CELLS IN DETAIL -- TP 1.0R / SL 1.0R, split by sample")
    print("=" * 100)
    for name, data, sess in (("USDJPY London", fx, LONDON), ("XAUUSD US", gold, US)):
        tr = M.run(data, sess[0], sess[1], 1.0, 1.0)
        if tr.empty:
            continue
        tr["date"] = pd.to_datetime(tr["date"])
        full = stats(tr)
        is_ = stats(tr[tr["date"] <= IS_END])
        oos = stats(tr[tr["date"] > IS_END])
        print(f"\n{name}")
        print(f"{'sample':<10}{'n':>7}{'win%':>8}{'payoff':>8}{'expR':>9}{'t':>7}")
        for lab, s in (("full", full), ("in-sample", is_), ("out-sample", oos)):
            if s:
                print(f"{lab:<10}{s['n']:>7}{s['win']*100:>8.1f}"
                      f"{s['payoff']:>8.2f}{s['exp']:>+9.4f}{s['t']:>7.2f}")

    print()
    print("=" * 100)
    print("WHAT THE TRUNCATION COSTS -- expectancy at 1:1 vs at the natural exit")
    print("=" * 100)
    for name, data, sess in (("USDJPY London", fx, LONDON), ("XAUUSD US", gold, US)):
        a = stats(M.run(data, sess[0], sess[1], 1.0, None))
        b = stats(M.run(data, sess[0], sess[1], 1.0, 1.0))
        if not (a and b):
            continue
        print(f"{name:<16} natural {a['exp']:+.4f}R @ {a['win']*100:.1f}%   "
              f"1:1 {b['exp']:+.4f}R @ {b['win']*100:.1f}%   "
              f"delta {(b['exp']-a['exp']):+.4f}R/trade")


if __name__ == "__main__":
    main()
