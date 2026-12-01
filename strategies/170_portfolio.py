"""Portfolio study: can a *book* of paper cells beat every cell alone?

The 122-cell batch scored each cell in isolation at 1.00% risk. It never asked
the question this file asks: given a set of cells, does the *combination* reach
a higher probability of passing phase 1 than any single cell?

Why a portfolio can win
-----------------------
Pass probability on a fixed rule set is governed by the daily Sharpe of the
book, not by the mean R of any one cell:

    need  +10% target  before  any day <= -5%  or  peak-to-trough >= -10%

Scale a book by k and both the daily mean and daily sd scale by k, so the only
quantity that survives is m/d. Adding a cell with correlation below ~0.5 raises
m/d even when that cell is weaker than the incumbent. That is the whole
argument, and it is the only argument this file tests.

Corrections applied to the first draft of this file
---------------------------------------------------
1. Every series is measured on ONE union business-day calendar, zero-filled.
   Scoring single cells on their active days and books on all days made the
   books look worse than their parts for a purely accounting reason.
2. Cells whose daily series correlate at 1.000 are the same tape under two
   names (the `pairs` exit variants). They are collapsed before search, or the
   search is really just repeating one bet.

Outputs
-------
  170_cell_daily.csv    per-cell daily stats on the union calendar
  170_corr.csv          daily-R correlation matrix, deduplicated
  170_portfolio.csv     candidate books x risk x horizon x prop outcome
"""

from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"

START_BAL = 5_000.0
SIMS = 20_000
SEED = 20261201

MODELS = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}

MIN_TRADES = 40
MIN_PER_YR = 8
# A cell may enter a *book* only with enough trades to estimate its daily mean.
# At n=50 the standard error on m/d is larger than the difference the search is
# ranking on, so the search starts fitting noise.
MIN_POOL_N = 200
HORIZONS = (60, 120, 240)
RISKS = (0.0025, 0.005, 0.0075, 0.010, 0.0125, 0.015, 0.020)


# ---------------------------------------------------------------- tape loading

def _norm_dates(s: pd.Series) -> pd.Series:
    d = pd.to_datetime(s, errors="coerce", utc=True)
    return d.dt.tz_convert("UTC").dt.normalize().dt.tz_localize(None)


def load_tapes() -> list[pd.DataFrame]:
    out: list[pd.DataFrame] = []

    def put(frame: pd.DataFrame, label_col: str, date_col: str, prefix: str):
        if label_col not in frame.columns or date_col not in frame.columns:
            return
        if "r" not in frame.columns:
            return
        f = pd.DataFrame({
            "cell": prefix + frame[label_col].astype(str),
            "day": _norm_dates(frame[date_col]),
            "r": pd.to_numeric(frame["r"], errors="coerce"),
        })
        f = f.dropna(subset=["day", "r"])
        f = f[np.isfinite(f["r"])]
        if len(f):
            out.append(f)

    specs = [
        ("152_prop_book_trades.csv", "symbol", "entry_time", "noise:"),
        ("159_paper_trades.csv", "label", "date", "159:"),
        ("163_pairs_trades.csv", "cell", "date", "pairs:"),
        ("164_ovr_newpairs_trades.csv", "label", "date", "ovr:"),
        ("165_donninger_trades.csv", "cell", "date", "donn:"),
        ("167_orb5_trades.csv", "cell", "date", "orb5:"),
    ]
    for fn, lab, dat, pre in specs:
        p = RES / fn
        if p.exists():
            put(pd.read_csv(p), lab, dat, pre)

    p = RES / "166_hp_trades.csv"
    if p.exists():
        f = pd.read_csv(p)
        f["cell"] = f["pair"].astype(str) + "|" + f["cell"].astype(str)
        put(f, "cell", "date", "hp:")

    return out


def build(parts: list[pd.DataFrame]):
    allt = pd.concat(parts, ignore_index=True).dropna(subset=["cell", "day", "r"])
    daily = allt.groupby(["cell", "day"], as_index=False)["r"].sum()

    # union business-day calendar, so every cell is measured over the same days
    lo, hi = allt["day"].min(), allt["day"].max()
    cal = pd.bdate_range(lo, hi)
    wide = (daily.pivot(index="day", columns="cell", values="r")
            .reindex(cal).fillna(0.0).sort_index())
    return allt, wide, cal


def dedup(wide: pd.DataFrame) -> tuple[pd.DataFrame, list[tuple[str, str]]]:
    """Collapse cells whose daily series are identical (same tape, new name)."""
    keep, alias = [], []
    for c in wide.columns:
        dup = None
        for k in keep:
            if np.allclose(wide[c].to_numpy(float), wide[k].to_numpy(float),
                           rtol=0, atol=1e-12):
                dup = k
                break
        if dup is None:
            keep.append(c)
        else:
            alias.append((c, dup))
    return wide[keep], alias


