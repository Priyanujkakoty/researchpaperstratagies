# Research-paper strategies — prop-firm screening

Every strategy in this repo comes from a published paper. Rules are implemented as
the authors wrote them, then screened against a fixed set of gates for viability on
a funded prop account (AquaFunded 2 Step Pro, $5k).

Nothing here is a profit claim. Two of the four papers tested produce a negative
expectancy on broker data, and one produces a positive result too thin to certify.
That is the finding, not a failure of the process.

## Data

Broker tape from a live AquaFunded MT5 terminal, not from the paper's source.

- M1 OHLC + tick volume + per-bar spread, `brk_<SYMBOL>_M1V.csv`
- Timestamps are server time and the broker observes Europe/Athens DST, so every
  loader does `tz_convert("Europe/Athens") -> tz_convert("UTC")`. A fixed offset
  is wrong twice a year and silently poisons the whole test.
- Spread is charged once per round turn, from the entry bar's own spread column.
- Instruments: XAUUSD, EURUSD, USDJPY. 2022-01-03 → 2026-11-30.

## Gates

A cell passes only if all of these hold:

| Gate | Threshold | Why |
|---|---|---|
| Trades per year | ≥ 8 | fewer cannot pay for the evaluation window |
| In-sample mean R | > 0 | |
| Out-of-sample mean R | > 0 | |
| Out-of-sample t | ≥ 1.5 | |
| Out-of-sample n | ≥ 40 | |
| Spread drag | ≤ 10% of stop | above this the cost eats the edge |

In-sample ends 2024-12-31. Out-of-sample starts 2025-01-01 and is never touched
before a candidate is built.

Parameter discipline: a 3×3 grid maximum, the whole surface reported, and any
non-monotone result or single-cell edge is a fail.

## Papers

| SSRN | Title | Status |
|---|---|---|
| 2440866 | Gao, Han, Li & Zhou — *Market Intraday Momentum* | **Dead.** 6 cells, all fail. |
| 3362142 | Caporale & Plastun — *Price Overreactions in the Forex* | **Alive on USDJPY, underpowered.** |
| 7545710 | Wang et al. — *Volume-Price-Adjusted MACD* | **Dead.** One unstable gold cell. |
| 4824172 | *Beat the Market* — noise-area intraday momentum | **Dead.** 12 cells, 0 pass. |
| 4631351 | *VWAP Holy Grail* | **Dead.** Structural: the stop is 2 bars of noise. |

Screened and rejected without a backtest, reasons in `papers/`:

- `1259661` monthly FX momentum — ~3 trades/yr, fails the frequency gate
- `2488539` Donninger ORB + IVTS — ORB re-skin; author's own conclusion is that
  published intraday strategies do not work as advertised
- `2419243` ANANTA — needs interest-rate differentials, not on a chart
- `3693753` G10 ML ensemble — no MQL5 built-ins path
- `2198816` RavenPack sentiment — proprietary data, unobtainable
- `3396597` Evans front-running — microstructure theory, not a strategy
- `4771108` cointegration pairs — implementable but multi-instrument and needs
  rolling OLS; held, not tested

## Results

### ssrn-2440866 — Market Intraday Momentum

`r1 = price(10:00 ET) / close(prev 16:00 ET) − 1`, enter at 15:30 ET on `sign(r1)`,
exit 16:00 ET. Zero parameters.

| Cell | n | /yr | meanR | t | bp | OOS t |
|---|---|---|---|---|---|---|
| XAUUSD r1 | 995 | 205 | −0.005 | −1.53 | −0.88 | **−2.18** |
| EURUSD r1 | 1,003 | 207 | +0.001 | 0.31 | +0.07 | 0.33 |
| USDJPY r1 | 1,006 | 207 | −0.001 | −0.27 | −0.10 | 0.01 |

Mean R is ±0.005 across 6,500 trades. Gold is significantly negative out of sample.
The mechanism the authors describe — institutional rebalancing and late-informed
flow into the closing auction — is an equity-close phenomenon. FX and gold have no
equivalent auction, so there is nothing for the signal to exploit.

### ssrn-3362142 — Price Overreactions

`R_i = (Close_i/Open_i − 1)×100`; positive overreaction when
`R_i > μ_n + 2σ_n`, negative when `R_i < μ_n − 2σ_n`. Strategy 1 trades with the
overreaction from the trigger hour to the day's close.

The lookback `n` is **never stated in the paper**. Tested at 10, 20 and 30, all
reported. `k = 2` is stated.

Pooled across both signs, which is how it would actually be traded:

