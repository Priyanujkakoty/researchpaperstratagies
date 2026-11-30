"""ssrn-3362142 — the three pairs the paper tests that we had never run.

Caporale & Plastun, "Price Overreactions in the Forex". The paper covers five
pairs: EURUSD, USDJPY, USDCAD, AUDUSD, EURJPY. The first batch tested only
EURUSD and USDJPY. This file runs the other three with the identical code path,
so the numbers are directly comparable to the first batch.

Rules, unchanged from 159_paper_tests.py
----------------------------------------
  R_i = (Close_i / Open_i - 1) * 100
  positive overreaction when R_i > mean_n(R) + 2*sd_n(R)
  negative overreaction when R_i < mean_n(R) - 2*sd_n(R)

  Strategy 1  when the day is clearly an overreaction day, open in the direction
              of the overreaction at that sign's timing hour, close at day end.
  Strategy 2  at the start of the next day open against the overreaction, close
              at the beginning of the European session.

  The lookback n is never stated in the paper. Tested at 10, 20 and 30, all
  reported. k = 2 is stated.

  Authors state the simulation "does not incorporate transaction costs". This
  test charges the broker's own per-bar spread.

Timing table, broker/server hours, from the paper's Tables 1 and 2:

    pair     positive   negative
    AUDUSD      17:00      16:00
    EURJPY      16:00      16:00
    USDCAD      17:00      19:00

R unit
------
No stop loss, so R is undefined from the rules. R = net return / ATR(14) of the
daily bar at entry, from completed days only. Same convention as the rest of the
series. Basis points also reported.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location("p159", HERE / "159_paper_tests.py")
p = importlib.util.module_from_spec(_spec)
sys.modules["p159"] = p
_spec.loader.exec_module(p)

load_m1 = p.load_m1
snap = p.snap
daily_bars = p.daily_bars
summarise = p.summarise
gate = p.gate
day_blocks = p.day_blocks
prop_row = p.prop_row
PROP = p.PROP
PROP_RISKS = p.PROP_RISKS
SERV = p.SERV
IS_END = p.IS_END
OOS_START = p.OOS_START

# 159 only carried the three symbols of its own batch; load_m1 looks the point
# size up in this dict, so the new pairs must be registered before any load.
p.POINT.update({"AUDUSD": 0.00001, "EURJPY": 0.001, "USDCAD": 0.00001})

SYMS = ("AUDUSD", "EURJPY", "USDCAD")

TIMING = {
    "AUDUSD": {"pos": 17 * 60, "neg": 16 * 60},
    "EURJPY": {"pos": 16 * 60, "neg": 16 * 60},
    "USDCAD": {"pos": 17 * 60, "neg": 19 * 60},
}
EUROPE = 9 * 60


def ovr(sym: str, m1: pd.DataFrame, daily: pd.DataFrame) -> list:
    timing = TIMING[sym]
    s = snap(m1, SERV, [-2, -1, timing["pos"], timing["neg"], EUROPE])
    day_open = s[-2]["open"]
    day_close = s[-1]["close"]
    R = (day_close / day_open - 1.0) * 100.0

    px = pd.DataFrame({
        "R": R,
        "day_open": day_open,
        "day_close": day_close,
        "px_pos": s[timing["pos"]]["close"],
        "px_neg": s[timing["neg"]]["close"],
        "t_pos": s[timing["pos"]]["time"],
        "t_neg": s[timing["neg"]]["time"],
        "spread": s[timing["pos"]]["spread"].fillna(s[timing["neg"]]["spread"]),
        "europe": s[EUROPE]["close"],
        "t_close": s[-1]["time"],
    })
    px["atr"] = daily["atr"].reindex(px.index)
    px = px[px["atr"] > 0]

    run = {"pos": (px["px_pos"] / px["day_open"] - 1.0) * 100.0,
           "neg": (px["px_neg"] / px["day_open"] - 1.0) * 100.0}

    out = []
    for n in (10, 20, 30):
        mu = R.shift(1).rolling(n, min_periods=n).mean()
        sd = R.shift(1).rolling(n, min_periods=n).std(ddof=0)
        hi = (mu + 2.0 * sd).reindex(px.index)
        lo = (mu - 2.0 * sd).reindex(px.index)

        for tag, trig, side, pcol, tcol in (
            ("pos", hi, 1.0, "px_pos", "t_pos"),
            ("neg", lo, -1.0, "px_neg", "t_neg"),
        ):
            r = run[tag]
            hit = (r > trig) if tag == "pos" else (r < trig)
            hit = hit.fillna(False) & px["day_close"].notna()

            idx = np.flatnonzero(hit.to_numpy())
            if len(idx):
                sub = px.iloc[idx]
                ent = sub[pcol].to_numpy()
                ext = sub["day_close"].to_numpy()
                ok = np.isfinite(ent) & np.isfinite(ext)
                sub, ent, ext = sub.iloc[np.flatnonzero(ok)], ent[ok], ext[ok]
                if len(sub):
                    gross = (ext - ent) * side
                    cost = sub["spread"].to_numpy()
                    out.append((f"{sym} | OVR n={n} {tag} S1", pd.DataFrame({
                        "date": sub.index.to_numpy(),
                        "side": side,
                        "r": (gross - cost) / sub["atr"].to_numpy(),
                        "bp": (gross - cost) / ent * 1e4,
                        "drag": cost / sub["atr"].to_numpy(),
                    })))

            idx2 = np.flatnonzero(hit.shift(1).fillna(False).to_numpy())
            if len(idx2):
                sub = px.iloc[idx2]
                ent = sub["day_open"].to_numpy()
                ext = sub["europe"].to_numpy()
                ok = np.isfinite(ent) & np.isfinite(ext)
                sub, ent, ext = sub.iloc[np.flatnonzero(ok)], ent[ok], ext[ok]
                if len(sub):
                    gross = (ext - ent) * (-side)
                    cost = sub["spread"].to_numpy()
                    out.append((f"{sym} | OVR n={n} {tag} S2", pd.DataFrame({
                        "date": sub.index.to_numpy(),
                        "side": -side,
                        "r": (gross - cost) / sub["atr"].to_numpy(),
                        "bp": (gross - cost) / ent * 1e4,
                        "drag": cost / sub["atr"].to_numpy(),
                    })))
    return out


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def main() -> None:
    cells = []
    for sym in SYMS:
        m1 = load_m1(sym)
        d_sv = daily_bars(m1, SERV, 0)
        print(f"{sym:<8} {len(m1):>9,} M1 bars  {m1['time'].min().date()} -> "
              f"{m1['time'].max().date()}  median spread {m1['spread'].median():.5f}",
              flush=True)
        for label, tr in ovr(sym, m1, d_sv):
            cells.append((label, tr))
        del m1, d_sv

    rows = [(summarise(tr, lab), tr) for lab, tr in cells]

    print()
    print("=" * 118)
    print("ssrn-3362142  Price Overreactions — AUDUSD, EURJPY, USDCAD")
    print("=" * 118)
    print(f"{'cell':<30}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
          f"{'drag':>7}{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 118)
    for s, _ in rows:
        if s["n"] == 0:
            print(f"{s['label']:<30}{'0':>6}   NO TRADES")
            continue
        print(f"{s['label']:<30}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
              f"{s['bp']:>8.2f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
              f"{s['OOS_t']:>7.2f}   {gate(s)}")

    # Pooled across both signs, which is how it would actually be traded.
    print()
    print("=" * 118)
    print("POOLED across both overreaction signs")
    print("=" * 118)
    print(f"{'pair / config':<30}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
          f"{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 118)
    pooled_all = []
    for sym in SYMS:
        for n in (10, 20, 30):
            for st in ("S1", "S2"):
                sel = [tr for lab, tr in cells
                       if lab.startswith(f"{sym} |") and f"n={n} " in lab
                       and lab.endswith(st)]
                if not sel:
                    continue
                tr = pd.concat(sel, ignore_index=True).sort_values("date")
                s = summarise(tr, f"{sym} n={n} {st}")
                pooled_all.append((s, tr))
                print(f"{sym} n={n} {st:<17}{s['n']:>6}{s['per_yr']:>6.0f}"
                      f"{s['meanR']:>8.3f}{s['t']:>7.2f}{s['win']*100:>6.1f}%"
                      f"{s['bp']:>8.2f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
                      f"{s['OOS_t']:>7.2f}   {gate(s)}")

    # All three new pairs stacked: does the effect generalise across the paper's
    # remaining universe, which is the question that actually matters?
    print()
    print("=" * 118)
    print("ALL THREE NEW PAIRS STACKED — does the effect generalise?")
    print("=" * 118)
    for n in (10, 20, 30):
        for st in ("S1", "S2"):
            sel = [tr for lab, tr in cells if f"n={n} " in lab and lab.endswith(st)]
            if not sel:
                continue
            tr = pd.concat(sel, ignore_index=True).sort_values("date")
            s = summarise(tr, f"3 pairs n={n} {st}")
            print(f"  n={n:<2} {st}   n={s['n']:>4}  {s['per_yr']:>5.1f}/yr  "
                  f"meanR {s['meanR']:+.3f}  t {s['t']:>5.2f}  win {s['win']*100:4.1f}%  "
                  f"OOS n={s['OOS_n']:>3}  OOS R {s['OOS_mean']:+.3f}  "
                  f"OOS t {s['OOS_t']:>5.2f}   {gate(s)}")

    print()
    print("=" * 118)
    print("PROP ARITHMETIC — pooled cells with mean R > 0 and n >= 100")
    print("=" * 118)
    any_ = False
    for s, tr in pooled_all:
        if not (s["meanR"] > 0 and s["n"] >= 100):
            continue
        any_ = True
        mat, info = day_blocks(tr)
        print(f"\n{s['label']}   n {s['n']:,}  mean {s['meanR']:+.3f}R  "
              f"t {s['t']:.2f}  trades/day {info['per_day']:.2f}")
        for rn, rules in PROP.items():
            for risk in PROP_RISKS:
                r = prop_row(mat, rules, risk)
                print(f"  {rn:<10}{risk*100:5.2f}%  pass {r['pass']:6.2f} ±{r['se']:4.2f}  "
                      f"failDD {r['fail_max']:5.2f}  failDay {r['fail_daily']:5.2f}  "
                      f"timeout {r['timeout']:5.2f}  med {r['days']:3.0f}d  "
                      f"E[bal] ${r['e_bal']:.0f}")
    if not any_:
        print("\nnothing pooled cleared mean R > 0 and n >= 100")

    allt = []
    for lab, tr in cells:
        x = tr.copy()
        x["label"] = lab
        allt.append(x)
    if allt:
        pd.concat(allt).to_csv(HERE / "164_ovr_newpairs_trades.csv", index=False)
        print("\nper-trade tape -> 164_ovr_newpairs_trades.csv")


if __name__ == "__main__":
    main()
