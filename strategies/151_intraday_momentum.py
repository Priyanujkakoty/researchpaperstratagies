"""Intraday momentum on a Noise Area — Zarattini, Aziz & Barbon (2024/2025),
"Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)",
SSRN 4824172.

Published rules, verbatim from the paper, before any adaptation
--------------------------------------------------------------
Noise Area, computed on day t from the previous 14 sessions:

  1. move(t-i, 09:30->HH:MM) = |Close(t-i, HH:MM) / Open(t-i, 09:30) - 1|
  2. sigma(t, HH:MM) = mean over i = 1..14 of move(t-i, 09:30->HH:MM)
  3. UpperBound(t, HH:MM) = max(Open(t,09:30), Close(t-1,16:00)) * (1 + sigma)
     LowerBound(t, HH:MM) = min(Open(t,09:30), Close(t-1,16:00)) * (1 - sigma)

Trading:
  - decisions only at HH:00 and HH:30
  - long when price is above the Upper Bound, short when below the Lower Bound
  - a crossover of the opposite boundary closes the position and opens the
    opposite one
  - everything is closed at the market close (16:00)
  - base model uses the opposite boundary as a trailing stop

Adaptation, stated plainly
--------------------------
The paper trades SPY in the US cash session. FX and gold trade around the
clock, so the session has to be chosen. The primary spec keeps the paper's
clock: anchor 09:30 ET, exit 16:00 ET. A second variant moves the same rules
to the London session (03:00-11:00 ET) as a robustness check. A third variant
adds a hard stop at 1R, because a prop account cannot run an unbounded
opposite-boundary stop.

R unit = |entry - opposite boundary at the decision minute|. That is the paper's
own stop, made numeric at the moment of entry.

Costs: one full spread per round turn, taken from each bar's own spread column.
No swap, no commission, no slippage beyond the spread.

Causality: a decision made on the close of minute M is filled at the open of
minute M+1. Nothing reads a bar it could not have seen.
"""

import os
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
# The 1-minute tapes are large and live outside the repo. 151 resolves them
# next to itself by default; M1_DIR lets a caller point at wherever they are.
M1_DIR = Path(os.environ.get("M1_DIR", HERE))
SERV = "Europe/Athens"
ET = "America/New_York"

IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

LOOKBACK = 14          # sigma window, paper's number
CHECKPOINT = 30        # minutes between decisions
SESSIONS = {
    "US 09:30-16:00": (9 * 60 + 30, 16 * 60),
    "London 03:00-11:00": (3 * 60, 11 * 60),
}


# ── data ────────────────────────────────────────────────────────────────────

def load_fx(sym: str) -> pd.DataFrame:
    d = pd.read_csv(M1_DIR / f"m1o_{sym}.csv", parse_dates=["time"])
    d = d.rename(columns={"spread_pips": "spread"})
    # m1o_* store true UTC, but as naive timestamps. Localize so every loader
    # hands back the same tz-aware UTC frame the gold loader produces.
    d["time"] = d["time"].dt.tz_localize("UTC")
    # The spread column is in pips; the price columns are in price units.
    # Convert once, here, so nothing downstream mixes the two.
    unit = 0.01 if sym.endswith("JPY") else 0.0001
    d["spread"] = d["spread"].astype(float) * unit
    return d[["time", "open", "high", "low", "close", "spread"]]


def load_gold() -> pd.DataFrame:
    src = Path(
        r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal"
        r"\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Files\brk_XAUUSD_M1.csv"
    )
    d = pd.read_csv(src, header=None,
                    names=["epoch", "open", "high", "low", "close", "spread_pts"])
    # The terminal writes server time, and the broker observes Europe/Athens DST.
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    # spread column is in points; two decimals means one point is 0.01 USD.
    d["spread"] = d["spread_pts"].astype(float) / 100.0
    d = d.sort_values("time").drop_duplicates("time")
    # The dump reaches back to 2009; trim to the same window the FX pairs cover
    # so every symbol is judged on the same years.
    d = d[d["time"] >= pd.Timestamp("2022-01-01", tz="UTC")]
    return d[["time", "open", "high", "low", "close", "spread"]].reset_index(drop=True)


# ── noise area ──────────────────────────────────────────────────────────────