| Config | n | meanR | t | win | OOS n | OOS R | OOS t |
|---|---|---|---|---|---|---|---|
| **USDJPY n=10 S1** | 87 | **+0.272** | **2.51** | 63% | 31 | +0.384 | 1.45 |
| USDJPY n=10 S2 | 67 | +0.156 | 2.87 | 69% | 24 | +0.164 | 1.69 |
| USDJPY n=20 S2 | 44 | +0.188 | 2.45 | 66% | 15 | +0.310 | 2.08 |
| XAUUSD n=30 neg S1 | 16 | +0.601 | 3.99 | 88% | 8 | +0.764 | 2.88 |

USDJPY n=10 S1 by year: 2022 +0.160 · 2023 +0.394 · 2024 +0.128 · 2025 +0.054 ·
2026 +0.785. Five positive years of five.

Checked for a trend artifact and it is not one: sides are balanced 172 long / 170
short, both positive (+0.214 / +0.273), and USDJPY's drift over the window is only
+5.3%/yr against 0.58% daily sd. Symmetric, which is what a real overreaction
effect looks like.

It fails only `OOS n ≥ 40` with 31 trades. At 8–13 trades/yr over a 23-month
out-of-sample window, 40 is arithmetically unreachable. That is a gate problem,
not a strategy failure. 16 years of USDJPY M1 sits on disk; extending the
in-sample back to 2010 is the next step and has not been run.

### ssrn-7545710 — VP-MACD

Unreviewed preprint. Three rules missing: the rolling window `n` (used 20), the
exact STD definition, and the sell-side condition. `δ` is tuned per index over an
11-value grid, which is outside the 3-cell discipline; fixed at 0.90 with 0.86 and
0.94 as sensitivity.

| Cell | n | /yr | meanR | t | OOS t |
|---|---|---|---|---|---|
| XAUUSD δ=0.94 | 70 | 16 | +0.808 | 1.54 | 1.68 |
| XAUUSD δ=0.90 | 68 | 15 | +0.502 | 1.06 | 1.31 |
| EURUSD δ=0.90 | 91 | 20 | +0.295 | 1.06 | 0.93 |
| USDJPY δ=0.90 | 83 | 18 | −0.480 | −1.25 | −0.83 |

Gold δ=0.94 is the only cell reaching t ≥ 1.5 and it is not stable: 2022 +0.298 ·
2023 +1.163 · **2024 −0.756** · 2025 +3.062 · 2026 +0.496. The out-of-sample mean
of +2.1R is carried by 2025's 15 trades.

### ssrn-4824172 — noise-area intraday momentum

12 cells (3 symbols × 2 sessions × 2 stops), 0 pass. Gold US-session with a band
stop was the best: n 846, +0.089R, t 2.20, 5/5 positive years, but OOS t only 1.08.
EURUSD flat in every cell. USDJPY inconsistent. Also carries a −5.07R tail from
the unbounded opposite-band stop, and failDaily 10.79%.

### ssrn-4631351 — VWAP Holy Grail

As published it takes 5,400–6,800 trades/yr because the VWAP stop is a 3-minute
hair. Gross edge is −0.12 to +0.06 bp/trade against 0.19–0.57 bp spread. All six
cells negative, Sharpe −2.0 to −3.9. Zero-spread gold still loses 7%/yr. A
one-trade-per-session probe fails too: median risk at entry is 2 bars of noise,
drag 88–120%, so the system has no definable R and cannot be sized against a daily
loss limit. The failure is structural, not parametric.

## R unit

MIM and OVR hold to a fixed clock with no stop, so R is undefined from the rules
alone and a prop account cannot size a trade without one. Risk here is ATR(14) of
the daily bar at entry, read from completed days only. That is a sizing
convention applied identically to every paper, not a strategy modification. Every
result is also reported in basis points so the edge can be judged independently of
the convention.

## Layout

```
papers/       extracted text of every paper screened
strategies/   implementations, one file per paper or paper family
harness/      dry-run checks that run before any real backtest
analysis/     post-hoc reads on saved trade tapes
results/      per-trade tapes (gzip where large) and annual return tables
tools/        PDF extraction
```

## Reproducing

```bash
python harness/160_dry_run.py    # exercises every path on a slice, checks hand-worked cases
python strategies/159_paper_tests.py
```

`160_dry_run.py` exists because four bugs were found by it and not by the real run:
a day-index misalignment in the ATR join, a `datetime64[us]` unit mismatch, a lost
timezone, and a `DatetimeIndex` silently aligning as an index instead of a column.
Run it first.

## Bugs this codebase has hit more than once

Recorded because they recur:

1. Comparing a daily bar index to an M1/M15 row index in a busy-day guard.
2. Risk denominators that collapse to zero at entry (VWAP distance, band distance).
   Guard every `risk > 0` and measure in basis points first.
3. A `DatetimeIndex` inside a DataFrame constructor dict is treated as an index,
   not a column, and misaligns silently. Assign it after construction.

## Not modelled

- Commission ($7/lot round turn) — modelled in some earlier runs, not in these
- Swap — material for index CFDs held overnight
- Slippage beyond the quoted spread
