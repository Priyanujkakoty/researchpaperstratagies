"""Prop-firm arithmetic for the Noise Area intraday momentum book.

Book under test
---------------
Two cells from 151_intraday_momentum.py, the only ones that showed a
full-sample edge on the broker's own tape:

  XAUUSD  US session 09:30-16:00 ET, opposite-band stop
  USDJPY  London session 03:00-11:00 ET, hard 1R stop

Trades are pooled and replayed in **day blocks**, the same engine 49 and 81
use: a simulated day is a real day's trades, so same-day co-movement and the
real 0/1/2 trades-per-day lumpiness survive. Drawing trades iid would understate
the days where both legs lose together.

Account rules, both readings
----------------------------
  compliant   5% daily, $500 trailing max DD, target +10%
  strict      4% daily, $400 trailing max DD, target +8%

Both start at $5,000 over a 60-trading-day horizon. Risk is a flat percentage
of current balance, no ladder.

Output is the pass rate with its standard error, the split of the failures, the
timeout rate, the median day of pass and the expected closing balance.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


im = _load("im", HERE / "151_intraday_momentum.py")

START_BAL = 5_000.0
DAYS = 60
SIMS = 10_000
SEED = 20261126
HAIRCUT = 0.85          # the same haircut 81 applies to the stated mean

MODELS = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}

CELLS = [
    ("XAUUSD", 9 * 60 + 30, 16 * 60, None),
    ("USDJPY", 3 * 60, 11 * 60, 1.0),
]

RISKS = (0.005, 0.0075, 0.010, 0.0125)


# ── book ────────────────────────────────────────────────────────────────────

def build_book() -> pd.DataFrame:
    rows = []
    for sym, a, b, hs in CELLS:
        m1 = im.load_gold() if sym == "XAUUSD" else im.load_fx(sym)
        tr = im.run(m1, a, b, hs)
        tr["symbol"] = sym
        rows.append(tr[["entry_time", "exit_time", "r", "symbol", "risk"]])
    book = pd.concat(rows, ignore_index=True)
    book["entry_time"] = pd.to_datetime(book["entry_time"], utc=True)
    return book.sort_values("entry_time").reset_index(drop=True)


def day_blocks(df: pd.DataFrame):
    cal = pd.date_range(df["entry_time"].min().normalize(),
                        df["entry_time"].max().normalize(), freq="B")
    day = df["entry_time"].dt.normalize()
    grouped = df.groupby(day)["r"].apply(np.asarray)
    blocks = [grouped.get(d, np.empty(0, float)) for d in cal]
    allr = df["r"].to_numpy(float)
    allr = allr[np.isfinite(allr)]
    info = {
        "n": len(df), "weekdays": len(cal),
        "active": int(sum(1 for b in blocks if len(b))),
        "per_day": len(df) / len(cal),
        "mean": float(allr.mean()),
        "win": float((allr > 0).mean()),
        "sd": float(allr.std(ddof=1)),
        "worst": float(allr.min()),
    }
    k = max(len(b) for b in blocks)
    mat = np.full((len(blocks), k), np.nan)
    for i, b in enumerate(blocks):
        if len(b):
            mat[i, :len(b)] = b
    return mat, info


# ── engine ──────────────────────────────────────────────────────────────────

def simulate(mat, risk, info, rules, model="empirical", sims=SIMS, days=DAYS,
             seed=SEED):
    if model == "stated":
        mat = mat + (info["mean"] * HAIRCUT - info["mean"])
    elif model == "normal":
        rng = np.random.default_rng(seed)
        mat = rng.normal(info["mean"] * HAIRCUT, info["sd"],
                         size=(len(mat), mat.shape[1]))
        mat = np.maximum(mat, -2.0)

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


def summarise(st) -> dict:
    n = len(st["pass"])
    p = float(st["pass"].mean())
    return {
        "pass": p * 100.0,
        "se": np.sqrt(p * (1 - p) / n) * 100.0,
        "fail_daily": float(st["dead_daily"].mean()) * 100.0,
        "fail_max": float(st["dead_max"].mean()) * 100.0,
        "fail_any": float(st["dead"].mean()) * 100.0,
        "timeout": float((~st["pass"] & ~st["dead"]).mean()) * 100.0,
        "e_bal": float(st["final"].mean()),
        "days": float(np.median(st["day_of_pass"][st["pass"]] + 1))
        if st["pass"].any() else float("nan"),
    }


def main() -> None:
    print("=" * 100)
    print("Noise Area intraday momentum — prop arithmetic")
    print("book: XAUUSD US-session band stop + USDJPY London-session hard 1R stop")
    print("=" * 100)

    book = build_book()
    book.to_csv(HERE / "152_prop_book_trades.csv", index=False)
    mat, info = day_blocks(book)

    print(f"trades            {info['n']:,}")
    print(f"weekdays          {info['weekdays']:,}   active days {info['active']:,}")
    print(f"trades per day    {info['per_day']:.2f}")
    print(f"mean R            {info['mean']:+.4f}")
    print(f"win rate          {info['win']*100:.1f}%")
    print(f"sd R              {info['sd']:.3f}")
    print(f"worst trade       {info['worst']:+.2f}R")
    print(f"range             {book['entry_time'].min().date()} -> "
          f"{book['entry_time'].max().date()}")
    print()

    for rules_name, rules in MODELS.items():
        print("-" * 100)
        print(f"RULES: {rules_name}  (daily {rules['daily']*100:.0f}%, "
              f"maxDD ${rules['maxdd']:.0f}, target ${rules['target']:.0f})")
        print("-" * 100)
        print(f"{'risk':>6} {'model':<10} {'pass%':>7} {'±se':>6} "
              f"{'failDD':>7} {'failDay':>8} {'timeout':>8} {'med d':>6} {'E[bal]':>9}")
        for risk in RISKS:
            for model in ("empirical", "stated", "normal"):
                st = simulate(mat, risk, info, rules, model=model)
                s = summarise(st)
                print(f"{risk*100:5.2f}% {model:<10} {s['pass']:7.2f} {s['se']:6.2f} "
                      f"{s['fail_max']:7.2f} {s['fail_daily']:8.2f} "
                      f"{s['timeout']:8.2f} {s['days']:6.0f} {s['e_bal']:9.0f}")
        print()


if __name__ == "__main__":
    main()