def session_grid(m1: pd.DataFrame, start_min: int, end_min: int):
    """Close-by-(day, minute) matrix plus the anchor and exit prices.

    Everything is expressed in New York time, so DST never moves the session.
    """
    t_et = m1["time"].dt.tz_convert(ET)
    mod = t_et.dt.hour * 60 + t_et.dt.minute
    day = t_et.dt.normalize().dt.tz_localize(None)

    keep = (mod >= start_min) & (mod <= end_min)
    if not keep.any():
        return None

    sub = m1.loc[keep].copy()
    sub["day"] = day[keep].to_numpy()
    sub["mod"] = mod[keep].to_numpy()
    sub["next_open"] = sub["open"].shift(-1)
    sub["next_time"] = sub["time"].shift(-1)

    closes = sub.pivot_table(index="day", columns="mod", values="close",
                             aggfunc="last").sort_index()
    anchors = sub[sub["mod"] == start_min].set_index("day")["open"]
    exits = sub[sub["mod"] == end_min].set_index("day")["close"]
    return sub, closes, anchors, exits


def sigma_matrix(closes: pd.DataFrame, anchors: pd.Series) -> pd.DataFrame:
    """sigma(day, HH:MM) from the previous LOOKBACK sessions only."""
    rel = closes.div(anchors, axis=0).sub(1.0).abs()
    # shift(1) keeps today out of its own sigma, then average the prior 14 rows.
    return rel.shift(1).rolling(LOOKBACK, min_periods=LOOKBACK).mean()


# ── simulation ──────────────────────────────────────────────────────────────

def run(m1: pd.DataFrame, start_min: int, end_min: int,
        hard_stop_r: float | None,
        take_profit_r: float | None = None) -> pd.DataFrame:
    grid = session_grid(m1, start_min, end_min)
    if grid is None:
        return pd.DataFrame()
    sub, closes, anchors, exits = grid
    sig = sigma_matrix(closes, anchors)
    prev_close = exits.shift(1)

    by_day = {d: g for d, g in sub.groupby("day", sort=True)}
    rows = []

    for day, g in by_day.items():
        if day not in sig.index or day not in prev_close.index:
            continue
        s_row = sig.loc[day].dropna()
        if s_row.empty:
            continue
        a = anchors.get(day, np.nan)
        pc = prev_close.get(day, np.nan)
        if not np.isfinite(a) or not np.isfinite(pc):
            continue

        hi_ref, lo_ref = max(a, pc), min(a, pc)
        mins = g["mod"].to_numpy()
        close = g["close"].to_numpy()
        high = g["high"].to_numpy()
        low = g["low"].to_numpy()
        opens = g["open"].to_numpy()
        spreads = g["spread"].to_numpy()
        times = g["time"].to_numpy()

        pos = 0
        entry = 0.0
        entry_i = 0
        risk = 0.0
        stop_px = np.nan
        tp_px = np.nan

        def close_trade(i_exit: int, px: float):
            nonlocal pos
            if pos == 0:
                return
            gross = (px - entry) * pos
            cost = spreads[entry_i]
            rows.append({
                "day": day, "side": pos, "entry_i": entry_i, "exit_i": i_exit,
                "entry": entry, "exit": px, "risk": risk,
                "r": (gross - cost) / risk if risk > 0 else np.nan,
                "drag": cost / risk if risk > 0 else np.nan,
                "entry_time": times[entry_i], "exit_time": times[i_exit],
            })
            pos = 0

        for i, m in enumerate(mins):
            # hard stop is checked on every bar while a position is open
            if pos != 0 and hard_stop_r is not None and np.isfinite(stop_px):
                if pos > 0 and low[i] <= stop_px:
                    close_trade(i, min(opens[i], stop_px))
                elif pos < 0 and high[i] >= stop_px:
                    close_trade(i, max(opens[i], stop_px))

            # take profit is checked on the same bar, after the stop: a bar that
            # touches both is scored as the stop, because the intrabar order is
            # unknowable from 1-minute OHLC and the pessimistic read is the one
            # that keeps a live account alive
            if pos != 0 and take_profit_r is not None and np.isfinite(tp_px):
                if pos > 0 and high[i] >= tp_px:
                    close_trade(i, max(opens[i], tp_px))
                elif pos < 0 and low[i] <= tp_px:
                    close_trade(i, min(opens[i], tp_px))

            is_checkpoint = (m % CHECKPOINT == 0) and (start_min < m < end_min)
            if not is_checkpoint:
                continue
            if m not in s_row.index:
                continue
            s = s_row[m]
            up = hi_ref * (1.0 + s)
            dn = lo_ref * (1.0 - s)
            px = close[i]
            fill_i = i + 1
            if fill_i >= len(mins):
                continue
            fill_px = opens[fill_i]

            want = 0
            if px > up:
                want = 1
            elif px < dn:
                want = -1

            if pos != 0:
                reverse = (pos > 0 and want == -1) or (pos < 0 and want == 1)
                if reverse:
                    close_trade(i, px)

            if pos == 0 and want != 0:
                pos = want
                entry = fill_px
                entry_i = fill_i
                risk = abs(fill_px - (dn if want > 0 else up))
                if risk <= 0:
                    pos = 0
                    continue
                stop_px = (fill_px - hard_stop_r * risk if want > 0
                           else fill_px + hard_stop_r * risk) if hard_stop_r else np.nan
                tp_px = (fill_px + take_profit_r * risk if want > 0
                         else fill_px - take_profit_r * risk) if take_profit_r else np.nan

        # force flat at the session exit
        if pos != 0:
            close_trade(len(mins) - 1, close[-1])

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["date"] = out["day"]
    return out


