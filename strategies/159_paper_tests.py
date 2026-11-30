"""Three papers, one run, identical gates.

Papers under test
-----------------
  MIM   ssrn-2440866  Gao, Han, Li & Zhou (2017), "Market Intraday Momentum"
  OVR   ssrn-3362142  Caporale & Plastun (2019), "Price Overreactions in the Forex"
  VPM   ssrn-7545710  Wang et al. (2026), "Volume-Price-Adjusted MACD"

Instruments: XAUUSD, EURUSD, USDJPY. Broker tape, true UTC, real per-bar spread.

Published rules, verbatim
--------------------------
MIM
  r1  = price(10:00 ET) / close(prev 16:00 ET) - 1
  r12 = price(12:00 ET) / price(11:30 ET) - 1
  long at the start of the last half-hour if the timing signal is positive,
  short otherwise; position closed at the market close.
  Two signals tested: sign(r1), and the combined rule that trades only when
  sign(r1) == sign(r12). No stop loss, no profit target.

OVR
  R_i = (Close_i / Open_i - 1) * 100
  positive overreaction when R_i > mean_n(R) + k*sd_n(R), k = 2
  negative overreaction when R_i < mean_n(R) - k*sd_n(R)
  Strategy 1: when it becomes clear the day is an overreaction day, open in the
  direction of the overreaction, close at the end of the day.
  Strategy 2: at the start of the following day open against the overreaction,
  close at the contrarian timing.
  Timing of overreaction, from the paper's Tables 1 and 2:
      EURUSD positive 19:00, negative 17:00
      USDJPY positive 16:00, negative 17:00

VPM
  adj_t = sum(P_i * Volume_i * sigma_i * rho_i) / sum(Volume_i), i in t-n+1..t
  sigma_i = STD(High_i - Low_i) / Close_i
  rho_i   = |Close_i - Open_i| / (High_i - Low_i)
  VP-MACD = EMA12(adj) - EMA26(adj);  Signal = EMA9(VP-MACD)
  long when VP-MACD > delta * Signal, short when VP-MACD < delta * Signal,
  fill at the next day's open, exit at the next open after the flip.

Missing rules, flagged rather than invented
--------------------------------------------
OVR: the lookback n for mean_n and sd_n is never stated. Tested at 10, 20 and 30
     and all three are reported. k = 2 is stated.
     The paper's authors state the simulation "does not incorporate transaction
     costs" - this test charges them.
VPM: the rolling window n for adj_t is never stated; used 20. The paper tunes
     delta per index over an 11-value grid on a 2018-2022 training sample, which
     exceeds our 3-cell parameter discipline; delta is fixed at 0.90, the
     midpoint of the published range, with 0.86 and 0.94 as the sensitivity.

R unit, because none of these papers has a stop
-----------------------------------------------
MIM and OVR hold to a fixed clock and have no stop loss, so R is undefined from
the rules alone. A prop account cannot size a trade without one. Risk is
therefore ATR(14) of the daily bar, read from completed days only. That is a
sizing convention, stated once, applied identically to all three papers, not a
strategy modification. Every result is also reported in basis points of price so
the edge can be judged independently of the convention.

Causality
---------
A decision taken on a bar's close fills at the next bar's open, or at the
decision price if the rule itself names that price. Every rolling statistic uses
shifted, completed data only. Spread is charged once per round turn, taken from
the entry bar's own spread column.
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

START = pd.Timestamp("2022-01-01", tz="UTC")
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

POINT = {"XAUUSD": 0.01, "EURUSD": 0.00001, "USDJPY": 0.001}
SYMS = ("XAUUSD", "EURUSD", "USDJPY")

# OVR overreaction timings, broker/server hours, from the paper's Tables 1 and 2.
OVR_TIMING = {
    "EURUSD": {"pos": 19 * 60, "neg": 17 * 60},
    "USDJPY": {"pos": 16 * 60, "neg": 17 * 60},
    "XAUUSD": {"pos": 19 * 60, "neg": 17 * 60},   # not in the paper; EURUSD values
}
OVR_EUROPE = 9 * 60       # "start of the day till the beginning of the European session"

TOL = 5          # a target minute may be up to 5 bars stale before the day is dropped
ATR_N = 14

PROP = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}
PROP_RISKS = (0.0075, 0.010, 0.0125)
SIMS = 10_000
SEED = 20261126


# ── data ────────────────────────────────────────────────────────────────────

def load_m1(sym: str) -> pd.DataFrame:
    d = pd.read_csv(FILES / f"brk_{sym}_M1V.csv", header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread_pts"])
    # The terminal writes server time and the broker observes Europe/Athens DST.
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d = d[d["time"] >= START].reset_index(drop=True)
    d["spread"] = d["spread_pts"].astype(float) * POINT[sym]
    d["vol"] = d["vol"].astype(float).clip(lower=0.0)
    return d[["time", "open", "high", "low", "close", "vol", "spread"]]


def snap(df: pd.DataFrame, tz: str, minutes) -> dict:
    """Per-local-day values at requested local minutes.

    minutes: an int minute-of-day, or -1 for the day's last bar, -2 for the first.
    Returns {minute: DataFrame(index=local day, columns=open/high/low/close/
    vol/spread/time)}, NaN where the bar is missing or more than TOL bars stale.
    """
    t = df["time"].dt.tz_convert(tz)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    day = t.dt.normalize().dt.tz_localize(None)
    # pandas 3 keeps whatever datetime unit it likes; force ns before viewing.
    day_i = day.to_numpy().astype("datetime64[ns]").view("i8")

    uniq, starts = np.unique(day_i, return_index=True)
    starts = np.append(starts, len(mod))

    cols = ["open", "high", "low", "close", "vol", "spread"]
    src = {c: df[c].to_numpy(float) for c in cols}
    src["epoch"] = (df["time"].dt.tz_convert("UTC").dt.tz_localize(None)
                    .to_numpy().astype("datetime64[s]").astype("int64"))

    idx = pd.to_datetime(uniq)          # naive local midnight, matches day above
    out = {}
    for m in minutes:
        frames = {c: np.full(len(uniq), np.nan) for c in cols}
        tcol = np.full(len(uniq), np.nan)
        for k in range(len(uniq)):
            s, e = starts[k], starts[k + 1]
            if e <= s:
                continue
            if m == -1:
                j = e - 1
            elif m == -2:
                j = s
            else:
                j = s + np.searchsorted(mod[s:e], m, side="right") - 1
                if j < s or mod[j] < m - TOL:
                    continue
            for c in cols:
                frames[c][k] = src[c][j]
            tcol[k] = src["epoch"][j]
        frame = pd.DataFrame(frames, index=idx)
        # Assign the timestamp column after construction: a DatetimeIndex placed
        # inside the dict is treated as an index and silently misaligns.
        frame["time"] = pd.to_datetime(tcol, unit="s", utc=True).tz_convert(tz)
        out[m] = frame
    return out


def daily_bars(df: pd.DataFrame, tz: str, roll_hour: int = 0) -> pd.DataFrame:
    """Daily OHLCV plus ATR(14) built from completed days only.

    roll_hour 0 groups by calendar local day, which is what the strategies that
    index on a calendar day need. The ATR is shifted so that a trade taken on
    day D can only ever see bars through D-1.
    """
    t = df["time"].dt.tz_convert(tz)
    if roll_hour:
        t = t - pd.Timedelta(hours=roll_hour)
    day = t.dt.normalize().dt.tz_localize(None).to_numpy()

    g = df.groupby(day)
    out = pd.DataFrame({
        "open": g["open"].first(),
        "high": g["high"].max(),
        "low": g["low"].min(),
        "close": g["close"].last(),
        "vol": g["vol"].sum(),
    })
    prev_close = out["close"].shift(1)
    tr = pd.concat([
        out["high"] - out["low"],
        (out["high"] - prev_close).abs(),
        (out["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    out["atr"] = tr.shift(1).rolling(ATR_N, min_periods=ATR_N).mean()
    return out


# ── statistics ──────────────────────────────────────────────────────────────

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


def summarise(tr: pd.DataFrame, label: str, corr_s2: float = np.nan) -> dict:
    if tr is None or tr.empty:
        return {"label": label, "n": 0, "corr": corr_s2}
    is_ = tr[tr["date"] <= IS_END]["r"]
    oos = tr[tr["date"] >= OOS_START]["r"]
    span = max((tr["date"].max() - tr["date"].min()).days / 365.25, 1e-9)
    return {
        "label": label, "n": len(tr), "per_yr": len(tr) / span,
        "meanR": tr["r"].mean(), "t": tstat(tr["r"]),
        "win": (tr["r"] > 0).mean(), "drag": tr["drag"].median(),
        "bp": tr["bp"].mean(),
        "IS_n": len(is_), "IS_mean": is_.mean() if len(is_) else np.nan,
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
        "corr": corr_s2,
    }


# ── prop engine (day blocks, identical to 152) ──────────────────────────────

def day_blocks(df: pd.DataFrame):
    cal = pd.date_range(df["date"].min().normalize(), df["date"].max().normalize(), freq="B")
    grouped = df.groupby(df["date"].dt.normalize())["r"].apply(np.asarray)
    blocks = [grouped.get(d, np.empty(0, float)) for d in cal]
    allr = df["r"].to_numpy(float)
    allr = allr[np.isfinite(allr)]
    info = {"n": len(df), "weekdays": len(cal),
            "active": int(sum(1 for b in blocks if len(b))),
            "per_day": len(df) / len(cal), "mean": float(allr.mean()),
            "win": float((allr > 0).mean()), "sd": float(allr.std(ddof=1)),
            "worst": float(allr.min())}
    k = max(len(b) for b in blocks)
    mat = np.full((len(blocks), k), np.nan)
    for i, b in enumerate(blocks):
        if len(b):
            mat[i, :len(b)] = b
    return mat, info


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
            if st["pass"].any() else float("nan")}


# ── MIM: ssrn-2440866 ───────────────────────────────────────────────────────

def mim(sym: str, m1: pd.DataFrame, daily: pd.DataFrame) -> list:
    s = snap(m1, ET, [600, 690, 720, 930, 960])
    px = pd.DataFrame({
        "p1000": s[600]["close"],
        "p1130": s[690]["close"],
        "p1200": s[720]["close"],
        "entry": s[930]["open"],
        "exit": s[960]["close"],
        "spread": s[930]["spread"],
        "t_in": s[930]["time"],
        "t_out": s[960]["time"],
    })
    # p0 is the previous trading day's 16:00 close.
    px["prev_close"] = s[960]["close"].shift(1)
    px["atr"] = daily["atr"].reindex(px.index)

    px = px.dropna(subset=["p1000", "prev_close", "entry", "exit", "spread", "atr"])
    px = px[px["atr"] > 0]
    if px.empty:
        return []
    px["r1"] = px["p1000"] / px["prev_close"] - 1.0
    px["r12"] = px["p1200"] / px["p1130"] - 1.0

    s1 = np.sign(px["r1"].to_numpy())
    agree = (np.sign(px["r1"]) == np.sign(px["r12"])).to_numpy()
    r12_ok = px["r12"].notna().to_numpy()

    out = []
    for label, sig in (("MIM r1", s1),
                       ("MIM r1&r12", np.where(agree & r12_ok, s1, 0.0))):
        keep = np.isfinite(sig) & (sig != 0)
        if not keep.any():
            continue
        sub = px.iloc[np.flatnonzero(keep)]
        side = sig[keep]
        gross = (sub["exit"].to_numpy() - sub["entry"].to_numpy()) * side
        cost = sub["spread"].to_numpy()
        out.append((f"{sym} | {label}", pd.DataFrame({
            "date": sub.index.to_numpy(),
            "entry_time": sub["t_in"].to_numpy(),
            "exit_time": sub["t_out"].to_numpy(),
            "side": side,
            "r": (gross - cost) / sub["atr"].to_numpy(),
            "bp": (gross - cost) / sub["entry"].to_numpy() * 1e4,
            "drag": cost / sub["atr"].to_numpy(),
        })))
    return out


# ── OVR: ssrn-3362142 ───────────────────────────────────────────────────────

def ovr(sym: str, m1: pd.DataFrame, daily: pd.DataFrame) -> list:
    timing = OVR_TIMING[sym]
    s = snap(m1, SERV, [-2, -1, timing["pos"], timing["neg"], OVR_EUROPE])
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
        "europe": s[OVR_EUROPE]["close"],
        "t_close": s[-1]["time"],
    })
    px["atr"] = daily["atr"].reindex(px.index)
    px = px[px["atr"] > 0]

    # Running return at each sign's own timing hour, measured from the day open.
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

            # Strategy 1: in the direction of the overreaction, out at day end.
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
                        "entry_time": sub[tcol].to_numpy(),
                        "exit_time": sub["t_close"].to_numpy(),
                        "side": side,
                        "r": (gross - cost) / sub["atr"].to_numpy(),
                        "bp": (gross - cost) / ent * 1e4,
                        "drag": cost / sub["atr"].to_numpy(),
                    })))

            # Strategy 2: against the overreaction, next day open to Europe open.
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
                        "entry_time": sub.index.to_numpy(),
                        "exit_time": sub.index.to_numpy(),
                        "side": -side,
                        "r": (gross - cost) / sub["atr"].to_numpy(),
                        "bp": (gross - cost) / ent * 1e4,
                        "drag": cost / sub["atr"].to_numpy(),
                    })))
    return out


# ── VPM: ssrn-7545710 ───────────────────────────────────────────────────────

def ema(x: pd.Series, span: int) -> pd.Series:
    return x.ewm(span=span, adjust=False, min_periods=span).mean()


def vpm(sym: str, daily: pd.DataFrame) -> list:
    d = daily.dropna(subset=["open", "high", "low", "close", "vol"]).copy()
    d = d[d["vol"] > 0]
    if len(d) < 90:
        return []

    rng_ = (d["high"] - d["low"]).replace(0.0, np.nan)
    n = 20                      # the paper never states this window; flagged
    sig_i = rng_.rolling(n, min_periods=n).std(ddof=0) / d["close"]
    rho_i = (d["close"] - d["open"]).abs() / rng_

    w = d["vol"] * sig_i * rho_i
    adj = ((d["close"] * w).rolling(n, min_periods=n).sum()
           / d["vol"].rolling(n, min_periods=n).sum()).astype(float)

    macd = ema(adj, 12) - ema(adj, 26)
    signal = ema(macd, 9)
    nxt_open = d["open"].shift(-1)

    out = []
    for delta in (0.86, 0.90, 0.94):
        long_ = macd > delta * signal
        short_ = macd < delta * signal
        raw = pd.Series(np.where(long_, 1.0, np.where(short_, -1.0, 0.0)), index=d.index)
        raw = raw.where(macd.notna() & signal.notna())
        state = raw.ffill()
        change = state.ne(state.shift(1)) & state.notna()
        flips = np.flatnonzero(change.to_numpy())

        rows = []
        for i, loc in enumerate(flips):
            side = state.iloc[loc]
            if not np.isfinite(side) or side == 0:
                continue
            nxt = flips[i + 1] if i + 1 < len(flips) else None
            if nxt is None:
                continue
            ent = nxt_open.iloc[loc]
            ext = nxt_open.iloc[nxt]
            if not (np.isfinite(ent) and np.isfinite(ext)):
                continue
            rows.append({
                "date": d.index[loc],
                "entry_time": d.index[loc],
                "exit_time": d.index[nxt],
                "side": side,
                "gross": (ext - ent) * side,
                "entry": ent,
                "atr": d["atr"].iloc[loc],
            })
        if not rows:
            continue
        tr = pd.DataFrame(rows).dropna(subset=["atr"])
        if tr.empty:
            continue
        out.append((f"{sym} | VPM d={delta:.2f}", tr))
    return out


# ── main ────────────────────────────────────────────────────────────────────

def s2_daily() -> pd.Series:
    p = HERE / "walk_forward_oos_trades.csv"
    if not p.exists():
        return pd.Series(dtype=float)
    d = pd.read_csv(p, parse_dates=["entry_time"])
    return d.assign(x=d["r135"]).groupby(d["entry_time"].dt.normalize())["x"].sum()


def corr_to_s2(tr: pd.DataFrame, s2: pd.Series) -> float:
    if tr is None or tr.empty or s2.empty:
        return float("nan")
    a = tr.groupby(tr["date"].dt.normalize())["r"].sum()
    j = pd.concat([a.rename("a"), s2.rename("b")], axis=1, sort=True).dropna()
    return float(j["a"].corr(j["b"])) if len(j) >= 30 else float("nan")


def main() -> None:
    s2 = s2_daily()
    cells = []
    med = {}

    for sym in SYMS:
        m1 = load_m1(sym)
        med[sym] = float(m1["spread"].median())
        print(f"{sym:<8} {len(m1):>9,} M1 bars  {m1['time'].min().date()} -> "
              f"{m1['time'].max().date()}  median spread {med[sym]:.5f}", flush=True)

        d_et = daily_bars(m1, ET, 0)       # calendar ET day, for MIM and its ATR
        d_sv = daily_bars(m1, SERV, 0)     # calendar server day, for OVR and its ATR
        d_sess = daily_bars(m1, ET, 17)    # session day, for VPM's own series

        for label, tr in mim(sym, m1, d_et):
            cells.append((label, tr, "MIM"))
        for label, tr in ovr(sym, m1, d_sv):
            cells.append((label, tr, "OVR"))
        for label, tr in vpm(sym, d_sess):
            cells.append((label, tr, "VPM"))
        del m1, d_et, d_sv, d_sess

    # VPM daily bars carry no intraday spread; charge the symbol's median M1 spread.
    priced = []
    for label, tr, fam in cells:
        if fam == "VPM" and tr is not None and not tr.empty:
            c = med[label.split(" | ")[0]]
            tr = tr.assign(r=(tr["gross"] - c) / tr["atr"],
                           bp=(tr["gross"] - c) / tr["entry"] * 1e4,
                           drag=c / tr["atr"])
        priced.append((label, tr, fam))
    cells = priced

    rows = [(fam, summarise(tr, label, corr_to_s2(tr, s2))) for label, tr, fam in cells]

    for fam, title in (("MIM", "ssrn-2440866  Market Intraday Momentum  (Gao/Han/Li/Zhou)"),
                       ("OVR", "ssrn-3362142  Price Overreactions in the Forex  (Caporale/Plastun)"),
                       ("VPM", "ssrn-7545710  Volume-Price-Adjusted MACD  (Wang et al.)")):
        print()
        print("=" * 126)
        print(title)
        print("=" * 126)
        print(f"{'cell':<32}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
              f"{'drag':>7}{'bp':>8}{'corr':>7}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
        print("-" * 126)
        for f, s in rows:
            if f != fam:
                continue
            if s["n"] == 0:
                print(f"{s['label']:<32}{'0':>6}   NO TRADES")
                continue
            print(f"{s['label']:<32}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
                  f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
                  f"{s['bp']:>8.2f}{s['corr']:>7.2f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
                  f"{s['OOS_t']:>7.2f}   {gate(s)}")

    print()
    print("=" * 126)
    print("PROP ARITHMETIC — cells with full-sample mean R > 0 and t >= 1.5")
    print("=" * 126)
    any_ = False
    for label, tr, fam in cells:
        s = summarise(tr, label)
        if s["n"] < 100 or not (s["meanR"] > 0 and s["t"] >= 1.5):
            continue
        any_ = True
        mat, info = day_blocks(tr)
        print(f"\n{label}   n {s['n']:,}  mean {s['meanR']:+.3f}R  t {s['t']:.2f}  "
              f"trades/day {info['per_day']:.2f}")
        for rn, rules in PROP.items():
            for risk in PROP_RISKS:
                r = prop_row(mat, rules, risk)
                print(f"  {rn:<10}{risk*100:5.2f}%  pass {r['pass']:6.2f} ±{r['se']:4.2f}  "
                      f"failDD {r['fail_max']:5.2f}  failDay {r['fail_daily']:5.2f}  "
                      f"timeout {r['timeout']:5.2f}  med {r['days']:3.0f}d  "
                      f"E[bal] ${r['e_bal']:.0f}")
    if not any_:
        print("\nnothing cleared mean R > 0 and t >= 1.5; no prop run warranted")

    allt = []
    for label, tr, fam in cells:
        if tr is None or tr.empty:
            continue
        t = tr.copy()
        t["label"] = label
        t["family"] = fam
        allt.append(t)
    if allt:
        pd.concat(allt).to_csv(HERE / "159_paper_trades.csv", index=False)
        print("\nper-trade tape -> 159_paper_trades.csv")


if __name__ == "__main__":
    main()
