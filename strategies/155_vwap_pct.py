"""VWAP trend trading — Zarattini & Aziz (2023), "Volume Weighted Average Price
(VWAP): The Holy Grail for Day Trading Systems", SSRN 4631351.

Published rules, verbatim, before any adaptation
------------------------------------------------
  VWAP = sum(HLC_t/3 * Volume_t) / sum(Volume_t), accumulated from the session open

  - wait for the first 1-minute candle to close after the 09:30 open
  - at 09:31, if that candle closed above VWAP go long, below VWAP go short
  - stop loss: the price level where a 1-minute candle closes back through VWAP
  - the position is held until stopped or until the 16:00 ET close
  - "the strategy always implied an open position": a stop is a reversal, the
    book re-enters on the opposite side at the next bar
  - sizing: 100% of available equity, no leverage, no fixed risk per trade
    ("the stop is not fixed and depends on the time-varying VWAP ... we cannot
    employ a position sizing approach based on a fixed risk percentage")

Why this script measures percent, not R
---------------------------------------
The paper is explicit that R does not exist for this system: the stop is the
VWAP line itself, so the distance from entry to stop collapses to near zero
whenever price sits on VWAP. Dividing by that distance produces meaningless
hundreds-of-R trades. 154_vwap_trend.py tried exactly that and returned 27,859
gold trades with a 14.5% win rate and 39% drag — the signature of a risk
denominator that has gone to zero, not a strategy result.

So this script uses the paper's own accounting: each trade's return is measured
as a fraction of the price paid, positions are sized at 100% of equity, and the
equity curve is compounded. Costs are the broker's own per-bar spread, charged
once per round turn.

That is the only frame in which the published result is even defined. A prop
account cannot trade this system as published — there is no per-trade risk to
size against the 5% daily rule — and that is itself a finding, reported below
rather than papered over with a synthetic stop.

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
TRADING_DAYS = 252.0


# ── data ────────────────────────────────────────────────────────────────────

def load(sym: str) -> pd.DataFrame:
    src = FILES / f"brk_{sym}_M1V.csv"
    d = pd.read_csv(src, header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread_pts"])
    # Terminal writes server time; the broker observes Europe/Athens DST.
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d = d[d["time"] >= START]
    d["spread"] = d["spread_pts"].astype(float) * POINT[sym]
    d["vol"] = d["vol"].astype(float).clip(lower=0.0)
    return d[["time", "open", "high", "low", "close", "vol", "spread"]].reset_index(drop=True)


# ── simulation ──────────────────────────────────────────────────────────────

def run(m1: pd.DataFrame, start_min: int, end_min: int) -> pd.DataFrame:
    """Paper rules, percent accounting, 100%-equity sizing, compounding."""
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
        c = g["close"].to_numpy(float)
        sp = g["spread"].to_numpy(float)
        v = g["vol"].to_numpy(float)
        tm = g["time"].to_numpy()
        n = len(g)
        if n < 5:
            continue

        # Session-anchored VWAP on typical price, accumulated from the open.
        tp = (g["high"].to_numpy(float) + g["low"].to_numpy(float) + c) / 3.0
        pv = np.cumsum(tp * v)
        vv = np.cumsum(v)
        with np.errstate(divide="ignore", invalid="ignore"):
            vwap = np.where(vv > 0, pv / vv, np.nan)
        vwap = pd.Series(vwap).ffill().to_numpy()
        if not np.isfinite(vwap[0]):
            continue

        pos = 0
        entry = 0.0
        entry_i = 0
        equity = 1.0

        def close_trade(i_exit: int, px: float):
            nonlocal pos, equity
            if pos == 0:
                return
            gross = (px - entry) * pos
            cost = sp[entry_i]
            net_pct = (gross - cost) / entry          # fraction of capital at risk
            equity *= 1.0 + net_pct
            rows.append({
                "day": d, "side": pos,
                "entry_time": tm[entry_i], "exit_time": tm[i_exit],
                "entry": entry, "exit": px,
                "net_pct": net_pct,
                "stop_dist_pct": abs(entry - vwap[entry_i]) / entry,
                "bars_held": i_exit - entry_i,
                "equity": equity,
            })
            pos = 0

        for i in range(1, n):
            # paper's exit: a candle closes back through VWAP
            if pos != 0 and np.isfinite(vwap[i - 1]):
                through = ((pos > 0 and c[i - 1] < vwap[i - 1]) or
                           (pos < 0 and c[i - 1] > vwap[i - 1]))
                if through:
                    close_trade(i, o[i])

            # paper's re-entry: always in the market, direction from the last close
            if pos == 0 and np.isfinite(vwap[i - 1]) and c[i - 1] != vwap[i - 1]:
                pos = 1 if c[i - 1] > vwap[i - 1] else -1
                entry = o[i]
                entry_i = i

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


def curve_stats(tr: pd.DataFrame) -> dict:
    """Daily equity curve -> return, vol, Sharpe, max drawdown."""
    if tr.empty:
        return {}
    daily = tr.groupby("date")["net_pct"].apply(lambda x: np.prod(1 + x.to_numpy()) - 1)
    eq = (1 + daily).cumprod()
    peak = eq.cummax()
    dd = (eq / peak - 1).min()
    yrs = (daily.index.max() - daily.index.min()).days / 365.25
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if yrs > 0 else np.nan
    vol = daily.std(ddof=1) * np.sqrt(TRADING_DAYS)
    sharpe = daily.mean() / daily.std(ddof=1) * np.sqrt(TRADING_DAYS) if daily.std(ddof=1) > 0 else np.nan
    return {"total": eq.iloc[-1] - 1, "cagr": cagr, "vol": vol,
            "sharpe": sharpe, "mdd": dd, "days": len(daily)}


def stats(tr: pd.DataFrame, label: str) -> dict:
    if tr.empty:
        return {"label": label, "n": 0}
    is_ = tr[tr["date"] <= IS_END]["net_pct"]
    oos = tr[tr["date"] >= OOS_START]["net_pct"]
    span = (tr["date"].max() - tr["date"].min()).days / 365.25
    cs = curve_stats(tr)
    return {
        "label": label, "n": len(tr), "per_yr": len(tr) / span,
        "mean_bp": tr["net_pct"].mean() * 1e4,
        "t": tstat(tr["net_pct"]),
        "win": (tr["net_pct"] > 0).mean(),
        "bars": tr["bars_held"].median(),
        "stop_pct": tr["stop_dist_pct"].median() * 1e4,
        "IS_n": len(is_), "IS_bp": is_.mean() * 1e4 if len(is_) else np.nan,
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_bp": oos.mean() * 1e4 if len(oos) else np.nan,
        "OOS_t": tstat(oos),
        **cs,
    }


def main() -> None:
    syms = {s: load(s) for s in ("XAUUSD", "EURUSD", "USDJPY")}

    print("=" * 118)
    print("VWAP trend trading — SSRN 4631351")
    print("entry on the first close vs VWAP, exit on a VWAP close, always in the market")
    print("100% equity, percent accounting, costs = broker's own per-bar spread")
    print("=" * 118)
    for s, d in syms.items():
        print(f"  {s:<8} {len(d):>9,} M1 bars  {d['time'].min().date()} -> "
              f"{d['time'].max().date()}  median spread {d['spread'].median():.5f}")

    cells = []
    for s, m1 in syms.items():
        for sess, (a, b) in SESSIONS.items():
            tr = run(m1, a, b)
            cells.append((stats(tr, f"{s} | {sess}"), tr))

    print()
    print("-" * 118)
    print(f"{'cell':<30}{'n':>7}{'/yr':>7}{'bp/trade':>10}{'t':>7}{'win':>7}"
          f"{'bars':>6}{'stop bp':>9}{'CAGR':>8}{'vol':>7}{'Sharpe':>8}{'MDD':>8}")
    print("-" * 118)
    for s, _ in cells:
        if s["n"] == 0:
            print(f"{s['label']:<30}{'0':>7}")
            continue
        print(f"{s['label']:<30}{s['n']:>7,}{s['per_yr']:>7.0f}{s['mean_bp']:>10.2f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['bars']:>6.0f}"
              f"{s['stop_pct']:>9.1f}{s['cagr']*100:>7.1f}%{s['vol']*100:>6.1f}%"
              f"{s['sharpe']:>8.2f}{s['mdd']*100:>7.1f}%")

    print()
    print("-" * 118)
    print("IS / OOS split, basis points per trade")
    print("-" * 118)
    print(f"{'cell':<30}{'IS n':>7}{'IS bp':>9}{'IS t':>7}"
          f"{'OOS n':>8}{'OOS bp':>9}{'OOS t':>7}")
    print("-" * 118)
    for s, _ in cells:
        if s["n"] == 0:
            continue
        print(f"{s['label']:<30}{s['IS_n']:>7,}{s['IS_bp']:>9.2f}{s['IS_t']:>7.2f}"
              f"{s['OOS_n']:>8,}{s['OOS_bp']:>9.2f}{s['OOS_t']:>7.2f}")

    allt = []
    for s, tr in cells:
        if tr.empty:
            continue
        t = tr.copy()
        t["label"] = s["label"]
        allt.append(t)
    if allt:
        pd.concat(allt).to_csv(HERE / "155_vwap_pct_trades.csv", index=False)
        print("\nper-trade tape -> 155_vwap_pct_trades.csv")


if __name__ == "__main__":
    main()
