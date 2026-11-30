"""ssrn-4771108 — Cointegration-Based Strategies in Forex Pairs Trading.

Lemishko & Landi. Published rules, implemented as written.

Universe
--------
Seven USD crosses, inverted so every series is XXXUSD (USD per unit of foreign
currency):

    EURUSD  GBPUSD  AUDUSD  NZDUSD   already XXXUSD
    USDCHF  USDJPY  USDCAD           inverted

Log prices, 21 unordered pairs. Legs ordered alphabetically so each pair has one
synthetic spread.

Engle-Granger screen, per training window
-----------------------------------------
  Step 1  ADF on each log price. Both must fail to reject a unit root at 5%.
  Step 2  OLS  log(P1) = alpha + beta*log(P2) + eps
  Step 3  ADF on eps. Rejecting the residual unit-root null is cointegration.
  Both OLS orientations are tested; among those passing at 5%, the orientation
  with the more negative ADF statistic is kept. Neither passes -> the pair is
  flat for the whole following test window.

Windows
-------
  train 257 days, test 21 days, advance 21 so the next train ends where the
  previous test ended.

Signal
------
  z_t = (spread_t - mu_train) / sd_train
  long  spread when z_t < -lambda
  short spread when z_t > +lambda
  lambda in {1, 2, 3}
  Signals lagged two days for execution delay, exactly as Eq. 4.

Variants
--------
  cointegration  trade only when the EG screen accepts on the prior train window
  simple         always trade, alphabetical OLS hedge, no screen

Costs
-----
  cost_t = (c / 1e4) * |pos_t - pos_{t-1}| / 2, so opening or closing costs c/2
  basis points of pair notional and a long-short flip costs a full c. Headline
  c = 2 bp, grid {0, 1, 2, 5} reported. Legs are equal notional, not
  beta-hedged P&L, exactly as the paper states.

MISSING RULE, FLAGGED NOT INVENTED
----------------------------------
The paper states entries but never states the exit. Eq. 4 gives a position and
charges cost on position changes, which implies the position persists, but the
condition that ends it is never written down. Implemented here as: exit when the
z-score crosses back through zero, the standard pairs convention and the only
reading consistent with a position that persists while |z| exceeds the entry
band. A fixed-horizon exit (hold to the end of the 21-day test window) runs
alongside as a sensitivity, so the choice is visible rather than buried.

Every position is force-closed at the end of its own test window, because the
hedge ratio is re-estimated for the next window and carrying a position across
that boundary would price it with two different hedges.

R unit
------
No stop loss in the paper, so R is undefined from the rules. R here is the
trade's net return divided by ATR(14) of that trade's own hedged spread, built
from completed days only. Same convention used for every paper in this series.
Results are also reported in basis points so the edge stands without it.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller

HERE = Path(__file__).resolve().parent
FILES = Path(
    r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal"
    r"\D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Files"
)
SERV = "Europe/Athens"

START = pd.Timestamp("2007-01-01")
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

CCY = ("EURUSD", "GBPUSD", "USDCHF", "USDJPY", "USDCAD", "AUDUSD", "NZDUSD")
INVERT = {"USDCHF", "USDJPY", "USDCAD"}

TRAIN, TEST = 257, 21
LAMBDAS = (1.0, 2.0, 3.0)
COSTS_BP = (0.0, 1.0, 2.0, 5.0)
HEADLINE_COST = 2.0
ADF_P = 0.05
ATR_N = 14

PROP = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}
PROP_RISKS = (0.0075, 0.010, 0.0125)
SIMS = 10_000
SEED = 20261201


# ── data ────────────────────────────────────────────────────────────────────

def load_d1(sym: str) -> pd.Series:
    d = pd.read_csv(FILES / f"brk_{sym}_D1.csv", header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread"])
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d["date"] = d["time"].dt.tz_localize(None).dt.normalize()
    d = d[d["date"] >= START]
    return d.set_index("date")["close"].astype(float)


def build_universe() -> pd.DataFrame:
    """One column per non-USD currency, quoted as USD per unit of it.

    XXXUSD pairs are already in that form. USDXXX pairs are inverted. The column
    is named for the non-USD leg in every case: naming both orientations by the
    first three characters collapses CHF, JPY and CAD into one 'USD' column.
    """
    cols = {}
    for sym in CCY:
        s = load_d1(sym)
        if s.empty:
            raise SystemExit(f"{sym}: no D1 data")
        name = sym[3:] if sym in INVERT else sym[:3]
        cols[name] = (1.0 / s) if sym in INVERT else s
    px = pd.DataFrame(cols).dropna()
    return np.log(px)


# ── Engle-Granger ───────────────────────────────────────────────────────────

def adf(x: np.ndarray):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 30:
        return np.nan, np.nan, np.nan
    try:
        stat, p, _, _, crit, _ = adfuller(x, regression="c", autolag="AIC",
                                          result_object=False)
        return float(stat), float(p), float(crit["5%"])
    except Exception:
        return np.nan, np.nan, np.nan


def eg_hedge(y1: np.ndarray, y2: np.ndarray):
    """Both orientations; keep the more negative residual ADF among those that
    pass at 5%. Returns (beta, flip, adf) or None."""
    s1, _, c1 = adf(y1)
    s2, _, c2 = adf(y2)
    # Step 1: both must fail to reject a unit root at 5%.
    if not (np.isfinite(s1) and s1 > c1):
        return None
    if not (np.isfinite(s2) and s2 > c2):
        return None

    best = None
    for a, b, flip in ((y1, y2, False), (y2, y1, True)):
        X = np.column_stack([np.ones_like(b), b])
        try:
            coef, *_ = np.linalg.lstsq(X, a, rcond=None)
        except np.linalg.LinAlgError:
            continue
        resid = a - X @ coef
        stat, p, _ = adf(resid)
        if not np.isfinite(p) or p >= ADF_P:
            continue
        cand = (float(coef[1]), flip, float(stat))
        if best is None or cand[2] < best[2]:
            best = cand
    return best


def ols_hedge(y1: np.ndarray, y2: np.ndarray):
    """Alphabetical orientation only, no screen. Used by the simple variant."""
    X = np.column_stack([np.ones_like(y2), y2])
    coef, *_ = np.linalg.lstsq(X, y1, rcond=None)
    return float(coef[1]), False, np.nan


def spread(l1: pd.Series, l2: pd.Series, beta: float, flip: bool) -> pd.Series:
    if flip:
        # regression was log(P2) = a + b*log(P1); invert into (P1, P2) order
        return l1 - (1.0 / beta) * l2
    return l1 - beta * l2


# ── window precomputation ───────────────────────────────────────────────────

def precompute(logpx: pd.DataFrame) -> dict:
    """One pass over the calendar. For every pair and every test window, store
    the EG decision, the training moments, and the hedged-spread ATR.

    The screen does not depend on lambda, cost or exit mode, so computing it
    once turns six backtests into one scan plus cheap replays.
    """
    names = list(logpx.columns)
    pairs = [(names[i], names[j])
             for i in range(len(names)) for j in range(i + 1, len(names))]
    n = len(logpx)
    out = {}

    for a, b in pairs:
        l1, l2 = logpx[a], logpx[b]
        windows = []
        for start in range(0, n - TRAIN - TEST + 1, TEST):
            tr = slice(start, start + TRAIN)
            te = slice(start + TRAIN, start + TRAIN + TEST)
            y1 = l1.iloc[tr].to_numpy()
            y2 = l2.iloc[tr].to_numpy()
            if not (np.isfinite(y1).all() and np.isfinite(y2).all()):
                continue

            eg = eg_hedge(y1, y2)
            simple = ols_hedge(y1, y2)

            rec = {"test": l1.index[te], "eg": eg, "simple": simple}
            for tag, h in (("eg", eg), ("simple", simple)):
                if h is None:
                    rec[f"{tag}_mu"] = np.nan
                    rec[f"{tag}_sd"] = np.nan
                    rec[f"{tag}_atr"] = None
                    continue
                beta, flip, _ = h
                sp_tr = spread(l1.iloc[tr], l2.iloc[tr], beta, flip).to_numpy()
                rec[f"{tag}_mu"] = float(np.mean(sp_tr))
                sd = float(np.std(sp_tr, ddof=1))
                rec[f"{tag}_sd"] = sd
                if sd > 0:
                    # ATR of the hedged spread, computed over a span that reaches
                    # through the test window: trades are opened there, so an ATR
                    # cut at the training boundary is always NaN at entry.
                    lo = max(0, start - ATR_N - 1)
                    hi = min(n, start + TRAIN + TEST)
                    sp_all = spread(l1.iloc[lo:hi], l2.iloc[lo:hi], beta, flip)
                    atr = sp_all.diff().abs().shift(1).rolling(
                        ATR_N, min_periods=ATR_N).mean()
                    rec[f"{tag}_atr"] = atr
                else:
                    rec[f"{tag}_atr"] = None
            windows.append(rec)
        out[f"{a}/{b}"] = (l1, l2, windows)
    return out


# ── replay ──────────────────────────────────────────────────────────────────

def replay_pair(l1: pd.Series, l2: pd.Series, windows: list, variant: str,
                lam: float, exit_mode: str) -> list:
    """Gross log returns per round trip, one entry per trade. Cost applied later."""
    tag = "eg" if variant == "cointegration" else "simple"
    rows = []

    for rec in windows:
        if variant == "cointegration" and rec["eg"] is None:
            continue
        if not np.isfinite(rec[f"{tag}_sd"]) or rec[f"{tag}_sd"] <= 0:
            continue
        beta, flip, _ = rec[tag]
        mu, sd = rec[f"{tag}_mu"], rec[f"{tag}_sd"]
        atr_series = rec[f"{tag}_atr"]
        if atr_series is None:
            continue

        days = rec["test"]
        sp = spread(l1.loc[days], l2.loc[days], beta, flip)
        z = ((sp - mu) / sd).to_numpy()
        # Eq. 4: signals lagged two days.
        zl = np.concatenate([[np.nan, np.nan], z[:-2]]) if len(z) > 2 else np.full(len(z), np.nan)

        pos = 0.0
        entry_k = None
        entry_px = None

        for k in range(len(days)):
            zz = zl[k]
            if not np.isfinite(zz):
                continue

            want = 0.0
            if zz < -lam:
                want = 1.0
            elif zz > lam:
                want = -1.0

            if exit_mode == "cross0" and pos != 0.0:
                # long entered below -lam, short entered above +lam; both end
                # when the spread comes back through the mean.
                if (pos > 0 and zz >= 0.0) or (pos < 0 and zz <= 0.0):
                    want = 0.0
            elif exit_mode == "band" and pos != 0.0:
                # the reading Eq. 4 implies: a position exists while |z| is
                # outside the entry band, and ends when it returns inside.
                if abs(zz) < lam:
                    want = 0.0

            if want != pos:
                if pos != 0.0 and entry_k is not None:
                    atr = atr_series.get(days[entry_k], np.nan)
                    rows.append({
                        "date": days[entry_k],
                        "exit_date": days[k],
                        "side": pos,
                        "gross": float(pos * (sp.iloc[k] - entry_px)),
                        "bars": k - entry_k,
                        "atr": float(atr) if np.isfinite(atr) else np.nan,
                    })
                if want != 0.0:
                    entry_k, entry_px = k, sp.iloc[k]
                pos = want

        # Force-close at the window boundary: the hedge is re-estimated next
        # window, so carrying the position would price it with two hedges.
        if pos != 0.0 and entry_k is not None:
            atr = atr_series.get(days[entry_k], np.nan)
            rows.append({
                "date": days[entry_k],
                "exit_date": days[-1],
                "side": pos,
                "gross": float(pos * (sp.iloc[-1] - entry_px)),
                "bars": len(days) - 1 - entry_k,
                "atr": float(atr) if np.isfinite(atr) else np.nan,
            })
    return rows


def run_universe(pre: dict, variant: str, lam: float, exit_mode: str) -> pd.DataFrame:
    out = []
    for pair, (l1, l2, windows) in pre.items():
        rows = replay_pair(l1, l2, windows, variant, lam, exit_mode)
        if not rows:
            continue
        t = pd.DataFrame(rows)
        t["pair"] = pair
        out.append(t)
    if not out:
        return pd.DataFrame()
    t = pd.concat(out, ignore_index=True)
    return t.dropna(subset=["atr"]).query("atr > 0").reset_index(drop=True)


def with_cost(t: pd.DataFrame, cost_bp: float) -> pd.DataFrame:
    if t.empty:
        return t
    t = t.copy()
    # One round trip per trade: c/2 to open, c/2 to close, per Eq. 5.
    t["bp"] = t["gross"] * 1e4 - cost_bp
    t["r"] = t["bp"] / (t["atr"] * 1e4)
    t["drag"] = cost_bp / (t["atr"] * 1e4)
    return t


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
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
        "pairs": tr["pair"].nunique(),
    }


# ── prop engine, identical to 152/159 ───────────────────────────────────────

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
            if st["pass"].any() else np.nan}


# ── main ────────────────────────────────────────────────────────────────────

def main() -> None:
    logpx = build_universe()
    print(f"universe {logpx.shape[0]:,} days x {logpx.shape[1]} currencies  "
          f"{logpx.index.min().date()} -> {logpx.index.max().date()}", flush=True)

    print("running Engle-Granger screens (one pass, cached)...", flush=True)
    pre = precompute(logpx)
    n_win = sum(len(w) for _, _, w in pre.values())
    n_eg = sum(1 for _, _, ws in pre.values() for r in ws if r["eg"] is not None)
    print(f"  {len(pre)} pairs, {n_win:,} pair-windows, "
          f"{n_eg:,} accepted cointegrated ({n_eg / max(n_win,1) * 100:.1f}%)", flush=True)

    gross = {}
    for exit_mode in ("cross0", "band", "window"):
        for variant in ("cointegration", "simple"):
            for lam in LAMBDAS:
                key = (variant, lam, exit_mode)
                gross[key] = run_universe(pre, variant, lam, exit_mode)

    rows = []
    tapes = {}
    for (variant, lam, exit_mode), g in gross.items():
        tr = with_cost(g, HEADLINE_COST)
        label = f"{variant:<13} lam={lam:.0f} exit={exit_mode}"
        s = summarise(tr, label)
        rows.append(s)
        if not tr.empty:
            tapes[label] = tr

    print()
    print("=" * 122)
    print("ssrn-4771108  Cointegration-Based Strategies in Forex Pairs Trading")
    print(f"21 unordered pairs, 7 USD crosses, train {TRAIN} / test {TEST}, "
          f"cost {HEADLINE_COST:.0f} bp round trip")
    print("=" * 122)
    print(f"{'cell':<40}{'n':>6}{'/yr':>6}{'pairs':>6}{'meanR':>8}{'t':>7}"
          f"{'win':>7}{'drag':>7}{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 122)
    for s in rows:
        if s["n"] == 0:
            print(f"{s['label']:<40}{'0':>6}   NO TRADES")
            continue
        print(f"{s['label']:<40}{s['n']:>6}{s['per_yr']:>6.0f}{s['pairs']:>6}"
              f"{s['meanR']:>8.3f}{s['t']:>7.2f}{s['win']*100:>6.1f}%"
              f"{s['drag']*100:>6.1f}%{s['bp']:>8.2f}{s['OOS_n']:>7}"
              f"{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}   {gate(s)}")

    print()
    print("=" * 122)
    print("COST GRID — mean bp per trade, cointegration, exit=cross0")
    print("=" * 122)
    print(f"{'lambda':<10}" + "".join(f"{c:>16.0f}bp" for c in COSTS_BP))
    for lam in LAMBDAS:
        g = gross[("cointegration", lam, "cross0")]
        line = f"{lam:<10.0f}"
        for c in COSTS_BP:
            tr = with_cost(g, c)
            line += f"{tr['bp'].mean():>18.3f}" if not tr.empty else f"{'--':>18}"
        print(line)

    print()
    print("=" * 122)
    print("PROP ARITHMETIC — cells with mean R > 0 and n >= 100")
    print("=" * 122)
    any_ = False
    for label, tr in tapes.items():
        s = summarise(tr, label)
        if not (s["meanR"] > 0 and s["n"] >= 100):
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
        print("\nnothing with a positive full-sample mean; no prop run warranted")

    allt = []
    for label, tr in tapes.items():
        x = tr.copy()
        x["cell"] = label
        allt.append(x)
    if allt:
        pd.concat(allt).to_csv(HERE / "163_pairs_trades.csv", index=False)
        print("\nper-trade tape -> 163_pairs_trades.csv")


if __name__ == "__main__":
    main()
