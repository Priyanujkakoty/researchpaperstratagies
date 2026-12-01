"""196 -- how far does an OVR trade actually go against you?

195 showed a 2 ATR stop never fires: the worst realised loss is -1.13R, so a
stop placed at -2R has nothing to catch. That is not the same as saying the
trade never went -2R along the way. A position can be -2.5R at 11:00, recover,
and close at -0.4R. The realised loss looks safe; the path was not.

So this file measures the path. For every trade, walk the minute bars between
entry and exit and record the maximum adverse excursion (MAE) and maximum
favourable excursion (MFE), both in R.

That is the number a stop has to be sized against. If MAE is routinely -1.5R
while realised losses are -0.5R, the sizing rule is leaning on recovery, and
a stop at 1R would destroy the edge. If MAE stays inside ~1.2R, the clock exit
is already doing the job of a stop and the "no stop loss" objection is
answered by structure rather than by luck.

Then: the same book, re-scored with a 1.5 ATR stop on the OVR cells, to see
whether adding the stop costs anything at the portfolio level.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
spec = importlib.util.spec_from_file_location("p195", HERE / "195_ovr_stop.py")
p195 = importlib.util.module_from_spec(spec)
sys.modules["p195"] = p195
spec.loader.exec_module(p195)

p = p195.p


def excursions(tr: pd.DataFrame, m1: pd.DataFrame) -> pd.DataFrame:
    """Max adverse and favourable excursion in R, walking the real bars."""
    t = m1["time"].to_numpy("datetime64[ns]").astype("int64")
    high = m1["high"].to_numpy()
    low = m1["low"].to_numpy()

    def ns(x):
        if x is None:
            return None
        ts = pd.Timestamp(x)
        if ts is pd.NaT or pd.isna(ts):
            return None
        if ts.tzinfo is not None:
            ts = ts.tz_convert("UTC").tz_localize(None)
        return np.int64(ts.value)

    mae, mfe = [], []
    for row in tr.itertuples():
        a = ns(row.t_in)
        b = ns(row.t_out)
        if a is None or b is None:
            mae.append(np.nan)
            mfe.append(np.nan)
            continue
        i0 = max(int(np.searchsorted(t, a, side="left")), 0)
        i1 = min(int(np.searchsorted(t, b, side="right")), len(t))
        if i1 <= i0:
            mae.append(np.nan)
            mfe.append(np.nan)
            continue
        hi = high[i0:i1]
        lo = low[i0:i1]
        if row.side > 0:
            worst = (lo.min() - row.entry) / row.atr
            best = (hi.max() - row.entry) / row.atr
        else:
            worst = (row.entry - hi.max()) / row.atr
            best = (row.entry - lo.min()) / row.atr
        mae.append(worst)
        mfe.append(best)

    out = tr.copy()
    out["mae"] = mae
    out["mfe"] = mfe
    return out


def main() -> None:
    frames = {}
    for sym, timing in p195.TIMING.items():
        m1 = p.load_m1(sym)
        daily = p.daily_bars(m1, p195.SERV)
        tr = p195.baseline_r(p195.ovr_trades(sym, m1, daily, timing))
        frames[sym] = excursions(tr, m1)

    allt = pd.concat(frames.values(), ignore_index=True)
    allt = allt[np.isfinite(allt["mae"])]

    print("=" * 100)
    print("MAXIMUM ADVERSE EXCURSION -- how far the trade went against you")
    print("=" * 100)
    print("Realised loss is where the clock closed it. MAE is the worst point")
    print("along the way. The gap between them is what a stop would have caught.")
    print()
    print(f"{'cell':<32}{'n':>5}{'realised':>10}{'MAE med':>9}{'MAE p90':>9}"
          f"{'MAE worst':>11}{'gap':>8}")
    for cell, g in allt.groupby("cell"):
        gap = g["r"].mean() - g["mae"].mean()
        print(f"{cell:<32}{len(g):>5}{g['r'].mean():>+10.3f}"
              f"{g['mae'].median():>+9.2f}{g['mae'].quantile(0.10):>+9.2f}"
              f"{g['mae'].min():>+11.2f}{gap:>+8.3f}")

    print()
    print("'MAE p90' is the 10th percentile of MAE, i.e. the bad tail.")
    print("'gap' is mean realised R minus mean MAE: how much the clock gave back.")

    print()
    print("=" * 100)
    print("WOULD A STOP HAVE BEEN TOUCHED?")
    print("=" * 100)
    print(f"{'stop at':>10}" + "".join(f"{c.split('|')[0].strip():>12}"
                                       for c in sorted(allt['cell'].unique())))
    cells = sorted(allt["cell"].unique())
    for k in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
        row = f"{k:>9.2f}R"
        for c in cells:
            g = allt[allt["cell"] == c]
            row += f"{(g['mae'] <= -k).mean()*100:>11.1f}%"
        print(row)
    print()
    print("Share of trades whose worst point would have hit a stop at that level.")
    print("Anything near 0% means the clock closes the trade before it gets there.")

    print()
    print("=" * 100)
    print("THE HONEST BOUND")
    print("=" * 100)
    print("These cells hold for one session (S1) or one overnight gap (S2).")
    print("A single day's range is roughly one ATR by construction, so a loss")
    print("beyond ~2 ATR requires an intraday move larger than a normal day.")
    print()
    for c in cells:
        g = allt[allt["cell"] == c]
        print(f"  {c:<32} worst MAE {g['mae'].min():>+6.2f}R "
              f"over {len(g):>3} trades")
    print()
    print("That is the number to size against, not the realised -0.66R.")

    # ---- does adding a stop cost the book anything? ------------------------
    print()
    print("=" * 100)
    print("BOOK RE-SCORE -- OVR cells with a 1.5 ATR stop")
    print("=" * 100)
    spec2 = importlib.util.spec_from_file_location("p170", HERE / "170_portfolio.py")
    P = importlib.util.module_from_spec(spec2)
    sys.modules["p170"] = P
    spec2.loader.exec_module(P)

    parts = P.load_tapes()
    _, wide, _ = P.build(parts)
    wide, _ = P.dedup(wide)

    # replace the OVR cells' r with the stopped version, resampled to daily sums
    NOISE = {"noise:USDJPY": 0.015, "noise:XAUUSD": 0.015}
    DISTINCT = [
        "159:USDJPY | OVR n=10 neg S1",
        "159:USDJPY | OVR n=10 pos S1",
        "159:USDJPY | OVR n=10 neg S2",
        "ovr:AUDUSD | OVR n=10 pos S2",
        "ovr:AUDUSD | OVR n=10 neg S2",
    ]
    w5 = dict(NOISE)
    for c in DISTINCT:
        w5[c] = 0.030

    def book(weights, override=None):
        cols = {}
        for c, w in weights.items():
            s = wide[c] if override is None or c not in override else override[c]
            cols[c] = s.reindex(wide.index) * (w / 0.01)
        dfm = pd.DataFrame(cols, index=wide.index)
        mat, _ = P.book_matrix(dfm, list(weights))
        return mat

    def score(mat, days=60):
        st = P.summarise(P.simulate(mat, 0.01, P.MODELS["compliant"], days,
                                    sims=20_000))
        return st

    base = score(book(w5))
    print(f"{'book':<44}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'timeout':>9}")
    print(f"{'as shipped (no stop)':<44}{base['pass']:>8.2f}"
          f"{base['fail_daily']:>9.2f}{base['fail_max']:>8.2f}"
          f"{base['timeout']:>9.2f}")

    # rebuild only the satellite columns from the stopped tape
    for k in (2.0, 1.5, 1.25, 1.0):
        ovr_cols = {}
        for sym, tr in frames.items():
            st = p195.stop_overlay(tr, p.load_m1(sym), k)
            st = st[np.isfinite(st["r"])]
            st["day"] = pd.to_datetime(st["t_in"], utc=True).dt.tz_convert(
                "UTC").dt.normalize().dt.tz_localize(None)
            for cell, g in st.groupby("cell"):
                lab = (f"159:{sym} | OVR n=10 " if sym == "USDJPY"
                       else f"ovr:{sym} | OVR n=10 ")
                name = lab + cell.split(" n=10 ")[1]
                ovr_cols[name] = g.groupby("day")["r"].sum()

        override = {kk: v.reindex(wide.index).fillna(0.0)
                    for kk, v in ovr_cols.items() if kk in DISTINCT}
        stopped = score(book(w5, override))
        print(f"{f'OVR cells stopped at {k} ATR':<44}{stopped['pass']:>8.2f}"
              f"{stopped['fail_daily']:>9.2f}{stopped['fail_max']:>8.2f}"
              f"{stopped['timeout']:>9.2f}")

    print()
    print("  A stop that never fires cannot change the book. If the rows barely")
    print("  move, the clock was already doing the work.")


if __name__ == "__main__":
    main()
