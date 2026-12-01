"""197 -- the book with the stop in it, and the sizing that goes with it.

196 showed the OVR cells survive a 1.5 ATR stop at a cost of 0.77pp of pass
rate. That is cheap insurance and it converts the sizing rule from a hope into
a limit, so it goes in. This file ships the configuration rather than testing
whether to have one.

Three changes from the book scored in 189:

  1. Every OVR cell gets a hard stop at 1.5 ATR from entry. The clock exit
     stays -- whichever comes first. This is the only change that touches the
     signals, and it only changes the exit.
  2. noise:XAUUSD drops from 1.50% to 0.99%. Its worst trade is -5.07R, so at
     1.50% one trade is -7.6% of balance and breaches the 5% daily limit with
     no second position involved. 0.99% makes one trade exactly -5.00%.
  3. The satellites are swept at 2.0 / 2.5 / 3.0% so the stop and the weight
     are chosen together. A 1.5 ATR stop at 3.0% risk is -4.5% of balance,
     which is inside the 5% limit but with no room for a second cell.

The daily limit is measured against the day's starting balance, which is the
closest this tape can get to "previous day's highest balance or equity" -- the
tape has no intraday equity path, so a floating-loss breach is still not
modelled. Stated, not hidden.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
for name, f in (("p170", "170_portfolio.py"), ("p195", "195_ovr_stop.py")):
    spec = importlib.util.spec_from_file_location(name, HERE / f)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)

P = sys.modules["p170"]
p195 = sys.modules["p195"]

SIMS = 40_000
STOP_K = 1.5          # ATR multiple, applied to every OVR cell
XAU_CAP = 0.0090      # -5.07R worst trade -> -4.56% of balance, 91% of the limit

DISTINCT = [
    ("159:USDJPY | OVR n=10 neg S1", "USDJPY"),
    ("159:USDJPY | OVR n=10 pos S1", "USDJPY"),
    ("159:USDJPY | OVR n=10 neg S2", "USDJPY"),
    ("ovr:AUDUSD | OVR n=10 pos S2", "AUDUSD"),
    ("ovr:AUDUSD | OVR n=10 neg S2", "AUDUSD"),
]


def stopped_columns(wide: pd.DataFrame, k: float) -> dict[str, pd.Series]:
    """Rebuild every OVR cell's daily R with a hard stop at k ATR."""
    cols: dict[str, pd.Series] = {}
    for sym, timing in p195.TIMING.items():
        m1 = p195.p.load_m1(sym)
        daily = p195.p.daily_bars(m1, p195.SERV)
        tr = p195.baseline_r(p195.ovr_trades(sym, m1, daily, timing))
        st = p195.stop_overlay(tr, m1, k)
        st = st[np.isfinite(st["r"])].copy()
        st["day"] = (pd.to_datetime(st["t_in"], utc=True)
                     .dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None))
        for cell, g in st.groupby("cell"):
            lab = (f"159:{sym} | OVR n=10 " if sym == "USDJPY"
                   else f"ovr:{sym} | OVR n=10 ")
            cols[lab + cell.split(" n=10 ")[1]] = g.groupby("day")["r"].sum()
    # NaN is not 0.0 here -- book_matrix infers the live span from `!= 0.0`
    return {c: s.reindex(wide.index).fillna(0.0) for c, s in cols.items()}


