"""195 -- what a real stop does to the overreaction cells.

The OVR cells have no stop loss. Their exit is the clock. R is defined as
PnL / ATR(14), which sets position size but protects nothing.

On the tape their worst losses stayed near 1R (0.66 to 1.13R), which is why the
book scores well. That is a property of a 32-50 trade sample, not a bound. This
file measures what happens when the ATR actually becomes a stop.

Method: regenerate each OVR trade with its entry and exit timestamps, then walk
the 1-minute bars between them. If price touches entry -/+ k*ATR before the
clock exit, the trade closes there instead. Gap-through fills at the bar open,
not at the stop price, so slippage is charged honestly.

The signal is untouched. Only the exit changes. That isolates the cost of
having a stop, which is the question.

Reported for k = 1.0, 1.5, 2.0, 3.0 ATR, against no stop at all.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
spec = importlib.util.spec_from_file_location("p159", HERE / "159_paper_tests.py")
p = importlib.util.module_from_spec(spec)
sys.modules["p159"] = p
spec.loader.exec_module(p)

p.POINT.update({"AUDUSD": 0.00001})

TIMING = {
    "USDJPY": {"pos": 16 * 60, "neg": 17 * 60},
    "AUDUSD": {"pos": 17 * 60, "neg": 16 * 60},
}
EUROPE = 9 * 60
SERV = p.SERV


def ovr_trades(sym: str, m1: pd.DataFrame, daily: pd.DataFrame,
               timing: dict) -> pd.DataFrame:
    """OVR S1 and S2 with entry and exit timestamps kept."""
    s = p.snap(m1, SERV, [-2, -1, timing["pos"], timing["neg"], EUROPE])
    day_open = s[-2]["open"]
    day_close = s[-1]["close"]
    R = (day_close / day_open - 1.0) * 100.0

    px = pd.DataFrame({
        "R": R,
        "day_open": day_open,
        "day_close": day_close,
        "t_open": s[-2]["time"],
        "px_pos": s[timing["pos"]]["close"],
        "px_neg": s[timing["neg"]]["close"],
        "t_pos": s[timing["pos"]]["time"],
        "t_neg": s[timing["neg"]]["time"],
        "spread": s[timing["pos"]]["spread"].fillna(s[timing["neg"]]["spread"]),
        "europe": s[EUROPE]["close"],
        "t_euro": s[EUROPE]["time"],
        "t_close": s[-1]["time"],
    })
    px["atr"] = daily["atr"].reindex(px.index)
    px = px[px["atr"] > 0]

    run = {"pos": (px["px_pos"] / px["day_open"] - 1.0) * 100.0,
           "neg": (px["px_neg"] / px["day_open"] - 1.0) * 100.0}

    rows = []
    for n in (10,):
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

            # S1: enter at the timing hour, exit at the day close
            for i in np.flatnonzero(hit.to_numpy()):
                sub = px.iloc[i]
                ent, ext = sub[pcol], sub["day_close"]
                if not (np.isfinite(ent) and np.isfinite(ext)):
                    continue
                rows.append({
                    "cell": f"{sym} | OVR n={n} {tag} S1",
                    "side": side, "entry": float(ent), "exit": float(ext),
                    "t_in": sub[tcol], "t_out": sub["t_close"],
                    "atr": float(sub["atr"]), "spread": float(sub["spread"]),
                })

            # S2: enter at the next day open, exit at the European open
            hit2 = hit.shift(1).fillna(False)
            for i in np.flatnonzero(hit2.to_numpy()):
                sub = px.iloc[i]
                ent, ext = sub["day_open"], sub["europe"]
                if not (np.isfinite(ent) and np.isfinite(ext)):
                    continue
                rows.append({
                    "cell": f"{sym} | OVR n={n} {tag} S2",
                    "side": -side, "entry": float(ent), "exit": float(ext),
                    "t_in": sub["t_open"], "t_out": sub["t_euro"],
                    "atr": float(sub["atr"]), "spread": float(sub["spread"]),
                })

    return pd.DataFrame(rows)


def stop_overlay(tr: pd.DataFrame, m1: pd.DataFrame, k: float) -> pd.DataFrame:
    """Walk the minute bars between entry and exit; close early if the stop hits."""
    t = m1["time"].to_numpy("datetime64[ns]").astype("int64")
    high = m1["high"].to_numpy()
    low = m1["low"].to_numpy()
    op = m1["open"].to_numpy()

    def ns(x):
        if x is None:
            return None
        ts = pd.Timestamp(x)
        if ts is pd.NaT or pd.isna(ts):
            return None
        if ts.tzinfo is not None:
            ts = ts.tz_convert("UTC").tz_localize(None)
        return np.int64(ts.value)

    out = []
    for row in tr.itertuples():
        ent = row.entry
        atr = row.atr
        side = row.side
        stop = ent - side * k * atr

        a = ns(row.t_in)
        i0 = int(np.searchsorted(t, a, side="left"))
        # S2 exits at the European open of the following day; bound the scan at
        # the next day's 09:00 server time, which is what EUROPE resolves to
        b = ns(row.t_out)
        if b is None:
            b = ns(pd.Timestamp(row.t_in).normalize() + pd.Timedelta(days=1))
        i1 = int(np.searchsorted(t, b, side="right"))
        i0 = max(i0, 0)
        i1 = min(i1, len(t))

        r = np.nan
        if i1 > i0:
            seg_h = high[i0:i1]
            seg_l = low[i0:i1]
            if side > 0:
                breach = np.flatnonzero(seg_l <= stop)
            else:
                breach = np.flatnonzero(seg_h >= stop)
            if len(breach):
                j = i0 + int(breach[0])
                fill = min(op[j], stop) if side > 0 else max(op[j], stop)
                r = ((fill - ent) * side - row.spread) / atr
            else:
                r = ((row.exit - ent) * side - row.spread) / atr
        out.append(r)
    res = tr.copy()
    res["r"] = out
    return res


def baseline_r(tr: pd.DataFrame) -> pd.DataFrame:
    """The clock exit, expressed in R. No stop, same cost model as the overlay."""
    res = tr.copy()
    res["r"] = (((res["exit"] - res["entry"]) * res["side"] - res["spread"])
                / res["atr"])
    return res


def trade_day(t_in: pd.Series, tz: str = SERV) -> pd.Series:
    """The trade's calendar day on the tape's own convention.

    The trade tape dates a trade by the local (server) day, which is what
    `snap()` indexes on. Normalising in UTC instead puts any bar before
    midnight UTC on the *previous* day -- and the first bar of an Athens day
    is 22:00 UTC the day before. That silently shifted every S2 trade one day
    earlier than the tape it was replacing.
    """
    return (pd.to_datetime(t_in, utc=True)
            .dt.tz_convert(tz).dt.normalize().dt.tz_localize(None))


def profile(r) -> dict:
    r = np.asarray(r, float)
    r = r[np.isfinite(r)]
    if len(r) < 10:
        return {}
    w, l = r[r > 0], r[r <= 0]
    if len(w) < 3 or len(l) < 3:
        return {}
    return {"n": len(r), "win": len(w) / len(r), "exp": r.mean(),
            "worst": r.min(), "payoff": abs(w.mean() / l.mean()),
            "t": r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))}


def main() -> None:
    cache = {}
    for sym, timing in TIMING.items():
        m1 = p.load_m1(sym)
        daily = p.daily_bars(m1, SERV)
        cache[sym] = (m1, ovr_trades(sym, m1, daily, timing))

    print("=" * 96)
    print("OVR WITH AND WITHOUT A REAL STOP -- same signals, different exit")
    print("=" * 96)
    for sym in TIMING:
        m1, tr = cache[sym]
        tr = baseline_r(tr)
        cache[sym] = (m1, tr)
        print(f"\n{sym}")
        print(f"{'stop':>10}{'n':>6}{'win%':>8}{'expR':>9}{'t':>7}"
              f"{'worst':>8}{'payoff':>8}{'stopped':>9}")
        base = profile(tr["r"])
        if base:
            print(f"{'none':>10}{base['n']:>6}{base['win']*100:>8.1f}"
                  f"{base['exp']:>+9.3f}{base['t']:>7.2f}{base['worst']:>8.2f}"
                  f"{base['payoff']:>8.2f}{'-':>9}")
        for k in (3.0, 2.0, 1.5, 1.0):
            st = stop_overlay(tr, m1, k)
            s = profile(st["r"])
            if not s:
                continue
            stopped = (st["r"] <= -k * 0.98).mean() * 100
            print(f"{k:>9.1f}R{s['n']:>6}{s['win']*100:>8.1f}"
                  f"{s['exp']:>+9.3f}{s['t']:>7.2f}{s['worst']:>8.2f}"
                  f"{s['payoff']:>8.2f}{stopped:>8.1f}%")

    print()
    print("=" * 96)
    print("PER CELL -- no stop vs a 2 ATR stop")
    print("=" * 96)
    print(f"{'cell':<32}{'exp none':>10}{'exp 2ATR':>10}{'delta':>9}"
          f"{'worst none':>12}{'worst 2ATR':>12}")
    for sym in TIMING:
        m1, tr = cache[sym]
        st = stop_overlay(tr, m1, 2.0)
        for cell, g in tr.groupby("cell"):
            a = profile(g["r"])
            b = profile(st.loc[g.index, "r"])
            if not (a and b):
                continue
            print(f"{cell:<32}{a['exp']:>+10.3f}{b['exp']:>+10.3f}"
                  f"{b['exp']-a['exp']:>+9.3f}{a['worst']:>12.2f}"
                  f"{b['worst']:>12.2f}")

    print()
    print("=" * 96)
    print("THE ANSWER")
    print("=" * 96)
    print("If 'delta' is small, the missing stop was not costing anything and the")
    print("book can keep sizing off ATR. If it is large and negative, the OVR edge")
    print("depends on surviving excursions past 1 ATR, and a real stop destroys it.")


if __name__ == "__main__":
    main()
