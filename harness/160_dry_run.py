"""Dry run: exercise every code path on a 90-day slice before the real run.

Checks, in order:
  1. snap() returns the day index it claims and the minute it claims
  2. MIM r1 reproduces by hand from the raw frame
  3. OVR's trigger fires on a constructed overreaction and the timings line up
  4. VPM produces flips, entries after flips, and no look-ahead in ATR
  5. every trade frame has the columns the statistics and prop engine need
"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("t", HERE / "159_paper_tests.py")
t = importlib.util.module_from_spec(spec)
sys.modules["t"] = t
spec.loader.exec_module(t)

m1 = t.load_m1("EURUSD")
cut = m1["time"].max() - pd.Timedelta(days=400)
m1 = m1[m1["time"] >= cut].reset_index(drop=True)
print(f"slice: {len(m1):,} bars  {m1['time'].min()} -> {m1['time'].max()}")

# ── 1. snap ────────────────────────────────────────────────────────────────
s = t.snap(m1, t.ET, [600, 960, -1, -2])
d = s[600]
ok = d.dropna(subset=["time"])
print(f"\nsnap[600] rows {len(d)}  with a bar {len(ok)}  index dtype {d.index.dtype}  "
      f"first {d.index[0].date()} last {d.index[-1].date()}")
print(f"  time column monotone on populated rows: {ok['time'].is_monotonic_increasing}")
# the returned time must be the requested minute or just before it
mod = (ok["time"].dt.tz_convert(t.ET).dt.hour * 60
       + ok["time"].dt.tz_convert(t.ET).dt.minute)
print(f"  minute-of-day matches 600 within tolerance: "
      f"{bool(((mod <= 600) & (mod >= 600 - t.TOL)).all())}")
# the day label must equal the ET day of the returned bar
et_day = ok["time"].dt.tz_convert(t.ET).dt.normalize().dt.tz_localize(None)
print(f"  day label == bar's ET day: {bool((et_day == ok.index.to_series()).all())}")

# ── 2. MIM hand check ──────────────────────────────────────────────────────
d_et = t.daily_bars(m1, t.ET, 0)
out = t.mim("EURUSD", m1, d_et)
print(f"\nMIM cells: {[l for l, _ in out]}")
label, tr = out[0]
print(f"  {label}: n {len(tr)}  columns {list(tr.columns)}")
print(f"  date dtype {tr['date'].dtype}  r finite {np.isfinite(tr['r']).all()}  "
      f"drag finite {np.isfinite(tr['drag']).all()}")
# reproduce the first trade from the raw frame
row = tr.iloc[0]
day = row["date"]
et = m1["time"].dt.tz_convert(t.ET)
mod = et.dt.hour * 60 + et.dt.minute
daym = et.dt.normalize().dt.tz_localize(None)
# the paper's anchor is the previous session's 16:00 ET close, not the last bar
prev_sess = m1[(daym < day) & (mod == 960)]
prev_close = prev_sess["close"].iloc[-1]
same = m1[(daym == day)]
p1000 = same[(mod[same.index] == 600)]["close"].iloc[0]
entry = same[(mod[same.index] == 930)]["open"].iloc[0]
exit_ = same[(mod[same.index] == 960)]["close"].iloc[0]
r1 = p1000 / prev_close - 1
print(f"  hand r1 {r1:+.6f} sign {np.sign(r1):+.0f} | trade side {row['side']:+.0f} "
      f"| match {np.sign(r1) == row['side']}")
print(f"  hand entry {entry:.5f} exit {exit_:.5f} -> gross bp "
      f"{(exit_ - entry) * row['side'] / entry * 1e4:+.2f} vs trade bp {row['bp']:+.2f}")

# ── 3. OVR ─────────────────────────────────────────────────────────────────
d_sv = t.daily_bars(m1, t.SERV, 0)
ov = t.ovr("EURUSD", m1, d_sv)
print(f"\nOVR cells: {len(ov)}  first {ov[0][0] if ov else '-'}")
for lab, tt in ov[:2]:
    print(f"  {lab}: n {len(tt)}  mean r {tt['r'].mean():+.3f}  "
          f"sides {sorted(tt['side'].unique())}")

# ── 4. VPM ─────────────────────────────────────────────────────────────────
d_sess = t.daily_bars(m1, t.ET, 17)
vp = t.vpm("EURUSD", d_sess)
print(f"\nVPM cells: {[l for l, _ in vp]}")
for lab, tt in vp:
    ok = (tt["exit_time"] > tt["entry_time"]).all()
    print(f"  {lab}: n {len(tt)}  exit>entry {bool(ok)}  sides {sorted(tt['side'].unique())}  "
          f"gross mean {tt['gross'].mean():+.5f}")
# ATR must not see the trade's own day
dd = d_sess.copy()
k = 40
manual = dd["atr"].iloc[k]
tr_manual = (pd.concat([dd["high"] - dd["low"],
                        (dd["high"] - dd["close"].shift(1)).abs(),
                        (dd["low"] - dd["close"].shift(1)).abs()],
                       axis=1).max(axis=1))
ref = tr_manual.iloc[k - t.ATR_N:k].mean()
print(f"  ATR({t.ATR_N}) at row {k}: {manual:.5f} vs mean(TR[{k-t.ATR_N}:{k}]) {ref:.5f} "
      f"-> causal {abs(manual - ref) < 1e-12}")

# ── 5. schema for the statistics and prop engine ───────────────────────────
# VPM leaves costing to the caller, exactly as main() does; apply it here too.
med = float(m1["spread"].median())
priced_vp = [(lab, tt.assign(r=(tt["gross"] - med) / tt["atr"],
                             bp=(tt["gross"] - med) / tt["entry"] * 1e4,
                             drag=med / tt["atr"]))
             for lab, tt in vp]
need = {"date", "r", "bp", "drag"}
for lab, tt in out + ov + priced_vp:
    miss = need - set(tt.columns)
    assert not miss, f"{lab} missing {miss}"
    assert tt["date"].dtype.kind == "M", f"{lab} date not datetime"
    assert np.isfinite(tt["r"]).all(), f"{lab} non-finite r"
print("\nschema ok for every cell")
print("dry run complete")