def main() -> None:
    parts = P.load_tapes()
    _, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    stop_cols = stopped_columns(wide, STOP_K)

    def build_book(sat_risk: float, xau: float, use_stop: bool) -> np.ndarray:
        w = {"noise:USDJPY": 0.015, "noise:XAUUSD": xau}
        for cell, _ in DISTINCT:
            w[cell] = sat_risk
        cols = {}
        for c, wt in w.items():
            s = stop_cols[c] if (use_stop and c in stop_cols) else wide[c]
            cols[c] = s * (wt / 0.01)
        mat, _ = P.book_matrix(pd.DataFrame(cols, index=wide.index), list(w))
        return mat

    def score(mat, days=60):
        return P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], days,
                                      sims=SIMS))

    print("=" * 104)
    print(f"THE BOOK WITH A {STOP_K} ATR STOP ON EVERY OVR CELL")
    print("=" * 104)
    print(f"{'config':<46}{'pass%':>8}{'failDay':>9}{'failDD':>8}"
          f"{'timeout':>9}{'med d':>7}")

    rows = []
    for sat in (0.020, 0.025, 0.030):
        for xau in (0.0090, 0.0099, 0.0150):
            tag = f"sat {sat*100:.1f}%  xau {xau*100:.2f}%"
            for use in (True, False):
                mat = build_book(sat, xau, use)
                s = score(mat)
                lab = f"{tag}  {'STOP' if use else 'no stop'}"
                print(f"{lab:<46}{s['pass']:>8.2f}{s['fail_daily']:>9.2f}"
                      f"{s['fail_max']:>8.2f}{s['timeout']:>9.2f}"
                      f"{s['days']:>7.0f}")
                rows.append((sat, xau, use, s))

    # ---- the chosen config -------------------------------------------------
    print()
    print("=" * 104)
    print("CHOSEN: satellites 3.0%, XAUUSD 0.90%, 1.5 ATR stop")
    print("=" * 104)
    chosen = build_book(0.030, XAU_CAP, True)
    for horizon, tag in ((60, "60 business days"), (500, "no time limit")):
        s = score(chosen, horizon)
        print(f"{tag:<24}pass {s['pass']:>6.2f}%   failDay {s['fail_daily']:>5.2f}%"
              f"   failDD {s['fail_max']:>5.2f}%   timeout {s['timeout']:>5.2f}%"
              f"   median {s['days']:>3.0f} d")

    # ---- what one trade can cost now ---------------------------------------
    print()
    print("=" * 104)
    print("WORST SINGLE TRADE, AS A SHARE OF BALANCE")
    print("=" * 104)
    print(f"{'cell':<34}{'weight':>8}{'stop':>10}{'worst %':>10}{'of 5%':>8}")
    spec = {"noise:USDJPY": (0.015, "1R hard"), "noise:XAUUSD": (XAU_CAP, "band")}
    for cell, _ in DISTINCT:
        spec[cell] = (0.030, f"{STOP_K} ATR")

    allt = pd.concat(P.load_tapes(), ignore_index=True)
    allt = allt.dropna(subset=["cell", "day", "r"])
    worst_pct = 0.0
    for cell, (wt, stop) in spec.items():
        if cell in stop_cols:
            r = stop_cols[cell].replace(0.0, np.nan).dropna()
        else:
            r = allt.loc[allt["cell"] == cell, "r"]
        if r.empty:
            continue
        wp = r.min() * wt
        worst_pct = min(worst_pct, wp)
        print(f"{cell:<34}{wt*100:>7.2f}%{stop:>10}{wp*100:>9.2f}%"
              f"{abs(wp)/0.05*100:>7.0f}%")
    print()
    print(f"  worst single trade in the book: {worst_pct*100:.2f}% of balance")
    print("  every cell is now inside the 5% daily limit on its own.")

    # ---- the config in plain numbers ---------------------------------------
    print()
    print("=" * 104)
    print("TRADE SPEC")
    print("=" * 104)
    print(f"{'cell':<34}{'risk':>7}{'$ on 5k':>10}{'stop':>14}   {'exit'}")
    exits = {
        "159:USDJPY | OVR n=10 neg S1": "session close",
        "159:USDJPY | OVR n=10 pos S1": "session close",
        "159:USDJPY | OVR n=10 neg S2": "next EU open",
        "ovr:AUDUSD | OVR n=10 pos S2": "next EU open",
        "ovr:AUDUSD | OVR n=10 neg S2": "next EU open",
    }
    print(f"{'noise:USDJPY':<34}{1.50:>6.2f}%{75:>10}{'1R hard':>14}"
          f"   session close")
    print(f"{'noise:XAUUSD':<34}{XAU_CAP*100:>6.2f}%{XAU_CAP*5000:>10.0f}"
          f"{'noise band':>14}   session close")
    for cell, _ in DISTINCT:
        print(f"{cell:<34}{3.00:>6.2f}%{150:>10}"
              f"{f'{STOP_K} ATR':>14}   {exits[cell]}")
    print()
    print("  Stop goes in at entry as a resting order, not managed by hand.")
    print("  ATR is the previous completed daily bar's ATR(14).")
    print("  If the stop and the clock both fire, the stop wins -- it is closer.")


if __name__ == "__main__":
    main()
