"""ssrn-1259661 — Low Frequency Momentum (HP filter), Harris, Stoja & Yilmaz.

"Low Frequency Momentum Trading with Exchange Rates", SSRN 1259661.

The paper's claim
-----------------
Decompose the log spot rate into a low-frequency regular component and a
high-frequency irregular one. The irregular part is noise; the regular part is
where momentum lives. Smoothing the series first removes the noise, so an
MA(1,2) rule applied to the smoothed series is a cleaner trend signal than the
same rule applied to the raw rate.

Published rules, as written
---------------------------
  universe      G10 ex-USD against USD: EUR JPY GBP CHF SEK NOK AUD CAD NZD,
                plus an equally weighted portfolio of them
  frequency     monthly
  smoother      Hodrick-Prescott, lambda = 100 * frequency^2 = 14,400 monthly
  estimation    recursive. Initial window June 1986 - May 1993. The window is
                rolled forward one month at a time; the trend is re-estimated on
                data up to and including the current month.
  signal        MA(1,2) on the estimated trend: buy when trend_t > trend_{t-1},
                sell when trend_t < trend_{t-1}
  returns       position held one month; the paper includes the carry component
  costs         the paper ignores them ("negligible for monthly FX strategies")

What this test can and cannot do
--------------------------------
DATA WINDOW. The paper evaluates 1993-2008. This broker's D1 history begins in
2010 for EURUSD and 2005 for GBPUSD, so the entire evaluation here falls outside
the authors' sample. That is a cleaner test than an in-sample one, but it means
these numbers cannot be compared with the paper's table.

SEK AND NOK ARE NOT TRADABLE HERE. The broker lists 26 FX pairs and neither is
among them. Seven of the nine currencies are tested; the two missing ones are
named rather than substituted.

CARRY IS DROPPED. The paper explicitly includes the interest earned on the held
currency, which for a monthly FX strategy is a large part of the return, and
especially so for a strategy that is short the funding currency half the time.
No money-market series is available in this terminal. Carry is therefore absent
from every number below, and the results understate the paper's rule.

COSTS ARE CHARGED ANYWAY. The paper says costs are negligible. That is true for
institutional monthly FX and false for a retail prop account. The broker's own
median D1 spread is charged once per position change, so the cost is visible
rather than assumed away.

FREQUENCY. A monthly MA(1,2) on a smoothed trend flips a few times a year. The
screening gate for this series asks for at least eight trades per pair per year.
A monthly rule cannot reach that, so this strategy fails that gate by
construction and is reported for completeness rather than as a candidate.

R unit
------
No stop loss, so R is undefined from the rules. R = the month's net log return
divided by ATR(14) of monthly log price changes, built from completed months
only. Same convention as every other paper in this series.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import solve_banded

HERE = Path(__file__).resolve().parent
FILES = Path(
    r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal"
    r"\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Files"
)
SERV = "Europe/Athens"

IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

# XXXUSD quote orientation, same convention as the cointegration test.
# point = the broker's point size, needed because the D1 spread column is in
# points and the raw value is meaningless without it.
CURRENCIES = {
    "EUR": ("EURUSD", False, 0.00001),
    "GBP": ("GBPUSD", False, 0.00001),
    "JPY": ("USDJPY", True, 0.001),
    "CHF": ("USDCHF", True, 0.00001),
    "CAD": ("USDCAD", True, 0.00001),
    "AUD": ("AUDUSD", False, 0.00001),
    "NZD": ("NZDUSD", False, 0.00001),
}
MISSING = ("SEK", "NOK")          # not listed by this broker

# The paper reserves June 1986 - May 1993 for initial estimation. Starting here
# rather than at the earliest available bar keeps the regimes comparable and
# drops the pre-1986 data, where quoted spreads are not comparable anyway.
START = pd.Timestamp("1986-06-01")

LAMBDA = 100.0 * 12.0 ** 2        # 14,400, the paper's monthly default
INIT_MONTHS = 60                  # recursive estimation needs a start window
ATR_N = 14
SPREAD_BP = 1.0                   # fallback if a bar's spread is unusable

PROP = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}
PROP_RISKS = (0.0075, 0.010, 0.0125)
SIMS = 10_000
SEED = 20261201


# ── data ────────────────────────────────────────────────────────────────────

def load_monthly(sym: str, invert: bool, point: float) -> pd.DataFrame:
    """Month-end close in XXXUSD orientation, plus that day's spread in price."""
    d = pd.read_csv(FILES / f"brk_{sym}_D1.csv", header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread"])
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d["date"] = d["time"].dt.tz_localize(None).dt.normalize()
    d = d.set_index("date")
    d = d[d.index >= START]
    px = d["close"].astype(float)
    # Spread arrives in points. Convert to price before any inversion, because
    # the point size is defined on the quoted side, not on the inverted one.
    sp = d["spread"].astype(float) * point
    if invert:
        px = 1.0 / px
        sp = sp * px ** 2          # d(1/p) = -dp/p^2, so the width scales
    m = px.resample("ME").last()
    s = sp.resample("ME").last()
    out = pd.DataFrame({"px": m, "spread": s})
    out["spread"] = out["spread"].replace(0.0, np.nan)
    out["spread"] = out["spread"].fillna(out["spread"].median())
    return out.dropna(subset=["px"])


# ── Hodrick-Prescott, banded ────────────────────────────────────────────────

def hp_trend(y: np.ndarray, lam: float = LAMBDA) -> np.ndarray:
    """Solve (I + lam*D'D) tau = y for the HP trend.

    D is the (n-2) x n second-difference operator, so D'D is pentadiagonal with
    a fixed pattern: main [1,5,6,...,6,5,1], first off [-2,-4,...,-4,-2],
    second off all ones. Solving it banded is linear in n, which matters because
    the paper re-estimates the trend once per month on a growing window.
    """
    y = np.asarray(y, float)
    n = len(y)
    if n < 3:
        return y.copy()

    diag = np.full(n, 6.0)
    diag[0] = diag[-1] = 1.0
    diag[1] = diag[-2] = 5.0
    off1 = np.full(n - 1, -4.0)
    off1[0] = off1[-1] = -2.0
    off2 = np.ones(n - 2)

    ab = np.zeros((5, n))
    ab[0, 2:] = lam * off2
    ab[1, 1:] = lam * off1
    ab[2, :] = 1.0 + lam * diag
    ab[3, :-1] = lam * off1
    ab[4, :-2] = lam * off2
    return solve_banded((2, 2), ab, y)


def recursive_signals(logpx: pd.Series) -> pd.Series:
    """Trend at t versus trend at t-1, each fitted on data through t.

    Returns +1 (buy), -1 (sell), or NaN where the window is too short.
    """
    y = logpx.to_numpy(float)
    out = np.full(len(y), np.nan)
    for t in range(INIT_MONTHS, len(y)):
        tau = hp_trend(y[:t + 1])
        out[t] = 1.0 if tau[-1] > tau[-2] else -1.0
    return pd.Series(out, index=logpx.index)


# ── backtest ────────────────────────────────────────────────────────────────

def run_one(name: str, logpx: pd.Series, rel_spread: pd.Series,
            atr: pd.Series) -> pd.DataFrame:
    """Hold the signal for one month; charge one spread per position change.

    rel_spread is dimensionless (price spread / price), so the cost is in the
    same units for every currency regardless of quote scale.
    """
    sig = recursive_signals(logpx)
    r = logpx.diff().shift(-1)          # return realised over the next month
    pos = sig
    flip = pos.diff().abs().fillna(pos.abs())
    cost = rel_spread.reindex(logpx.index) * 1e4    # bp of notional
    cost = cost.fillna(cost.median()).clip(lower=SPREAD_BP)

    df = pd.DataFrame({
        "pos": pos, "ret": r, "flip": flip,
        "cost_bp": cost * flip,
        "atr": atr,
    }).dropna(subset=["pos", "ret", "atr"])
    df = df[df["atr"] > 0]
    df["gross_bp"] = df["pos"] * df["ret"] * 1e4
    df["bp"] = df["gross_bp"] - df["cost_bp"]
    df["r"] = df["bp"] / (df["atr"] * 1e4)
    # Drag is only meaningful on months where a position was actually changed;
    # leaving the zeros in would make the median drag look like nothing.
    df["drag"] = np.where(df["flip"] > 0,
                          df["cost_bp"] / (df["atr"] * 1e4), np.nan)
    df["date"] = df.index
    df["pair"] = name
    return df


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
        "IS_n": len(is_), "IS_mean": is_.mean() if len(is_) else np.nan,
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


# ── main ────────────────────────────────────────────────────────────────────

def main() -> None:
    series, relspread = {}, {}
    for ccy, (sym, inv, point) in CURRENCIES.items():
        d = load_monthly(sym, inv, point)
        series[ccy] = np.log(d["px"])
        # Relative spread, so currencies on wildly different quote scales are
        # comparable and the equally weighted portfolio averages the right thing.
        relspread[ccy] = (d["spread"] / d["px"]).clip(lower=1e-6)
        print(f"{ccy}  {sym:<7} {len(d):>4} months  "
              f"{d.index.min().date()} -> {d.index.max().date()}  "
              f"median spread {relspread[ccy].median() * 1e4:.2f} bp", flush=True)

    ewp = pd.DataFrame(series).dropna()
    series["EWP"] = ewp.mean(axis=1)
    relspread["EWP"] = pd.DataFrame(relspread).dropna().mean(axis=1).reindex(ewp.index)

    print()
    print(f"equally weighted portfolio: {len(ewp)} common months, "
          f"{ewp.index.min().date()} -> {ewp.index.max().date()}")
    print(f"not tested: {', '.join(MISSING)} — not listed by this broker")

    cells = {}
    for name, logpx in series.items():
        atr = logpx.diff().abs().shift(1).rolling(ATR_N, min_periods=ATR_N).mean()
        tr = run_one(name, logpx, relspread[name], atr)
        if not tr.empty:
            cells[name] = tr
        print(f"  {name:<4} {len(tr):>4} monthly observations", flush=True)

    print()
    print("=" * 118)
    print("ssrn-1259661  Low Frequency Momentum — HP filter lambda 14,400, MA(1,2) on the trend")
    print("Recursive monthly re-estimation. No carry (no rate series available). Spread charged.")
    print("=" * 118)
    print(f"{'ccy':<6}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}{'drag':>7}"
          f"{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 118)
    rows = []
    for name, tr in cells.items():
        s = summarise(tr, name)
        rows.append((name, s, tr))
        print(f"{name:<6}{s['n']:>6}{s['per_yr']:>6.1f}{s['meanR']:>8.3f}{s['t']:>7.2f}"
              f"{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%{s['bp']:>8.2f}"
              f"{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}   {gate(s)}")

    # Pooled across all seven currencies, which is how a G10 basket would run.
    print()
    print("=" * 118)
    print("POOLED across the seven available currencies")
    print("=" * 118)
    pool = pd.concat([tr for _, _, tr in rows], ignore_index=True)
    ps = summarise(pool, "pooled")
    print(f"{'pooled':<6}{ps['n']:>6}{ps['per_yr']:>6.1f}{ps['meanR']:>8.3f}{ps['t']:>7.2f}"
          f"{ps['win']*100:>6.1f}%{ps['drag']*100:>6.1f}%{ps['bp']:>8.2f}"
          f"{ps['OOS_n']:>7}{ps['OOS_mean']:>8.3f}{ps['OOS_t']:>7.2f}   {gate(ps)}")
    by_year = pool.groupby(pool["date"].dt.year)["r"].agg(["mean", "count"])
    print("\n  year-by-year mean R:")
    for yr, row in by_year.iterrows():
        print(f"    {yr}  {row['mean']:+.3f}R  n={int(row['count']):>3}")

    print()
    print("=" * 118)
    print("PROP ARITHMETIC — pooled")
    print("=" * 118)
    mat, info = day_blocks(pool)
    print(f"pooled   n {ps['n']:,}  mean {ps['meanR']:+.3f}R  t {ps['t']:.2f}  "
          f"trades/day {info['per_day']:.3f}")
    for rn, rules in PROP.items():
        for risk in PROP_RISKS:
            r = prop_row(mat, rules, risk)
            print(f"  {rn:<10}{risk*100:5.2f}%  pass {r['pass']:6.2f} ±{r['se']:4.2f}  "
                  f"failDD {r['fail_max']:5.2f}  failDay {r['fail_daily']:5.2f}  "
                  f"timeout {r['timeout']:5.2f}  med {r['days']:3.0f}d  "
                  f"E[bal] ${r['e_bal']:.0f}")

    out = pool.copy()
    out["cell"] = "pooled"
    for name, tr in cells.items():
        x = tr.copy()
        x["cell"] = name
        out = pd.concat([out, x], ignore_index=True)
    out.to_csv(HERE / "166_hp_trades.csv", index=False)
    print("\nper-trade tape -> 166_hp_trades.csv")


if __name__ == "__main__":
    main()