# ── statistics ──────────────────────────────────────────────────────────────

def tstat(x) -> float:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def split_stats(tr: pd.DataFrame, label: str) -> dict:
    if tr.empty:
        return {"label": label, "n": 0}
    is_ = tr[tr["date"] <= IS_END]["r"]
    oos = tr[tr["date"] >= OOS_START]["r"]
    return {
        "label": label,
        "n": len(tr),
        "per_yr": len(tr) / ((tr["date"].max() - tr["date"].min()).days / 365.25),
        "meanR": tr["r"].mean(),
        "t": tstat(tr["r"]),
        "win": (tr["r"] > 0).mean(),
        "drag": tr["drag"].median(),
        "IS_n": len(is_), "IS_mean": is_.mean() if len(is_) else np.nan,
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
    }


def gate(s: dict) -> str:
    if s["n"] == 0:
        return "NO TRADES"
    fails = []
    if s["per_yr"] < 8:
        fails.append("few trades")
    if not (s["IS_mean"] > 0):
        fails.append("IS<=0")
    if not (s["OOS_mean"] > 0):
        fails.append("OOS<=0")
    if not (s["OOS_t"] >= 1.5):
        fails.append("OOS t<1.5")
    if not (s["OOS_n"] >= 40):
        fails.append("OOS n<40")
    if not (s["drag"] <= 0.10):
        fails.append("drag>10%")
    return "PASS" if not fails else "FAIL: " + ",".join(fails)


def main():
    syms = {
        "XAUUSD": load_gold(),
        "EURUSD": load_fx("EURUSD"),
        "USDJPY": load_fx("USDJPY"),
    }

    print("=" * 96)
    print("Intraday momentum on a Noise Area — SSRN 4824172")
    print("sigma = 14 sessions, decisions at :00 and :30, fill next bar open")
    print("=" * 96)
    for name, d in syms.items():
        print(f"  {name:<8} {len(d):>9,} M1 bars  "
              f"{d['time'].min()} -> {d['time'].max()}")

    cells = []
    for name, m1 in syms.items():
        for sess_name, (a, b) in SESSIONS.items():
            for hs, hs_name in ((None, "band stop"), (1.0, "hard 1R stop")):
                label = f"{name} | {sess_name} | {hs_name}"
                tr = run(m1, a, b, hs)
                s = split_stats(tr, label)
                cells.append((name, sess_name, hs_name, s, tr))

    print()
    print("-" * 96)
    print(f"{'cell':<46}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}"
          f"{'win':>7}{'drag':>7}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}")
    print("-" * 96)
    for name, sess, hsn, s, _ in cells:
        if s["n"] == 0:
            print(f"{s['label']:<46}{'0':>6}")
            continue
        print(f"{s['label']:<46}{s['n']:>6}{s['per_yr']:>6.1f}"
              f"{s['meanR']:>8.3f}{s['t']:>7.2f}{s['win']*100:>6.1f}%"
              f"{s['drag']*100:>6.1f}%{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
              f"{s['OOS_t']:>7.2f}")

    print()
    print("-" * 96)
    print("GATES")
    print("-" * 96)
    for name, sess, hsn, s, _ in cells:
        print(f"{s['label']:<46}{gate(s)}")

    # Persist the per-trade tape for the cells that survive, plus a full dump.
    alltr = []
    for name, sess, hsn, s, tr in cells:
        if tr.empty:
            continue
        t = tr.copy()
        t["symbol"] = name
        t["session"] = sess
        t["stop"] = hsn
        alltr.append(t)
    if alltr:
        pd.concat(alltr).to_csv(HERE / "151_intraday_momentum_trades.csv", index=False)
        print("\nper-trade tape -> 151_intraday_momentum_trades.csv")


if __name__ == "__main__":
    main()
