"""VWAP trend trading — Zarattini & Aziz (2023), "Volume Weighted Average Price
(VWAP): The Holy Grail for Day Trading Systems", SSRN 4631351.

Published rules, verbatim, before any adaptation
------------------------------------------------
  VWAP = sum(HLC_t/3 * Volume_t) / sum(Volume_t), summed over the session so far

  - wait for the first 1-minute candle to close after the 09:30 open
  - at 09:31, if price is above VWAP go long, if below VWAP go short
  - stop loss: the price level where a 1-minute candle closes back through VWAP
  - hold until stopped or until the 16:00 close
  - the strategy is always in the market after the first minute: a stop is a
    reversal, not a flat
  - sizing is 100% of equity, no leverage, no fixed risk per trade

Adaptation, stated plainly
--------------------------
The paper leaves R undefined because the stop is a moving VWAP, not a distance.
For a prop account R has to exist, so:

  R = |entry - VWAP at the entry minute|

That is the paper's own stop made numeric at the moment of entry, exactly the
same convention used for the Noise Area study.

Three variants per symbol:
  base        paper rules, VWAP-close stop, US session 09:30-16:00 ET
  hard 1R     same, plus a hard stop at 1R
  London      same rules re-anchored to 03:00-11:00 ET

Volume is the broker's tick_volume, so VWAP here is a tick-volume VWAP, not a
real-volume VWAP. On FX and gold CFDs there is no central volume, so this is
the best available proxy and it is stated rather than hidden.

Causality: a decision made on the close of minute M fills at the open of M+1.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
FILES = Path(
    r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal"
    r"\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Files"
)
SERV = "Europe/Athens"
ET = "America/New_York"

IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")
START = pd.Timestamp("2022-01-01", tz="UTC")

POINT = {"XAUUSD": 0.01, "EURUSD": 0.00001, "USDJPY": 0.001}
SESSIONS = {
    "US 09:30-16:00": (9 * 60 + 30, 16 * 60),
    "London 03:00-11:00": (3 * 60, 11 * 60),
}


# ── data ────────────────────────────────────────────────────────────────────

def load(sym: str) -> pd.DataFrame:
    src = FILES / f"brk_{sym}_M1V.csv"
    d = pd.read_csv(src, header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread_pts"])
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d = d[d["time"] >= START]
    d["spread"] = d["spread_pts"].astype(float) * POINT[sym]
    d["vol"] = d["vol"].astype(float).clip(lower=0.0)
    return d[["time", "open", "high", "low", "close", "vol", "spread"]].reset_index(drop=True)


# ── simulation ──────────────────────────────────────────────────────────────

def run(m1: pd.DataFrame, start_min: int, end_min: int,
        hard_stop_r: float | None) -> pd.DataFrame:
    t_et = m1["time"].dt.tz_convert(ET)
    mod = (t_et.dt.hour * 60 + t_et.dt.minute).to_numpy()
    day = t_et.dt.normalize().dt.tz_localize(None).to_numpy()

    keep = (mod >= start_min) & (mod <= end_min)
    if not keep.any():
        return pd.DataFrame()

    sub = m1.loc[keep].copy()
    sub["day"] = day[keep]
    sub["mod"] = mod[keep]

    rows = []
    for d, g in sub.groupby("day", sort=True):
        o = g["open"].to_numpy(float)
        h = g["high"].to_numpy(float)
        l = g["low"].to_numpy(float)
        c = g["close"].to_numpy(float)
        v = g["vol"].to_numpy(float)
        sp = g["spread"].to_numpy(float)
        tm = g["time"].to_numpy()
        n = len(g)
        if n < 5:
            continue

        tp = (h + l + c) / 3.0
        pv = np.cumsum(tp * v)
        vv = np.cumsum(v)
        with np.errstate(divide="ignore", invalid="ignore"):
            vwap = np.where(vv > 0, pv / vv, np.nan)
        # A zero-volume stretch leaves VWAP undefined; carry the last good value.
        vwap = pd.Series(vwap).ffill().to_numpy()
        if not np.isfinite(vwap[0]):
            continue

        pos = 0
        entry = 0.0
        entry_i = 0
        risk = 0.0
        stop_px = np.nan

        def close_trade(i_exit: int, px: float):
            nonlocal pos
            if pos == 0:
                return
            gross = (px - entry) * pos
            cost = sp[entry_i]
            rows.append({
                "day": d, "side": pos, "entry_time": tm[entry_i],
                "exit_time": tm[i_exit], "entry": entry, "exit": px,
                "risk": risk, "r": (gross - cost) / risk if risk > 0 else np.nan,
                "drag": cost / risk if risk > 0 else np.nan,
            })
            pos = 0

        # first decision: close of the opening minute versus VWAP
        for i in range(1, n):
            # hard stop is live on every bar
            if pos != 0 and hard_stop_r is not None and np.isfinite(stop_px):
                if pos > 0 and l[i] <= stop_px:
                    close_trade(i, min(o[i], stop_px))
                elif pos < 0 and h[i] >= stop_px:
                    close_trade(i, max(o[i], stop_px))

            # paper's exit: a close back through VWAP
            if pos != 0 and np.isfinite(vwap[i - 1]):
                through = ((pos > 0 and c[i - 1] < vwap[i - 1]) or
                           (pos < 0 and c[i - 1] > vwap[i - 1]))
                if through:
                    close_trade(i, o[i])

            # paper's re-entry: always in the market after the first minute
            if pos == 0 and np.isfinite(vwap[i - 1]) and c[i - 1] != vwap[i - 1]:
                want = 1 if c[i - 1] > vwap[i - 1] else -1
                risk = abs(o[i] - vwap[i - 1])
                if risk > 0:
                    pos = want
                    entry = o[i]
                    entry_i = i
                    stop_px = (entry - hard_stop_r * risk if want > 0
                               else entry + hard_stop_r * risk) if hard_stop_r else np.nan

        if pos != 0:
            close_trade(n - 1, c[-1])

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["date"] = pd.to_datetime(out["day"])
    return out


# ── statistics ──────────────────────────────────────────────────────────────

def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def stats(tr: pd.DataFrame, label: str) -> dict:
    if tr.empty:
        return {"label": label, "n": 0}
    is_ = tr[tr["date"] <= IS_END]["r"]
    oos = tr[tr["date"] >= OOS_START]["r"]
    span = (tr["date"].max() - tr["date"].min()).days / 365.25
    return {
        "label": label, "n": len(tr), "per_yr": len(tr) / span,
        "meanR": tr["r"].mean(), "t": tstat(tr["r"]),
        "win": (tr["r"] > 0).mean(), "drag": tr["drag"].median(),
        "IS_n": len(is_), "IS_mean": is_.mean() if len(is_) else np.nan,
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
    }


def gate(s: dict) -> str:
    if s["n"] == 0:
        return "NO TRADES"
    f = []
    if s["per_yr"] < 8:
        f.append("few trades")
    if not s["IS_mean"] > 0:
        f.append("IS<=0")
    if not s["OOS_mean"] > 0:
        f.append("OOS<=0")
    if not s["OOS_t"] >= 1.5:
        f.append("OOS t<1.5")
    if not s["OOS_n"] >= 40:
        f.append("OOS n<40")
    if not s["drag"] <= 0.10:
        f.append("drag>10%")
    return "PASS" if not f else "FAIL: " + ",".join(f)


def main() -> None:
    syms = {s: load(s) for s in ("XAUUSD", "EURUSD", "USDJPY")}

    print("=" * 100)
    print("VWAP trend trading — SSRN 4631351")
    print("entry 09:31 ET on the VWAP side, exit on a VWAP close, flat at 16:00")
    print("=" * 100)
    for s, d in syms.items():
        print(f"  {s:<8} {len(d):>9,} M1 bars  {d['time'].min().date()} -> "
              f"{d['time'].max().date()}  median spread "
              f"{d['spread'].median():.5f}  median vol {d['vol'].median():.0f}")

    cells = []
    for s, m1 in syms.items():
        for sess, (a, b) in SESSIONS.items():
            for hs, hn in ((None, "VWAP stop"), (1.0, "hard 1R")):
                tr = run(m1, a, b, hs)
                cells.append((stats(tr, f"{s} | {sess} | {hn}"), tr))

    print()
    print("-" * 100)
    print(f"{'cell':<44}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}"
          f"{'win':>7}{'drag':>7}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}")
    print("-" * 100)
    for s, _ in cells:
        if s["n"] == 0:
            print(f"{s['label']:<44}{'0':>6}")
            continue
        print(f"{s['label']:<44}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
              f"{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}")

    print()
    print("-" * 100)
    print("GATES")
    print("-" * 100)
    for s, _ in cells:
        print(f"{s['label']:<44}{gate(s)}")

    allt = []
    for s, tr in cells:
        if tr.empty:
            continue
        t = tr.copy()
        t["label"] = s["label"]
        allt.append(t)
    if allt:
        pd.concat(allt).to_csv(HERE / "154_vwap_trades.csv", index=False)
        print("\nper-trade tape -> 154_vwap_trades.csv")


if __name__ == "__main__":
    main()
