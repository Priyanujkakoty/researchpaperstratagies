"""Consolidated result table across every paper tested in this series.

Reads the per-trade tapes produced by the individual test scripts and reports
each cell against the same gate, so nothing is compared across different
definitions. Does not re-run any backtest.

Gate, unchanged from the start of the series:
  >= 8 trades per pair per year
  IS mean R > 0        (IS ends 2024-12-31)
  OOS mean R > 0       (OOS starts 2025-01-01)
  OOS t >= 1.5
  OOS n >= 40
  median spread drag <= 10% of R

The drag gate is the one that matters most for a prop account: a rule whose
per-trade spread cost is a tenth of its risk unit cannot survive retail costs
however good the t-statistic looks.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")


def tstat(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return float("nan")
    sd = x.std(ddof=1)
    return x.mean() / (sd / np.sqrt(len(x))) if sd > 0 else float("nan")


def gate(s) -> str:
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
    # The statistical gates are not the objective. The objective is the
    # probability of clearing the prop target before a breach. A rule can be
    # positive, significant, and still nowhere near that, so it is gated here
    # too. The incumbent S2+S4 sits at 53.8%, so anything below a quarter of
    # that is not a candidate regardless of its t-statistic.
    if s.get("prop", np.nan) < 25.0:
        f.append("prop<25%")
    return "PASS" if not f else "FAIL: " + ",".join(f)


def prop_pass(tr: pd.DataFrame) -> float:
    """Pass rate at the compliant 1.00% risk, 60-day clock, 10k paths."""
    if len(tr) < 50:
        return float("nan")
    cal = pd.date_range(tr["date"].min().normalize(),
                        tr["date"].max().normalize(), freq="B")
    grouped = tr.groupby(tr["date"].dt.normalize())["r"].apply(np.asarray)
    blocks = [grouped.get(d, np.empty(0, float)) for d in cal]
    if not blocks:
        return float("nan")
    k = max(len(b) for b in blocks)
    mat = np.full((len(blocks), k), np.nan)
    for i, b in enumerate(blocks):
        if len(b):
            mat[i, :len(b)] = b

    rules = dict(daily=0.05, maxdd=500.0, target=5_500.0)
    risk = 0.010
    sims, days, seed = 10_000, 60, 20261201
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(mat), size=(sims, days))
    paths = mat[picks]
    bal = np.full(sims, 5_000.0)
    peak = bal.copy()
    dead = np.zeros(sims, bool)
    passed = np.zeros(sims, bool)
    for d in range(days):
        day_start = bal.copy()
        limit = rules["daily"] * day_start
        for kk in range(paths.shape[2]):
            r = paths[:, d, kk]
            active = (~dead) & (~passed) & ~np.isnan(r)
            if not active.any():
                break
            rr = np.where(np.isnan(r), 0.0, r)
            bal = np.where(active, bal + rr * risk * bal, bal)
            bd = active & ((day_start - bal) >= limit)
            peak = np.maximum(peak, bal)
            bm = active & ~bd & ((peak - bal) >= rules["maxdd"])
            hit = active & ~bd & ~bm & (bal >= rules["target"])
            dead |= bd | bm
            passed |= hit
    return float(passed.mean()) * 100.0


def summarise(tr: pd.DataFrame) -> dict:
    is_ = tr[tr["date"] <= IS_END]["r"]
    oos = tr[tr["date"] >= OOS_START]["r"]
    span = max((tr["date"].max() - tr["date"].min()).days / 365.25, 1e-9)
    drag = tr["drag"].replace([np.inf, -np.inf], np.nan).median()
    return dict(n=len(tr), per_yr=len(tr) / span, meanR=tr["r"].mean(),
                t=tstat(tr["r"]), win=(tr["r"] > 0).mean(),
                drag=float(drag) if np.isfinite(drag) else np.nan,
                IS_mean=is_.mean() if len(is_) else np.nan,
                OOS_n=len(oos), OOS_mean=oos.mean() if len(oos) else np.nan,
                OOS_t=tstat(oos), prop=prop_pass(tr))


def load(fn: str, cell: str | None, paper: str, name: str) -> tuple | None:
    p = HERE / fn
    if not p.exists():
        return None
    t = pd.read_csv(p)
    if "date" not in t.columns:
        return None
    t["date"] = pd.to_datetime(t["date"])
    if cell is not None and "cell" in t.columns:
        t = t[t["cell"] == cell]
    if t.empty:
        return None
    t = t[np.isfinite(t["r"])]
    if t.empty:
        return None
    return (paper, name, summarise(t))


ROWS: list[tuple] = []


def add(fn, cell, paper, name):
    r = load(fn, cell, paper, name)
    if r:
        ROWS.append(r)


# ── ssrn-4771108  cointegration pairs ───────────────────────────────────────
for lam in (1, 2, 3):
    for exit_mode in ("cross0", "band", "window"):
        add("163_pairs_trades.csv", f"cointegration lam={lam} exit={exit_mode}",
            "4771108", f"coint pairs lam={lam} exit={exit_mode}")
for lam in (1, 2, 3):
    add("163_pairs_trades.csv", f"simple        lam={lam} exit=cross0",
        "4771108", f"simple pairs lam={lam} exit=cross0")

# ── ssrn-3362142  overreaction, all five pairs ──────────────────────────────
if (HERE / "159_paper_trades.csv").exists():
    t = pd.read_csv(HERE / "159_paper_trades.csv")
    t["date"] = pd.to_datetime(t["date"])
    for lab, g in t.groupby("label"):
        g = g[np.isfinite(g["r"])]
        if g.empty:
            continue
        ROWS.append(("3362142", str(lab), summarise(g)))
for sym in ("AUDUSD", "EURJPY", "USDCAD"):
    for n in (10, 20, 30):
        for st in ("S1", "S2"):
            if (HERE / "164_ovr_newpairs_trades.csv").exists():
                t = pd.read_csv(HERE / "164_ovr_newpairs_trades.csv")
                t["date"] = pd.to_datetime(t["date"])
                sel = t[t["label"].str.contains(f"{sym} |", regex=False)
                        & t["label"].str.contains(f"n={n} ", regex=False)
                        & t["label"].str.endswith(st)]
                sel = sel[np.isfinite(sel["r"])]
                if not sel.empty:
                    ROWS.append(("3362142", f"{sym} OVR n={n} {st}",
                                 summarise(sel)))

# ── ssrn-7545710  volatility persistence momentum ───────────────────────────
if (HERE / "159_paper_trades.csv").exists():
    pass   # already covered by the label group-by above

# ── ssrn-2488539  Donninger, four rules ─────────────────────────────────────
if (HERE / "165_donninger_trades.csv").exists():
    t = pd.read_csv(HERE / "165_donninger_trades.csv")
    t["date"] = pd.to_datetime(t["date"])
    for lab, g in t.groupby("cell"):
        g = g[np.isfinite(g["r"])]
        if not g.empty:
            ROWS.append(("2488539", str(lab), summarise(g)))

# ── ssrn-1259661  HP filter low frequency momentum ──────────────────────────
if (HERE / "166_hp_trades.csv").exists():
    t = pd.read_csv(HERE / "166_hp_trades.csv")
    t["date"] = pd.to_datetime(t["date"])
    for lab, g in t.groupby("cell"):
        g = g[np.isfinite(g["r"])]
        if not g.empty:
            ROWS.append(("1259661", f"HP mom {lab}", summarise(g)))

# ── ssrn-4729284  5-min ORB ─────────────────────────────────────────────────
if (HERE / "167_orb5_trades.csv").exists():
    t = pd.read_csv(HERE / "167_orb5_trades.csv")
    t["date"] = pd.to_datetime(t["date"])
    for lab, g in t.groupby("cell"):
        g = g[np.isfinite(g["r"])]
        if not g.empty:
            ROWS.append(("4729284", f"ORB5 {lab}", summarise(g)))

# ── ssrn-4824172  beat the market / noise area ──────────────────────────────
if (HERE / "151_intraday_momentum_trades.csv").exists():
    t = pd.read_csv(HERE / "151_intraday_momentum_trades.csv")
    t["date"] = pd.to_datetime(t["date"])
    for (sym, sess, stop), g in t.groupby(["symbol", "session", "stop"]):
        g = g[np.isfinite(g["r"])]
        if not g.empty:
            ROWS.append(("4824172", f"noise area {sym} {sess} {stop}",
                         summarise(g)))

# ── ssrn-4631351  VWAP holy grail ───────────────────────────────────────────
if (HERE / "154_vwap_trades.csv").exists():
    t = pd.read_csv(HERE / "154_vwap_trades.csv",
                    usecols=["date", "r", "drag", "label"])
    t["date"] = pd.to_datetime(t["date"])
    for lab, g in t.groupby("label"):
        g = g[np.isfinite(g["r"])]
        if not g.empty:
            ROWS.append(("4631351", str(lab), summarise(g)))


def main() -> None:
    out = []
    print("=" * 134)
    print("EVERY PAPER STRATEGY TESTED IN THIS SERIES")
    print("Gate: >=8 trades/yr, IS R>0, OOS R>0, OOS t>=1.5, OOS n>=40, drag<=10%")
    print("=" * 134)
    print(f"{'paper':<10}{'strategy':<40}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}"
          f"{'win':>7}{'drag':>7}{'IS R':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}"
          f"{'prop%':>7}   verdict")
    print("-" * 141)
    for paper, name, s in sorted(ROWS, key=lambda x: (x[0], -x[2]["meanR"])):
        if s["n"] == 0:
            continue
        pr = s["prop"]
        prs = f"{pr:.1f}" if np.isfinite(pr) else "--"
        print(f"{paper:<10}{name[:39]:<40}{s['n']:>6}{s['per_yr']:>6.0f}"
              f"{s['meanR']:>8.3f}{s['t']:>7.2f}{s['win']*100:>6.1f}%"
              f"{s['drag']*100:>6.1f}%{s['IS_mean']:>8.3f}{s['OOS_n']:>7}"
              f"{s['OOS_mean']:>8.3f}{s['OOS_t']:>7.2f}{prs:>7}   {gate(s)}")
        out.append(dict(paper=paper, strategy=name, verdict=gate(s), **s))

    df = pd.DataFrame(out)
    df.to_csv(HERE / "168_all_results.csv", index=False)

    print()
    print("=" * 134)
    print("TALLY")
    print("=" * 134)
    n_pass = int((df["verdict"] == "PASS").sum())
    print(f"  cells tested            {len(df)}")
    print(f"  PASS                    {n_pass}")
    print(f"  papers covered          {df['paper'].nunique()}")
    print()
    print("  cells with OOS t >= 1.5 and OOS n >= 40, regardless of other gates:")
    ok = df[(df["OOS_t"] >= 1.5) & (df["OOS_n"] >= 40)].sort_values("OOS_t", ascending=False)
    if ok.empty:
        print("    none")
    else:
        for _, x in ok.iterrows():
            print(f"    {x['paper']}  {x['strategy'][:44]:<46} OOS t {x['OOS_t']:.2f}  "
                  f"n {x['OOS_n']:>4}  R {x['OOS_mean']:+.3f}   {x['verdict']}")
    print()
    print("  cells that are positive on both IS and OOS:")
    ok2 = df[(df["IS_mean"] > 0) & (df["OOS_mean"] > 0)].sort_values("t", ascending=False)
    if ok2.empty:
        print("    none")
    else:
        for _, x in ok2.iterrows():
            print(f"    {x['paper']}  {x['strategy'][:44]:<46} IS {x['IS_mean']:+.3f}  "
                  f"OOS {x['OOS_mean']:+.3f}  t {x['t']:.2f}   {x['verdict']}")
    print("\n-> 168_all_results.csv")


if __name__ == "__main__":
    main()
