"""ssrn-2488539 — Donninger's four simple intraday strategies, on the S&P index.

Chrilly Donninger, "An investigation of simple Intraday Trading Strategies",
Sibyl Working Paper, August 2014. The paper trades ES E-mini futures on
1-minute data from IQFeed. This test uses the broker's S&P 500 index CFD, which
is a cash index rather than a futures contract: no roll, no futures basis, and
the broker's own spread instead of one ES tick.

THE IVTS FILTER IS NOT REPRODUCIBLE HERE
----------------------------------------
Every one of the four rules is gated on the Implied Volatility Term Structure,
IVTS(t) = VIX(t) / VXV(t). That needs the CBOE VIX and VXV index levels, which
are not on any price chart and are not in this terminal. Donninger's own numbers
depend on that filter: the unfiltered ORB is his worst result, and the filtered
one is the only version he calls attractive.

So every strategy below is run UNFILTERED, and the results are therefore not a
replication of the paper's headline numbers. They answer a narrower question:
does the raw rule have an edge on this instrument at all? If the unfiltered
version is flat or negative, the filter cannot be evaluated and the rule is
dead here. If it is positive, the paper's filter is the next thing to buy data
for. The limitation is reported, not papered over.

Rules, verbatim from the paper
------------------------------
ORB (Holmberg, as Donninger implements it)
  Reference is the 9:30 ET open. Buy once price is 0.15% above it. The entry
  must happen before 15:30 ET; no position is opened in the last half hour.
  Stop loss 1.8%. Stop win 0.8%. Otherwise close at 16:00 ET. Long only: the
  paper states trading the short side "does not work at all".

Gap-Fade-In (Andrews)
  The gap is the overnight return measured at the end of the overnight momentum
  effect, 9:35 ET, against the previous session's close. Enter long when the gap
  is below -0.2%. Take profit 1.0%. Stop 0.8%, trailed against the highest price
  reached since entry. Close at 16:00 ET. Long only.

Sid-Gap (Bhatia, the paper's best strategy)
  Determine the high of the initial half hour, 9:35 to 10:05 ET. Enter long when
  that high is confirmed, on a gap below -0.3%. Stop loss 0.7%. No take profit;
  the paper states there is no reason to close early, so the position runs to
  16:00 ET.

Rebound
  Determine the high of 9:35 to 10:05 ET. The following low must be at least
  0.75% below that high. Enter long when price is 0.4% above that low. Stop loss
  0.75%. The paper does not state an exit beyond the stop, so the position is
  closed at 16:00 ET.

Missing rules, flagged
----------------------
- The paper never states the IVTS filter values for the ORB beyond "<= 1.0" and
  gives ranges for the others. Not testable, so not applied.
- The Rebound exit is not stated. 16:00 ET is used.
- The paper's Gap-Fade-In uses "the previous close". Read here as the prior
  session's 16:00 ET close, consistent with how the gap is defined elsewhere in
  the same paper.
- All four are long only, per the paper.

R unit
------
Every rule has an explicit stop, so R is defined from the rules themselves:
R = (exit - entry) / (entry - stop). No sizing convention needed.

Intrabar order
--------------
When a bar touches both the stop and the target, the stop is assumed first.
That is the pessimistic reading and the only defensible one without tick data
that orders the two within the minute.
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
POINT = 0.1                 # SPX500 digits = 1

START = pd.Timestamp("2012-08-06", tz="UTC")
IS_END = pd.Timestamp("2024-12-31")
OOS_START = pd.Timestamp("2025-01-01")

PROP = {
    "compliant": dict(daily=0.05, maxdd=500.0, target=5_500.0),
    "strict":    dict(daily=0.04, maxdd=400.0, target=5_400.0),
}
PROP_RISKS = (0.0075, 0.010, 0.0125)
SIMS = 10_000
SEED = 20261201


# ── data ────────────────────────────────────────────────────────────────────

def load_m1(sym: str) -> pd.DataFrame:
    d = pd.read_csv(FILES / f"brk_{sym}_M1V.csv", header=None,
                    names=["epoch", "open", "high", "low", "close", "vol", "spread_pts"])
    d["time"] = (pd.to_datetime(d["epoch"], unit="s", utc=True)
                 .dt.tz_convert(SERV).dt.tz_convert("UTC"))
    d = d.sort_values("time").drop_duplicates("time")
    d = d[d["time"] >= START].reset_index(drop=True)
    d["spread"] = d["spread_pts"].astype(float) * POINT
    return d[["time", "open", "high", "low", "close", "spread"]]


def session_days(m1: pd.DataFrame) -> pd.DataFrame:
    """Per ET day: the 9:30 open, the 16:00 close, and the bar index range of
    the 9:30-16:00 cash session. Days without a 9:30 bar are dropped."""
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    day = t.dt.normalize().dt.tz_localize(None)
    # pandas 3.1 keeps arbitrary datetime units; force ns before viewing as int.
    day_i = day.to_numpy().astype("datetime64[ns]").view("i8")

    uniq, starts = np.unique(day_i, return_index=True)
    starts = np.append(starts, len(mod))

    rows = []
    for k in range(len(uniq)):
        s, e = starts[k], starts[k + 1]
        if e <= s:
            continue
        seg = mod[s:e]
        i930 = s + np.searchsorted(seg, 9 * 60 + 30, side="left")
        i1600 = s + np.searchsorted(seg, 16 * 60, side="right") - 1
        if i930 >= e or mod[i930] > 9 * 60 + 35:
            continue
        if i1600 < i930 or mod[i1600] < 15 * 60 + 55:
            continue
        rows.append(dict(day=uniq[k], i0=i930, i1=i1600))

    out = pd.DataFrame(rows)
    out["date"] = pd.to_datetime(out["day"])
    out["open930"] = m1["open"].to_numpy()[out["i0"]]
    out["close1600"] = m1["close"].to_numpy()[out["i1"]]
    out["spread"] = m1["spread"].to_numpy()[out["i0"]]
    return out


# ── execution helper ────────────────────────────────────────────────────────

def walk(m1: pd.DataFrame, i0: int, i1: int, entry_i: int, side: int,
         entry: float, stop: float, target: float | None,
         trail: float | None = None) -> tuple:
    """Walk one position minute by minute.

    Returns (exit_price, exit_index, reason). Pessimistic intrabar: stop is
    assumed to be hit before the target when a single bar spans both.
    """
    hi = m1["high"].to_numpy()
    lo = m1["low"].to_numpy()
    cl = m1["close"].to_numpy()

    best = entry
    # Management starts on the bar AFTER the one that triggered the fill: on
    # OHLC data the entry bar's own range is already partly consumed by the
    # trigger, so judging the stop against it double-counts the same move.
    for k in range(entry_i + 1, i1 + 1):
        if side > 0:
            # trailing stop ratchets up with the best price seen
            if trail is not None and hi[k] > best:
                best = hi[k]
                stop = max(stop, best * (1.0 - trail))
            if lo[k] <= stop:
                return stop, k, "stop"
            if target is not None and hi[k] >= target:
                return target, k, "target"
        else:
            if trail is not None and lo[k] < best:
                best = lo[k]
                stop = min(stop, best * (1.0 + trail))
            if hi[k] >= stop:
                return stop, k, "stop"
            if target is not None and lo[k] <= target:
                return target, k, "target"
    return cl[i1], i1, "close"


def trade(m1: pd.DataFrame, day: dict, entry_i: int, side: int, entry: float,
          stop: float, target, trail, label: str) -> dict | None:
    if not np.isfinite(entry) or not np.isfinite(stop):
        return None
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    px, xi, why = walk(m1, day["i0"], day["i1"], entry_i, side, entry,
                       stop, target, trail)
    gross = side * (px - entry)
    cost = m1["spread"].to_numpy()[entry_i]
    net = gross - cost
    return dict(
        date=pd.Timestamp(day["date"]),
        entry_time=m1["time"].iloc[entry_i],
        exit_time=m1["time"].iloc[xi],
        side=side, entry=entry, exit=px, reason=why,
        r=net / risk, bp=net / entry * 1e4, drag=cost / risk, label=label,
    )


# ── the four strategies ─────────────────────────────────────────────────────

def orb(m1: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """Long once price is 0.15% above the 9:30 open, before 15:30 ET."""
    hi = m1["high"].to_numpy()
    lo = m1["low"].to_numpy()
    op = m1["open"].to_numpy()
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()

    rows = []
    for _, d in days.iterrows():
        ref = d["open930"]
        trigger = ref * 1.0015
        i0, i1 = int(d["i0"]), int(d["i1"])
        # entry window: 9:30 to 15:30
        cand = [k for k in range(i0, i1 + 1)
                if mod[k] <= 15 * 60 + 30 and hi[k] >= trigger]
        if not cand:
            continue
        k = cand[0]
        # stop order at the trigger; if the bar opened through it, fill there.
        entry = max(trigger, op[k])
        r = trade(m1, d, k, +1, entry, entry * (1 - 0.018),
                  entry * (1 + 0.008), None, "ORB")
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


def gap_fade(m1: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """Gap below -0.2% at 9:35 ET, long, TP 1.0%, trailing stop 0.8%."""
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    op = m1["open"].to_numpy()

    prev_close = days["close1600"].shift(1)
    rows = []
    for j, d in days.iterrows():
        if j == 0 or not np.isfinite(prev_close.iloc[j]):
            continue
        i0, i1 = int(d["i0"]), int(d["i1"])
        seg = mod[i0:i1 + 1]
        k935 = i0 + np.searchsorted(seg, 9 * 60 + 35, side="left")
        if k935 > i1:
            continue
        gap = (op[k935] / prev_close.iloc[j] - 1.0) * 100.0
        if gap >= -0.2:
            continue
        entry = op[k935]
        r = trade(m1, d, k935, +1, entry, entry * (1 - 0.008),
                  entry * 1.010, 0.008, "GapFade")
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


def sid_gap(m1: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """9:35-10:05 high; enter on its break, gap below -0.3%, stop 0.7%."""
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    hi = m1["high"].to_numpy()
    op = m1["open"].to_numpy()

    prev_close = days["close1600"].shift(1)
    rows = []
    for j, d in days.iterrows():
        if j == 0 or not np.isfinite(prev_close.iloc[j]):
            continue
        i0, i1 = int(d["i0"]), int(d["i1"])
        seg = mod[i0:i1 + 1]
        a = i0 + np.searchsorted(seg, 9 * 60 + 35, side="left")
        b = i0 + np.searchsorted(seg, 10 * 60 + 5, side="right") - 1
        if a > i1 or b > i1 or b < a:
            continue
        gap = (op[a] / prev_close.iloc[j] - 1.0) * 100.0
        if gap >= -0.3:
            continue
        init_high = hi[a:b + 1].max()
        cand = [k for k in range(b + 1, i1 + 1) if hi[k] >= init_high]
        if not cand:
            continue
        k = cand[0]
        entry = init_high
        r = trade(m1, d, k, +1, entry, entry * (1 - 0.007), None, None, "SidGap")
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


def rebound(m1: pd.DataFrame, days: pd.DataFrame) -> pd.DataFrame:
    """9:35-10:05 high, then a low 0.75% below it, enter 0.4% above that low."""
    t = m1["time"].dt.tz_convert(ET)
    mod = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    hi = m1["high"].to_numpy()
    lo = m1["low"].to_numpy()

    rows = []
    for _, d in days.iterrows():
        i0, i1 = int(d["i0"]), int(d["i1"])
        seg = mod[i0:i1 + 1]
        a = i0 + np.searchsorted(seg, 9 * 60 + 35, side="left")
        b = i0 + np.searchsorted(seg, 10 * 60 + 5, side="right") - 1
        if a > i1 or b > i1 or b < a:
            continue
        init_high = hi[a:b + 1].max()
        floor = init_high * (1 - 0.0075)

        # Causal walk: the low has to be known before the entry can be judged,
        # so the running minimum is updated bar by bar and the trigger is tested
        # against the low known at that bar, never against the whole day's low.
        run_low = np.inf
        armed = False
        k_entry = None
        for k in range(b + 1, i1 + 1):
            if not armed:
                if lo[k] <= floor:
                    armed = True
                run_low = min(run_low, lo[k])
                continue
            if hi[k] >= run_low * 1.004:
                k_entry = k
                break
            run_low = min(run_low, lo[k])
        if k_entry is None:
            continue
        entry = run_low * 1.004
        r = trade(m1, day=d, entry_i=k_entry, side=+1, entry=entry,
                  stop=entry * (1 - 0.0075), target=None, trail=None,
                  label="Rebound")
        if r:
            rows.append(r)
    return pd.DataFrame(rows)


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
        "IS_t": tstat(is_),
        "OOS_n": len(oos), "OOS_mean": oos.mean() if len(oos) else np.nan,
        "OOS_t": tstat(oos),
    }


def day_blocks(df: pd.DataFrame):
    cal = pd.date_range(df["date"].min().normalize(), df["date"].max().normalize(), freq="B")
    grouped = df.groupby(df["date"].dt.normalize())["r"].apply(np.asarray)
    blocks = [grouped.get(d, np.empty(0, float)) for d in cal]
    allr = df["r"].to_numpy(float)
    allr = allr[np.isfinite(allr)]
    info = {"n": len(df), "weekdays": len(cal),
            "per_day": len(df) / len(cal), "mean": float(allr.mean())}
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
    m1 = load_m1(SYM)
    days = session_days(m1)
    print(f"{SYM}: {len(m1):,} M1 bars  {m1['time'].min().date()} -> "
          f"{m1['time'].max().date()}", flush=True)
    print(f"  {len(days):,} cash sessions with a 9:30 open and a 16:00 close, "
          f"median spread {m1['spread'].median():.2f} index pts", flush=True)

    cells = {}
    for name, fn in (("ORB", orb), ("GapFade", gap_fade),
                     ("SidGap", sid_gap), ("Rebound", rebound)):
        tr = fn(m1, days)
        cells[name] = tr
        print(f"  {name:<9} {len(tr):>5} trades", flush=True)

    print()
    print("=" * 116)
    print("ssrn-2488539  Donninger — four simple intraday rules on SPX500 CFD")
    print("UNFILTERED. The paper's IVTS = VIX/VXV gate needs CBOE data that is not")
    print("on any chart and not in this terminal. Not a replication of his numbers.")
    print("=" * 116)
    print(f"{'strategy':<12}{'n':>6}{'/yr':>6}{'meanR':>8}{'t':>7}{'win':>7}"
          f"{'drag':>7}{'bp':>8}{'OOS n':>7}{'OOS R':>8}{'OOS t':>7}   verdict")
    print("-" * 116)
    rows = []
    for name, tr in cells.items():
        s = summarise(tr, name)
        rows.append((name, s, tr))
        if s["n"] == 0:
            print(f"{name:<12}{'0':>6}   NO TRADES")
            continue
        print(f"{name:<12}{s['n']:>6}{s['per_yr']:>6.0f}{s['meanR']:>8.3f}"
              f"{s['t']:>7.2f}{s['win']*100:>6.1f}%{s['drag']*100:>6.1f}%"
              f"{s['bp']:>8.2f}{s['OOS_n']:>7}{s['OOS_mean']:>8.3f}"
              f"{s['OOS_t']:>7.2f}   {gate(s)}")

    # exit-reason mix, so a target-heavy result is visible
    print()
    print("exit mix")
    for name, tr in cells.items():
        if tr.empty:
            continue
        mix = tr["reason"].value_counts(normalize=True).mul(100).round(1)
        print(f"  {name:<10} " + "  ".join(f"{k} {v:.0f}%" for k, v in mix.items()))

    print()
    print("=" * 116)
    print("PROP ARITHMETIC — strategies with mean R > 0")
    print("=" * 116)
    any_ = False
    for name, s, tr in rows:
        if s["n"] == 0 or not (s["meanR"] > 0 and s["n"] >= 100):
            continue
        any_ = True
        mat, info = day_blocks(tr)
        print(f"\n{name}   n {s['n']:,}  mean {s['meanR']:+.3f}R  t {s['t']:.2f}  "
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
    for name, tr in cells.items():
        if tr.empty:
            continue
        x = tr.copy()
        x["cell"] = name
        allt.append(x)
    if allt:
        pd.concat(allt).to_csv(HERE / "165_donninger_trades.csv", index=False)
        print("\nper-trade tape -> 165_donninger_trades.csv")


if __name__ == "__main__":
    main()
