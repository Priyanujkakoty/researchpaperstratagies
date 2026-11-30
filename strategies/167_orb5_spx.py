"""ssrn-4729284 — 5-minute Opening Range Breakout, Zarattini / Barbon / Aziz.

"A Profitable Day Trading Strategy for the U.S. Equity Market", first version
February 2024.

WHAT IS AND IS NOT TESTED
-------------------------
The paper trades a screener-selected universe of US equities: opening price
above $5, 14-day average volume at least 1,000,000 shares, 14-day ATR above
$0.50. This terminal has no US equity universe and no per-stock intraday tape,
so the cross-sectional selection cannot be reproduced and the paper's headline
number cannot be replicated.

What CAN be reproduced is the rule itself, which is completely mechanical:

  1. Look at the first 5-minute candle of the regular session, 9:30-9:35 ET.
  2. If it closed above its open (bullish), only long trades are allowed.
     If it closed below its open (bearish), only short trades are allowed.
     This direction filter is the paper's own contribution and it is explicit.
  3. Enter on a stop order at that candle's high (long) or low (short).
  4. Stop loss at 10% of the 14-day daily ATR, measured from the entry.
  5. No profit target. Exit at the end of the day.

Run on the S&P 500 index CFD, this answers one narrow question: does the
direction filter and the 10%-ATR stop carry an edge on a liquid intraday
instrument, absent the stock-selection layer? It does not answer whether the
paper's screener is profitable. That distinction is the whole point of running
it.

CONTROLS
--------
The paper's claim is that the direction filter is what makes the strategy work.
So the same entries, stops and exits are also run with the direction filter
reversed, and with every trade forced long, and with every trade forced short.
If the filter adds nothing, the four versions sit on top of each other. If the
paper is right, the as-written version beats the reversed one.

R unit
------
Defined by the rules: R = (exit - entry) / (entry - stop). The stop is 10% of
the 14-day ATR, so R is 10% ATR per unit of risk by construction.

Intrabar order
--------------
When a bar touches both the stop and the trigger, the stop is assumed first.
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

SYM = "SPX500"
POINT = 0.1
START = pd.Timestamp("2012-08-06", tz="UTC")

IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

ATR_N = 14
STOP_FRAC = 0.10          # 10% of the 14-day ATR

PROP = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}
PROP_RISKS = (0.0075, 0.010, 0.0125)
SIMS = 10_000
SEED = 20261201


def load_m1(sym: str) -> pd.DataFrame:
    d = pd.read_csv(FILES / f"brk_{sym}_M1V.csv", header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread_pts"])
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d = d[d["time"] >= START].reset_index(drop=True)
    d["spread"] = d["spread_pts"].astype(float) * POINT
    return d[["time", "open", "high", "low", "close", "spread"]]


def daily_atr(m1: pd.DataFrame) -> pd.Series:
    """14-day ATR from the daily bars, shifted so only completed days are used."""
    t = m1["time"].dt.tz_convert(ET)
    day = t.dt.normalize().dt.tz_localize(None)
    g = m1.groupby(day)
    d = pd.DataFrame({"high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last()}).sort_index()
    pc = d["close"].shift(1)
    tr = pd.concat([d["high"] - d["low"],
                    (d["high"] - pc).abs(),
                    (d["low"] - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(ATR_N, min_periods=ATR_N).mean().shift(1)
    return atr


def sessions(m1: pd.DataFrame) -> pd.DataFrame:
    """Per ET day: index of the 9:30 bar, the 9:34 bar, and the 16:00 bar."""
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    day = t.dt.normalize().dt.tz_localize(None)
    day_i = day.to_numpy().astype("datetime64[ns]").view("i8")

    uniq, starts = np.unique(day_i, return_index=True)
    starts = np.append(starts, len(mod))

    rows = []
    for k in range(len(uniq)):
        s, e = starts[k], starts[k + 1]
        if e <= s:
            continue
        seg = mod[s:e]
        i0 = s + np.searchsorted(seg, 9 * 60 + 30, side="left")
        i5 = s + np.searchsorted(seg, 9 * 60 + 34, side="left")
        i1 = s + np.searchsorted(seg, 16 * 60, side="right") - 1
        if i0 >= e or i5 >= e or i1 < i0:
            continue
        # the 5-minute candle must actually be five minutes of tape
        if mod[i0] != 9 * 60 + 30 or mod[i5] != 9 * 60 + 34:
            continue
        if mod[i1] < 15 * 60 + 55:
            continue
        rows.append(dict(day=uniq[k], i0=i0, i5=i5, i1=i1))

    out = pd.DataFrame(rows)
    out["date"] = pd.to_datetime(out["day"])
    return out


def run(m1: pd.DataFrame, sess: pd.DataFrame, atr: pd.Series,
        mode: str) -> pd.DataFrame:
    """mode: as_written | reversed | long_only | short_only."""
    op = m1["open"].to_numpy()
    hi = m1["high"].to_numpy()
    lo = m1["low"].to_numpy()
    cl = m1["close"].to_numpy()
    sp = m1["spread"].to_numpy()
    dates = sess["date"].to_numpy()

    rows = []
    for j in range(len(sess)):
        d = sess.iloc[j]
        i0, i5, i1 = int(d["i0"]), int(d["i5"]), int(d["i1"])
        a = atr.get(pd.Timestamp(dates[j]))
        if not np.isfinite(a) or a <= 0:
            continue

        c_open, c_close = op[i0], cl[i5]
        c_high = hi[i0:i5 + 1].max()
        c_low = lo[i0:i5 + 1].min()

        if mode == "long_only":
            side = 1
        elif mode == "short_only":
            side = -1
        else:
            if c_close > c_open:
                side = 1
            elif c_close < c_open:
                side = -1
            else:
                continue
            if mode == "reversed":
                side = -side

        risk = STOP_FRAC * a
        trigger = c_high if side > 0 else c_low
        stop = trigger - side * risk

        entry_i = None
        for k in range(i5 + 1, i1 + 1):
            if side > 0:
                if lo[k] <= stop:
                    break                       # stopped before the trigger
                if hi[k] >= trigger:
                    entry_i = k
                    break
            else:
                if hi[k] >= stop:
                    break
                if lo[k] <= trigger:
                    entry_i = k
                    break
        if entry_i is None:
            continue

        # stop-order fill: gap through the trigger fills at the open
        entry = max(trigger, op[entry_i]) if side > 0 else min(trigger, op[entry_i])

        exit_px, exit_i = cl[i1], i1
        for k in range(entry_i + 1, i1 + 1):
            if side > 0 and lo[k] <= stop:
                exit_px, exit_i = stop, k
                break
            if side < 0 and hi[k] >= stop:
                exit_px, exit_i = stop, k
                break

        gross = side * (exit_px - entry)
        cost = sp[entry_i]
        rows.append(dict(
            date=pd.Timestamp(dates[j]),
            side=side, entry=entry, stop=stop, exit=exit_px,
            risk=risk, r=(gross - cost) / risk,
            bp=(gross - cost) / entry * 1e4,
            drag=cost / risk,
            mode=mode,
        ))
    return pd.DataFrame(rows)


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def gate(s: dict) -> str:
    if s["n"] == 0:
        return "NO TRADES"
    f = []
    if s["per_yr"] < 8:
        f.append("few")
    if not s["IS_mean"] > 0:
        f.append("IS<=0")
    if not s["OOS_mean"] > 0:
        f.append("OOS<=0")
    if not s["OOS_t"] >= 1.5:
        f.append("OOSt<1.5")
    if not s["OOS_n"] >= 40:
        f.append("OOSn<40")
    if not s["drag"] <= 0.10:
        f.append("drag>10%")
    return "PASS" if not f else "FAIL: " + ",".join(f)


def summarise(tr: pd.DataFrame, label: str) -> dict:
    if tr is None or tr.empty:
        return {"label": label, "n": 0}
    is_ = tr[tr["date"] <= IS_END]["r"]
    oos = tr[tr["date"] >= OOS_START]["r"]
    span = max((tr["date"].max() - tr["date"].min()).days / 365.25, 1e-9)
    return {
        "label": label, "n": len(tr), "per_yr": len(tr) / span,
        "meanR": tr["r"].mean(), "t": tstat(tr["r"]),
        "win": (tr["r"] > 0).mean(), "drag": tr["drag"].median(),
        "bp": tr["bp"].mean(),
        "IS_mean": is_.mean() if len(is_) else np.nan,
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
    }


def day_blocks(df: pd.DataFrame):
    cal = pd.date_range(df["date"].min().normalize(), df["date"].max().normalize(), freq="B")
    grouped = df.groupby(df["date"].dt.normalize())["r"].apply(np.asarray)
    blocks = [grouped.get(d, np.empty(0, float)) for d in cal]
    k = max(len(b) for b in blocks)
    mat = np.full((len(blocks), k), np.nan)
    for i, b in enumerate(blocks):
        if len(b):
            mat[i, :len(b)] = b
    return mat, {"per_day": len(df) / len(cal)}


def simulate(mat, risk, rules, sims=SIMS, days=60, seed=SEED):
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(mat), size=(sims, days))
    paths = mat[picks]
    k_max = paths.shape[2]
    bal = np.full(sims, 5_000.0)
    peak = bal.copy()
    dead = np.zeros(sims, bool)
    passed = np.zeros(sims, bool)
    why = np.zeros(sims, np.int8)
    day_of = np.full(sims, -1, np.int16)
    for d in range(days):
        day_start = bal.copy()
        limit = rules["daily"] * day_start
        for k in range(k_max):
            r = paths[:, d, k]
            active = (~dead) & (~passed) & ~np.isnan(r)
            if not active.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(active, bal + rr * risk * bal, bal)
            bd = active & ((day_start - bal) >= limit)
            peak = np.maximum(peak, bal)
            bm = active & ~bd & ((peak - bal) >= rules["maxdd"])
            hit = active & ~bd & ~bm & (bal >= rules["target"])
            why = np.where(bd, 1, why)
            why = np.where(bm, 2, why)
            why = np.where(hit, 3, why)
            day_of = np.where((hit | bd | bm) & (day_of < 0), d, day_of)
            dead |= bd | bm
            passed |= hit
    return {"pass": passed, "dead_daily": why == 1, "dead_max": why == 2,
            "dead": dead, "final": bal, "day_of_pass": day_of}


def prop_row(mat, rules, risk) -> dict:
    st = simulate(mat, risk, rules)
    n = len(st["pass"])
    p = float(st["pass"].mean())
    return {"pass": p * 100, "se": np.sqrt(p * (1 - p) / n) * 100,
            "fail_max": float(st["dead_max"].mean()) * 100,
            "fail_daily": float(st["dead_daily"].mean()) * 100,
            "timeout": float((~st["pass"] & ~st["dead"]).mean()) * 100,
            "e_bal": float(st["final"].mean()),
            "days": float(np.median(st["day_of_pass"][st["pass"]] + 1))
            if st["pass"].any() else np.nan}


def main() -> None:
    m1 = load_m1(SYM)
    atr = daily_atr(m1)
    sess = sessions(m1)
    print(f"{SYM}: {len(m1):,} M1 bars, {len(sess):,} sessions with a 9:30-9:35 candle",
          flush=True)
    print(f"  median 14-day ATR {atr.median():.1f} index pts, "
          f"so the stop is typically {STOP_FRAC * atr.median():.1f} pts", flush=True)

    cells = {}
    for mode in ("as_written", "reversed", "long_only", "short_only"):
        tr = run(m1, sess, atr, mode)
        cells[mode] = tr
        print(f"  {mode:<12} {len(tr):>5} trades", flush=True)

    print()
    print("=" * 116)
    print("ssrn-4729284  5-min ORB on SPX500 — rule mechanics only")
    print("The US-equity screener (open>$5, 14d volume>=1M, 14d ATR>$0.50) is not")
    print("reproducible here, so this is NOT the paper's headline result.")
    print("=" * 116)
    print(f"{'version':<12}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
          f"{'drag':>7}{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 116)
    rows = []
    for mode, tr in cells.items():
        s = summarise(tr, mode)
        rows.append((mode, s, tr))
        if s["n"] == 0:
            print(f"{mode:<12}{'0':>6}   NO TRADES")
            continue
        print(f"{mode:<12}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
              f"{s['bp']:>8.2f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
              f"{s['OOS_t']:>7.2f}   {gate(s)}")

    print()
    print("DOES THE DIRECTION FILTER ADD ANYTHING?")
    a = cells["as_written"]["r"]
    b = cells["reversed"]["r"]
    print(f"  as written {a.mean():+.4f}R   reversed {b.mean():+.4f}R   "
          f"difference {a.mean() - b.mean():+.4f}R")
    if len(a) > 2 and len(b) > 2:
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        if va + vb > 0:
            print(f"  Welch t on the difference: {(a.mean() - b.mean()) / np.sqrt(va + vb):.2f}")
    print(f"  long only  {cells['long_only']['r'].mean():+.4f}R   "
          f"short only {cells['short_only']['r'].mean():+.4f}R")

    print()
    print("=" * 116)
    print("PROP ARITHMETIC — as written")
    print("=" * 116)
    tr = cells["as_written"]
    s = summarise(tr, "as_written")
    if s["n"] >= 100 and s["meanR"] > 0:
        mat, info = day_blocks(tr)
        print(f"n {s['n']:,}  mean {s['meanR']:+.3f}R  t {s['t']:.2f}  "
              f"trades/day {info['per_day']:.2f}")
        for rn, rules in PROP.items():
            for risk in PROP_RISKS:
                r = prop_row(mat, rules, risk)
                print(f"  {rn:<10}{risk*100:5.2f}%  pass {r['pass']:6.2f} ±{r['se']:4.2f}  "
                      f"failDD {r['fail_max']:5.2f}  failDay {r['fail_daily']:5.2f}  "
                      f"timeout {r['timeout']:5.2f}  med {r['days']:3.0f}d  "
                      f"E[bal] ${r['e_bal']:.0f}")
    else:
        print("as-written version is not positive on the full sample; no prop run")

    out = []
    for mode, tr in cells.items():
        if not tr.empty:
            out.append(tr.assign(cell=mode))
    if out:
        pd.concat(out).to_csv(HERE / "167_orb5_trades.csv", index=False)
        print("\ntape -> 167_orb5_trades.csv")


if __name__ == "__main__":
    main()
