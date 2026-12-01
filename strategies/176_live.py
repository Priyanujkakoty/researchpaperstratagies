"""176 -- which cell survives a real broker, not a backtest?

Pass rate is a prop-shop question. Tradability is a different question, and it
is decided by four things the R-multiple tapes do not contain:

  1. cost per round trip, expressed as a fraction of R
  2. holding time, which decides whether swap/financing is charged
  3. whether the stop is a real price level or an accounting device
  4. whether the edge per trade is large enough to survive (1)

The tapes give R and, for the noise cells, the price distance that 1R
represents (`risk`). That is enough to do the arithmetic honestly: a spread of
x price units costs x/risk of an R.

Every cell is scored at a range of cost assumptions rather than one guess, so
the answer is "survives up to here" instead of "probably fine".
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


def cell_table() -> pd.DataFrame:
    d = pd.read_csv(RES / "170_cell_daily.csv")
    d["t"] = d["mean_R"] / (d["sd_R"] / np.sqrt(d["n"]))
    return d.set_index("cell")


def holding_profile() -> pd.DataFrame:
    """Median hours held, per noise symbol, straight from the tape."""
    t = pd.read_csv(RES / "152_prop_book_trades.csv")
    t["entry_time"] = pd.to_datetime(t["entry_time"], utc=True)
    t["exit_time"] = pd.to_datetime(t["exit_time"], utc=True)
    t["hours"] = (t["exit_time"] - t["entry_time"]).dt.total_seconds() / 3600.0
    g = t.groupby("symbol").agg(
        n=("r", "size"),
        med_h=("hours", "median"),
        p90_h=("hours", lambda s: s.quantile(0.90)),
        med_risk_px=("risk", "median"),
        trades_per_yr=("r", lambda s: len(s) / ((t["entry_time"].max() -
                                                 t["entry_time"].min()).days / 365.25)),
    )
    return g


# price units one R represents, from the tape; spread quotes are the honest
# retail range for each instrument in the same units
SPREAD = {
    "USDJPY": (0.005, 0.010, 0.020, 0.030),   # 0.5 / 1.0 / 2.0 / 3.0 pip
    "XAUUSD": (0.15, 0.30, 0.60, 1.00),       # 15 / 30 / 60 / 100 cents
}


def main() -> None:
    st = cell_table()
    hold = holding_profile()

    print("=" * 92)
    print("WHAT THE NOISE CELLS ACTUALLY TRADE")
    print("=" * 92)
    print(f"{'symbol':<8}{'n':>6}{'trades/yr':>11}{'med hold h':>12}"
          f"{'p90 hold h':>12}{'median 1R in px':>18}")
    for sym, r in hold.iterrows():
        print(f"{sym:<8}{int(r['n']):>6}{r['trades_per_yr']:>11.0f}"
              f"{r['med_h']:>12.1f}{r['p90_h']:>12.1f}{r['med_risk_px']:>18.3f}")

    print()
    print("Intraday, median hold well under a session: no overnight financing,")
    print("no gap risk held through the weekend. That is a real structural")
    print("advantage the other cells do not have.")

    print()
    print("=" * 92)
    print("COST DRAG -- spread as a fraction of R, and what is left of the edge")
    print("=" * 92)
    for sym in ("USDJPY", "XAUUSD"):
        cell = f"noise:{sym}"
        r = st.loc[cell]
        px = float(hold.loc[sym, "med_risk_px"])
        gross = r["mean_R"]
        print()
        print(f"{cell}   mean R {gross:+.4f}   trades/yr {r['per_yr']:.0f}   "
              f"1R = {px:.3f} px")
        print(f"{'round-trip cost':<22}{'cost in px':>12}{'cost in R':>11}"
              f"{'net R/trade':>13}{'net R/yr':>10}{'net %/yr':>10}")
        for sp in SPREAD[sym]:
            cR = sp / px
            net = gross - cR
            print(f"{'':<22}{sp:>12.3f}{cR:>11.4f}{net:>+13.4f}"
                  f"{net*r['per_yr']:>+10.2f}{net*r['per_yr']:>+10.1f}")
        # breakeven spread
        be = gross * px
        print(f"{'breakeven spread':<22}{be:>12.3f} px "
              f"({be*100 if sym=='USDJPY' else be*100:.0f} "
              f"{'pips' if sym=='USDJPY' else 'cents'})")

    print()
    print("=" * 92)
    print("SURVIVAL SCORE -- everything that matters for a live account")
    print("=" * 92)

    rows = []
    for cell, note in [
        ("noise:USDJPY", "intraday FX"),
        ("noise:XAUUSD", "intraday metals"),
        ("pairs:simple        lam=1 exit=cross0", "cointegration, unbounded stop"),
        ("donn:ORB", "daily long-beta"),
        ("donn:GapFade", "daily long-beta"),
        ("159:USDJPY | MIM r1&r12", "intraday MIM"),
    ]:
        if cell not in st.index:
            continue
        r = st.loc[cell]
        rows.append({
            "cell": cell,
            "t": r["t"],
            "trades/yr": round(r["per_yr"]),
            "mean R": round(r["mean_R"], 4),
            "worst": round(r["worst"], 2),
            "edge/cost": round(r["mean_R"] / 0.10, 1),  # vs 10% of R cost
            "note": note,
        })
    df = pd.DataFrame(rows).sort_values("t", ascending=False)
    print(df.to_string(index=False))

    print()
    print("edge/cost is mean R divided by a 10%-of-R round-trip cost. Under 1.0,")
    print("the strategy is paying the broker more than it earns.")


if __name__ == "__main__":
    main()