def stats_table(wide: pd.DataFrame, allt: pd.DataFrame, cal) -> pd.DataFrame:
    rows = []
    for c in wide.columns:
        r = allt.loc[allt["cell"] == c, "r"].to_numpy(float)
        # span calendar, identical to the one the prop sim uses, so m/d here and
        # the m/d the search ranks on are the same number.
        mat, d = book_matrix(wide, [c])
        sd = float(np.std(d, ddof=1))
        live = np.flatnonzero(wide[c].to_numpy(float) != 0.0)
        if len(live):
            span = (wide.index[live[-1]] - wide.index[live[0]]).days / 365.25
        else:
            span = 1.0
        span = max(span, 1e-9)
        rows.append({
            "cell": c,
            "n": len(r),
            "per_yr": len(r) / span,
            "mean_R": float(np.mean(r)),
            "sd_R": float(np.std(r, ddof=1)) if len(r) > 1 else np.nan,
            "win": float(np.mean(r > 0)),
            "worst": float(np.min(r)),
            "active_days": int(len(live)),
            "span_days": int(len(d)),
            "mean_day": float(np.mean(d)),
            "sd_day": sd,
            "m_over_d": float(np.mean(d) / sd) if sd > 0 else np.nan,
            "start": str(wide.index[live[0]].date()) if len(live) else "",
            "end": str(wide.index[live[-1]].date()) if len(live) else "",
        })
    return pd.DataFrame(rows).sort_values("m_over_d", ascending=False)


# ---------------------------------------------------------------- prop engine

def simulate(mat: np.ndarray, risk: float, rules: dict, days: int,
             sims: int = SIMS, seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(mat), size=(sims, days))
    paths = mat[picks]
    k_max = paths.shape[2]

    bal = np.full(sims, START_BAL)
    peak = bal.copy()
    dead = np.zeros(sims, bool)
    passed = np.zeros(sims, bool)
    why = np.zeros(sims, np.int8)
    day_of = np.full(sims, -1, np.int16)

    for d in range(days):
        day_start = bal.copy()
        daily_limit = rules["daily"] * day_start
        for k in range(k_max):
            r = paths[:, d, k]
            active = (~dead) & (~passed) & ~np.isnan(r)
            if not active.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(active, bal + rr * risk * bal, bal)

            breach_daily = active & ((day_start - bal) >= daily_limit)
            peak = np.maximum(peak, bal)
            breach_max = active & ~breach_daily & ((peak - bal) >= rules["maxdd"])
            hit = active & ~breach_daily & ~breach_max & (bal >= rules["target"])

            why = np.where(breach_daily, 1, why)
            why = np.where(breach_max, 2, why)
            why = np.where(hit, 3, why)
            day_of = np.where((hit | breach_daily | breach_max) & (day_of < 0), d, day_of)
            dead |= breach_daily | breach_max
            passed |= hit

    return {"pass": passed, "dead_daily": why == 1, "dead_max": why == 2,
            "dead": dead, "final": bal, "day_of_pass": day_of}


def summarise(st: dict) -> dict:
    n = len(st["pass"])
    p = float(st["pass"].mean())
    return {
        "pass": p * 100.0,
        "se": float(np.sqrt(p * (1 - p) / n) * 100.0),
        "fail_daily": float(st["dead_daily"].mean()) * 100.0,
        "fail_max": float(st["dead_max"].mean()) * 100.0,
        "timeout": float((~st["pass"] & ~st["dead"]).mean()) * 100.0,
        "days": float(np.median(st["day_of_pass"][st["pass"]] + 1))
        if st["pass"].any() else float("nan"),
    }


