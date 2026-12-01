"""194 -- does every cell have a stop, and what is the reward to risk?

The answer is no, and the cells differ in a way that matters for sizing.

  noise:USDJPY    hard stop at exactly 1R, checked on every 1-minute bar.
                  Loss cannot exceed 1R except by gap slippage.
  noise:XAUUSD    the paper's own stop: the OPPOSITE noise-area boundary.
                  That boundary moves with the 14-day sigma, so the stop is
                  not fixed. Loss can and does exceed 1R.
  OVR cells       NO STOP AT ALL. The exit is the clock -- close at the session
                  end or at the European open. R is defined as PnL / ATR(14),
                  which sets the SIZE, not a protective order.

So two of the three families have a stop and one does not. The OVR cells are
sized as if 1 ATR were the risk, but nothing enforces that.

Reward to risk is reported two ways because the nominal target and the realised
payoff are not the same thing:

  nominal   what the rule says it is aiming for
  realised  avg win / avg loss over the actual tape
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

CELLS = {
    "noise:USDJPY": ("hard 1R, every bar", "none - exits at session close"),
    "noise:XAUUSD": ("opposite noise-area band (moves)", "none - session close"),
    "159:USDJPY | OVR n=10 neg S1": ("NONE", "session close (clock)"),
    "159:USDJPY | OVR n=10 pos S1": ("NONE", "session close (clock)"),
    "159:USDJPY | OVR n=10 neg S2": ("NONE", "next-day European open"),
    "ovr:AUDUSD | OVR n=10 pos S2": ("NONE", "next-day European open"),
    "ovr:AUDUSD | OVR n=10 neg S2": ("NONE", "next-day European open"),
}


def main() -> None:
    parts = P.load_tapes()
    allt = pd.concat(parts, ignore_index=True).dropna(subset=["cell", "day", "r"])

    print("=" * 100)
    print("STOPS AND EXITS")
    print("=" * 100)
    print(f"{'cell':<34}{'stop':<34}{'target'}")
    for c, (stop, tgt) in CELLS.items():
        print(f"{c:<34}{stop:<34}{tgt}")

    print()
    print("=" * 100)
    print("REALISED REWARD TO RISK -- avg win / avg loss on the tape")
    print("=" * 100)
    print(f"{'cell':<34}{'n':>5}{'win%':>7}{'avgW':>8}{'avgL':>8}"
          f"{'RR':>6}{'worst':>8}{'best':>7}{'max loss >1R?':>14}")
    for c in CELLS:
        g = allt[allt["cell"] == c]
        if g.empty:
            continue
        r = g["r"].to_numpy(float)
        r = r[np.isfinite(r)]
        w, l = r[r > 0], r[r <= 0]
        rr = abs(w.mean() / l.mean())
        over = (l < -1.0).sum()
        print(f"{c:<34}{len(r):>5}{len(w)/len(r)*100:>7.1f}"
              f"{w.mean():>+8.3f}{l.mean():>+8.3f}{rr:>6.2f}"
              f"{r.min():>8.2f}{r.max():>7.2f}"
              f"{f'{over} ({over/len(l)*100:.0f}%)':>14}")

    print()
    print("'max loss >1R' counts losing trades that lost more than the risk unit.")
    print("For a cell with a hard 1R stop that number should be near zero.")

    # ---- how much of the loss tail is unbounded ---------------------------
    print()
    print("=" * 100)
    print("HOW MUCH OF EACH CELL'S LOSS IS UNCONTROLLED")
    print("=" * 100)
    print(f"{'cell':<34}{'total loss (R)':>16}{'from losses >1R':>18}{'share':>8}")
    for c in CELLS:
        g = allt[allt["cell"] == c]
        if g.empty:
            continue
        l = g["r"].to_numpy(float)
        l = l[l <= 0]
        tot = abs(l.sum())
        big = abs(l[l < -1.0].sum())
        print(f"{c:<34}{tot:>16.1f}{big:>18.1f}"
              f"{big/tot*100 if tot else 0:>7.0f}%")

    print()
    print("=" * 100)
    print("WHAT THIS MEANS FOR SIZING")
    print("=" * 100)
    print("  A stop is what makes 'risk 1% per trade' a true statement.")
    print("  Without one, the risk per trade is whatever the market takes before")
    print("  the clock closes the position. The OVR cells are sized off ATR(14)")
    print("  as if that were the stop, but nothing stops them.")
    print()
    print("  On this tape the OVR losses stayed near 1R, which is why the book")
    print("  scores well. That is a property of the sample, not a guarantee.")
    print("  A single day where an overreaction reverses hard and keeps going")
    print("  is a loss the sizing rule has no answer for.")


if __name__ == "__main__":
    main()