def book_matrix(wide: pd.DataFrame, cells: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """One slot per cell that traded that day; NaN elsewhere.

    The row set is every **business day in the book's live span**, zero-filled
    on days it does not fire. Not the union calendar (1991-2026, which charges
    a 2022 strategy for 30 years of doing nothing) and not active days only
    (which hands the book a trade every single day and inflates the pass rate
    by roughly 1/activity_rate).

    A slot is the cell's whole-day R, so same-day co-movement between cells is
    preserved -- that is what makes a book different from the sum of its parts.

    Vectorised: the earlier row-by-row loop cost 18.7M Python iterations across
    the 172 sweep and dominated the runtime. Sorting the NaN mask with a stable
    sort pushes empty slots to the right without reordering the real trades
    inside a day, so the intraday sequence the simulator sees is unchanged.
    """
    sub = wide[cells].to_numpy(float)
    live = (sub != 0.0).any(axis=1)
    if not live.any():
        return np.full((1, 1), np.nan), np.zeros(1)
    first, last = int(np.argmax(live)), int(len(live) - 1 - np.argmax(live[::-1]))
    span = wide.index[first:last + 1]
    sub = wide.loc[span, cells].to_numpy(float)

    vals = np.where(sub != 0.0, sub, np.nan)
    order = np.argsort(np.isnan(vals), axis=1, kind="stable")
    mat = np.take_along_axis(vals, order, axis=1)
    return mat, np.nansum(mat, axis=1)


# ---------------------------------------------------------------- main

def main() -> None:
    parts = load_tapes()
    if not parts:
        raise SystemExit("no tapes found in results/")

    allt, wide_raw, cal = build(parts)
    wide, alias = dedup(wide_raw)

    if alias:
        print("collapsed identical tapes:")
        for a, b in alias:
            print(f"  {a}  ==  {b}")
        print()

    stats = stats_table(wide, allt, cal)
    stats.to_csv(RES / "170_cell_daily.csv", index=False)

    elig = stats[(stats["n"] >= MIN_TRADES)
                 & (stats["per_yr"] >= MIN_PER_YR)
                 & (stats["mean_R"] > 0)
                 & (stats["m_over_d"] > 0)].copy()

    print("=" * 104)
    print(f"CELLS -- positive, >= {MIN_PER_YR}/yr, >= {MIN_TRADES} trades, m/d on own span")
    print(f"calendar {cal[0].date()} -> {cal[-1].date()}   {len(cal)} business days")
    print("=" * 104)
    print(elig[["cell", "n", "per_yr", "mean_R", "sd_R", "mean_day",
                "sd_day", "m_over_d", "worst"]]
          .to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    corr = wide[elig["cell"].tolist()].corr(min_periods=40)
    corr.to_csv(RES / "170_corr.csv")

    # Cells the repo has already shown to be long-drift in disguise. They are
    # kept in the singles table for completeness but never enter a book: the
    # S&P control says their excess t is 0.36-1.02, so adding one adds beta,
    # not a second bet.
    LONG_BETA = {"donn:ORB", "donn:GapFade", "donn:SidGap", "orb5:reversed"}
    bookable = [c for c in elig["cell"] if c not in LONG_BETA]

    # ---- singles, risk scanned, to show the ceiling of any one cell
    print()
    print("=" * 104)
    print("SINGLE CELLS -- best pass rate over the risk grid, 60-day horizon")
    print("=" * 104)
    print(f"{'cell':<40}{'risk':>7}{'pass%':>8}{'failDay':>9}{'failDD':>8}{'med d':>7}")
    for cell in elig["cell"]:
        mat, _ = book_matrix(wide, [cell])
        best = None
        for risk in RISKS:
            s = summarise(simulate(mat, risk, MODELS["compliant"], 60))
            if best is None or s["pass"] > best[0]["pass"]:
                best = (s, risk)
        s, risk = best
        print(f"{cell[:39]:<40}{risk*100:6.2f}%{s['pass']:8.2f}"
              f"{s['fail_daily']:9.2f}{s['fail_max']:8.2f}{s['days']:7.0f}")

    # ---- portfolio search ranked by daily Sharpe on the book's own calendar
    pool = [c for c in bookable if int(stats.loc[stats["cell"] == c, "n"].iloc[0])
            >= MIN_POOL_N][:10]
    rows = []
    for k in range(1, min(6, len(pool)) + 1):
        for combo in itertools.combinations(pool, k):
            _, d = book_matrix(wide, list(combo))
            sd = float(np.std(d, ddof=1))
            if sd <= 0:
                continue
            rows.append({"book": " + ".join(combo), "k": k,
                         "mean_day": float(np.mean(d)), "sd_day": sd,
                         "m_over_d": float(np.mean(d) / sd)})
    cand = pd.DataFrame(rows).sort_values("m_over_d", ascending=False)

    print()
    print("=" * 104)
    print(f"PORTFOLIO SEARCH -- subsets of the top {len(pool)} bookable cells")
    print("excluded as long-drift: {', '.join(sorted(LONG_BETA))}")
    print("=" * 104)
    print(cand.head(15).to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    # ---- prop sim on the best books, risk x horizon
    print()
    print("=" * 104)
    print("PROP SIM -- best books, risk x horizon (compliant reading)")
    print("=" * 104)
    print(f"{'book':<44}{'risk':>7}{'h':>5}{'pass%':>8}{'failDay':>9}"
          f"{'failDD':>8}{'timeout':>9}{'med d':>7}")

    out = []
    for _, row in cand.head(6).iterrows():
        cells = row["book"].split(" + ")
        mat, _ = book_matrix(wide, cells)
        for risk in RISKS:
            for h in HORIZONS:
                s = summarise(simulate(mat, risk, MODELS["compliant"], h))
                out.append({"book": row["book"], "k": int(row["k"]),
                            "m_over_d": float(row["m_over_d"]), "risk": risk,
                            "horizon": h, **s})
                if h == 60 or (s["pass"] > 50):
                    print(f"{row['book'][:43]:<44}{risk*100:6.2f}%{h:5d}"
                          f"{s['pass']:8.2f}{s['fail_daily']:9.2f}"
                          f"{s['fail_max']:8.2f}{s['timeout']:9.2f}{s['days']:7.0f}")

    df = pd.DataFrame(out)
    df.to_csv(RES / "170_portfolio.csv", index=False)

    best = df.sort_values("pass", ascending=False).head(10)
    print()
    print("=" * 104)
    print("TOP 10 BY PASS RATE")
    print("=" * 104)
    print(best[["book", "risk", "horizon", "pass", "se", "fail_daily",
                "fail_max", "timeout", "days"]]
          .to_string(index=False, float_format=lambda x: f"{x:.2f}"))


if __name__ == "__main__":
    main()
