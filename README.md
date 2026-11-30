# Research-paper strategies — prop-firm screening

Every strategy in this repo comes from a published paper. Rules are implemented as
the authors wrote them, then screened against a fixed set of gates for viability on
a funded prop account (AquaFunded 2 Step Pro, $5k).

**13 papers, 14 distinct strategies, 122 parameter cells.**

**72 of the 122 cells were profitable.** 52 were positive in both in-sample and
out-of-sample, 11 cleared OOS t ≥ 1.5, and 10 cleared a 25% prop pass rate. That
is the answer to "did any of them make money" and it is yes.

None of them beats the incumbent S2+S4 on the metric that matters. The two cells
that come closest on pass rate (42%) get there with a 52–54% daily-limit breach
rate — a race between the target and the daily limit, not an edge. S2+S4 never
breaches the daily limit in 10,000 simulated paths. Reasoning in
[FINDINGS.md](FINDINGS.md); the narrow profit question in
[`strategies/169_profit_tally.py`](strategies/169_profit_tally.py).

## Read it as an Obsidian vault

This folder is a vault. Open it in Obsidian and start at **`Home.md`** — every
paper, concept and strategy is a linked note, and the raw text of each paper sits
beside its note in `papers/`.

```
Home.md                    the hub — start here
Concepts/                  gate, R unit, prop arithmetic, spread drag, bugs, data
papers/                    one note per paper, beside that paper's .txt
strategies/                the code, plus S2.md and S4.md for the live book
Journal/                   dated run notes
```

The `.obsidian/` folder carries the graph colour groups and editor settings, so
the vault looks the same on a fresh clone.

> [!note] `Papers/` and `papers/` are the same folder
> Windows is case-insensitive, so each paper's note sits next to its own source
> `.txt` rather than in a parallel tree. One place per paper.

## Data

Broker tape from a live AquaFunded MT5 terminal, not from the paper's source.

- M1 OHLC + tick volume + per-bar spread, `brk_<SYMBOL>_M1V.csv`
- D1 OHLC + per-bar spread, `brk_<SYMBOL>_D1.csv`
- Timestamps are server time and the broker observes Europe/Athens DST, so every
  loader does `tz_convert("Europe/Athens") -> tz_convert("UTC")`. A fixed offset
  is wrong twice a year and silently poisons the whole test.
- Spread is charged once per round turn, from the entry bar's own spread column.
- **The D1 spread column is in points, not price.** It must be multiplied by the
  symbol's point size. Skipping this inflates costs by five orders of magnitude.
- M1 instruments: XAUUSD, EURUSD, USDJPY, AUDUSD, EURJPY, USDCAD, SPX500.
- D1 instruments: EURUSD, GBPUSD, USDCHF, USDJPY, USDCAD, AUDUSD, NZDUSD.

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
| Prop pass rate | ≥ 25% | the statistical gates are not the objective |

In-sample ends 2024-12-31. Out-of-sample starts 2025-01-01 and is never touched
before a candidate is built.

The prop gate was added late, and it matters. Three cells clear every statistical
gate while sitting at a 0.02% to 4% probability of reaching the profit target
before a breach. A rule can be positive, significant, and still nowhere near
useful. The incumbent S2+S4 sits at 53.8%, so a quarter of that is the floor.

Parameter discipline: a 3×3 grid maximum, the whole surface reported, and any
non-monotone result or single-cell edge is a fail.

## Papers

| SSRN | Title | Status |
|---|---|---|
| 4771108 | Lemishko & Landi — *Cointegration-Based Strategies in Forex Pairs Trading* | **Dead.** EG-gated book loses at 2 bp. Always-trade book has one nominal pass, rejected. |
| 3362142 | Caporale & Plastun — *Price Overreactions in the Forex* | **Alive on USDJPY, underpowered.** Best cell in the whole batch. |
| 4824172 | Zarattini, Aziz & Barbon — *Beat the Market* | **Dead.** 12 cells, 0 pass. |
| 4631351 | Zarattini, Aziz & Barbon — *VWAP Holy Grail* | **Dead, structurally.** The stop is 2 bars of noise. |
| 2440866 | Gao, Han, Li & Zhou — *Market Intraday Momentum* | **Dead.** 6 cells, all fail. |
| 7545710 | Wang et al. — *Volume-Price-Adjusted MACD* | **Dead.** One unstable gold cell. |
| 2488539 | Donninger — *An investigation of simple Intraday Trading Strategies* | **Dead.** Four rules, all long beta. |
| 1259661 | Harris, Stoja & Yilmaz — *Low Frequency Momentum* | **Dead.** −0.018R pooled, t −0.63. |
| 4729284 | Zarattini, Barbon & Aziz — *A Profitable Day Trading Strategy* | **Dead.** Mechanics only; screener not reproducible. |
| 4879527 | Zarattini & Stamatoudis — *The Power Of Price Action Reading* | **Blocked.** Needs 6% stock gaps + pre-market volume. |
| 2198816 | — | **Blocked.** Needs RavenPack proprietary sentiment. |
| 2419243 | ANANTA | **Blocked.** Needs interest-rate differentials. |
| 3693753 | Agrawal et al. — *Short-term Trading strategy on G10* | **Blocked and disqualified.** Needs LIBOR; models selected on the test set. |
| 3396597 | Evans — *Front-Running and Collusion in Forex Trading* | **Not a strategy paper.** Microstructure theory. |

## Results

Full 122-cell table in [`results/168_all_results.csv`](results/168_all_results.csv).
Per-paper detail in [FINDINGS.md](FINDINGS.md).

### ssrn-4771108 — Cointegration pairs

7 USD crosses inverted to XXXUSD, 21 unordered pairs, log prices, rolling 257-day
train / 21-day test advancing 21, Engle-Granger screen at 5% on both OLS
orientations keeping the more negative residual ADF, `z = (spread − μ)/σ`, enter
outside `|z| = λ`, signals lagged 2 days, equal-notional legs, cost grid
{0, 1, 2, 5} bp.

**The paper never states the exit.** Three readings are run and reported: cross
through zero, return inside the band, and hold to the window end. The first two
are near-identical, which is what a persistent-position reading implies.

The screen works exactly as described — 19.8% of 3,990 pair-windows accept — and
the book still loses money:

| Cell | n | /yr | meanR | t | drag | OOS t |
|---|---|---|---|---|---|---|
| coint λ=3 cross0 | 173 | 11 | +0.236 | 0.97 | 4.1% | 1.02 |
| coint λ=1 cross0 | 1,051 | 69 | −0.038 | −0.34 | 5.1% | −0.70 |
| coint λ=2 cross0 | 446 | 29 | −0.181 | −1.22 | 4.6% | 1.43 |
| simple λ=3 cross0 | 876 | 57 | +0.120 | 1.29 | 5.0% | **2.05** |

`simple λ=3` is the only nominal pass in the batch. It is rejected: IS t 0.84
over fourteen years, non-monotone in λ, and it contradicts the paper's own claim
that the EG filter is the entire edge. Reasoning in FINDINGS.md.

### ssrn-3362142 — Price Overreactions

`R_i = (Close_i/Open_i − 1)×100`; positive overreaction when
`R_i > μ_n + 2σ_n`, negative when `R_i < μ_n − 2σ_n`. Strategy 1 trades with the
overreaction from the trigger hour to the day's close.

The lookback `n` is **never stated in the paper**. Tested at 10, 20 and 30, all
reported. `k = 2` is stated. All five of the paper's pairs are now tested.

| Config | n | meanR | t | win | OOS n | OOS R | OOS t |
|---|---|---|---|---|---|---|---|
| **USDJPY n=10 S1** | 87 | **+0.272** | **2.51** | 63% | 31 | +0.384 | 1.45 |
| USDJPY n=20 S2 | 44 | +0.188 | 2.45 | 66% | 15 | +0.310 | 2.08 |
| XAUUSD n=30 neg S1 | 16 | +0.601 | 3.99 | 88% | 8 | +0.764 | 2.88 |
| AUDUSD n=10 S2 | 67 | +0.122 | 2.07 | 60% | 27 | +0.040 | 0.54 |
| EURJPY n=20 S2 | 57 | +0.056 | 1.05 | 60% | 19 | +0.004 | 0.04 |
| USDCAD n=10 S2 | 60 | +0.042 | 0.99 | 55% | 24 | +0.003 | 0.03 |

The effect is **USDJPY and gold, not a general FX phenomenon.** The three pairs
added in this batch are flat. Pooled across all three new pairs, n=20 S2 reaches
t 2.63 in-sample and 0.28 out-of-sample — the in-sample number is the paper's
effect appearing in a subset, not a transferable edge.

USDJPY n=10 S1 by year: 2022 +0.160 · 2023 +0.394 · 2024 +0.128 · 2025 +0.054 ·
2026 +0.785. Five positive years of five. Sides balanced 172 long / 170 short,
both positive (+0.214 / +0.273); USDJPY's drift over the window is only +5.3%/yr
against 0.58% daily sd. Symmetric, which is what a real overreaction looks like.

It fails only `OOS n ≥ 40` with 31 trades. At 8–13 trades/yr over a 23-month
out-of-sample window, 40 is arithmetically unreachable.

### ssrn-2488539 — Donninger's four intraday rules

ORB (Holmberg), Gap-Fade-In (Andrews), Sid-Gap (Bhatia), Rebound. Every one is
gated on `IVTS = VIX/VXV`, which is not on any chart and not in this terminal, so
all four are run **unfiltered** and the results are not a replication.

| Strategy | n | /yr | meanR | t | excess over buy-hold | t(excess) | prop% |
|---|---|---|---|---|---|---|---|
| GapFade | 709 | 73 | +0.036 | 1.38 | +0.031 | 1.02 | 1.01 |
| SidGap | 506 | 52 | +0.024 | 0.52 | +0.019 | 0.39 | 2.13 |
| ORB | 1,801 | 186 | +0.011 | 1.47 | +0.006 | 0.36 | 0.02 |
| Rebound | 499 | 52 | −0.023 | −0.52 | −0.028 | −0.60 | — |

All four are long-only. The control is long the 9:30 open and flat the 16:00
close every session, which returns +0.0051R with +1.03%/yr on notional. **None of
the four adds anything to that.** Two of them clear the statistical gate purely
because 186 and 73 trades a year make a small mean look precise.

### ssrn-4729284 — 5-minute ORB

The rule is fully mechanical: first 5-min candle sets direction, stop order at its
high or low, stop at 10% of 14-day ATR, exit at the bell. The US-equity screener
is not reproducible, so this tests the mechanics on SPX500.

| Version | n | meanR | t | OOS t |
|---|---|---|---|---|
| as written | 1,914 | −0.071 | −1.08 | −0.06 |
| reversed | 1,441 | +0.012 | 0.17 | 0.57 |
| long only | 1,855 | −0.044 | −0.71 | 0.46 |
| short only | 1,797 | −0.012 | −0.17 | 0.30 |

The paper's central claim is that the direction filter is what makes it work.
Reversing it is *better* (Welch t −0.84). The filter adds nothing.

### ssrn-1259661 — HP-filter low-frequency momentum

`λ = 100 × frequency² = 14,400` monthly, recursive re-estimation, MA(1,2) on the
trend. The cleanest specification in the batch: one parameter, no discretion.

| Cell | n | /yr | meanR | t | OOS t |
|---|---|---|---|---|---|
| pooled | 2,351 | 66 | −0.018 | −0.63 | −1.08 |
| JPY | 426 | 12 | +0.032 | 0.46 | 0.38 |
| EUR | 138 | 12 | −0.165 | −1.50 | −1.54 |

SEK and NOK are not listed by this broker, so 7 of 9 currencies are tested. Carry
is absent — no money-market series is available — which understates the paper's
rule, since carry is a large part of a monthly FX return. Costs are charged
anyway, against the paper's explicit assumption that they are negligible.

A monthly rule cannot reach 8 trades/yr, so this fails the frequency gate by
construction and is reported for completeness.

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

### ssrn-2440866 — Market Intraday Momentum

`r1 = price(10:00 ET) / close(prev 16:00 ET) − 1`, enter at 15:30 ET on `sign(r1)`,
exit 16:00 ET. Zero parameters.

| Cell | n | /yr | meanR | t | OOS t |
|---|---|---|---|---|---|
| XAUUSD r1 | 995 | 205 | −0.005 | −1.53 | **−2.18** |
| EURUSD r1 | 1,003 | 207 | +0.001 | 0.31 | 0.33 |
| USDJPY r1 | 1,006 | 207 | −0.001 | −0.27 | 0.01 |

Mean R is ±0.005 across 6,500 trades. Gold is significantly negative out of
sample. The mechanism the authors describe — institutional rebalancing and
late-informed flow into the closing auction — is an equity-close phenomenon. FX
and gold have no equivalent auction.

### ssrn-7545710 — VP-MACD

Unreviewed preprint. Three rules missing: the rolling window `n` (used 20), the
exact STD definition, and the sell-side condition. `δ` is tuned per index over an
11-value grid, outside the 3-cell discipline; fixed at 0.90 with 0.86 and 0.94 as
sensitivity.

| Cell | n | /yr | meanR | t | OOS t |
|---|---|---|---|---|---|
| XAUUSD δ=0.94 | 70 | 16 | +0.808 | 1.54 | 1.68 |
| XAUUSD δ=0.90 | 68 | 15 | +0.502 | 1.06 | 1.31 |
| EURUSD δ=0.90 | 91 | 20 | +0.295 | 1.06 | 0.93 |
| USDJPY δ=0.90 | 83 | 18 | −0.480 | −1.25 | −0.83 |

Gold δ=0.94 is the only cell reaching t ≥ 1.5 and it is not stable: 2022 +0.298 ·
2023 +1.163 · **2024 −0.756** · 2025 +3.062 · 2026 +0.496. The out-of-sample mean
of +2.1R is carried by 2025's 15 trades.

## R unit

Where a paper defines a stop, R comes from the rules themselves. Where it does
not — MIM, OVR, HP momentum, cointegration pairs — R is the trade's net return
divided by ATR(14) of the series being traded, read from completed periods only.
That is a sizing convention applied identically to every paper, not a strategy
modification. Every result is also reported in basis points so the edge can be
judged independently of the convention.

## Layout

```
papers/       extracted text of every paper screened
strategies/   implementations, one file per paper or paper family
harness/      dry-run checks that run before any real backtest
analysis/     post-hoc reads on saved trade tapes
results/      per-trade tapes (gzip where large) and result tables
tools/        PDF extraction
FINDINGS.md   what the whole batch established
```

## Reproducing

```bash
python harness/160_dry_run.py            # exercises every path, checks hand-worked cases
python strategies/159_paper_tests.py     # MIM, OVR, VPM
python strategies/163_pairs_coint.py     # cointegration pairs, 12 cells
python strategies/164_ovr_newpairs.py    # overreaction on the 3 remaining pairs
python strategies/165_donninger.py       # Donninger's four rules
python strategies/165b_donninger_control.py  # the buy-and-hold control
python strategies/166_hp_momentum.py     # HP-filter low-frequency momentum
python strategies/167_orb5_spx.py        # 5-minute ORB mechanics
python strategies/168_summary.py         # every cell against one gate
python strategies/169_profit_tally.py    # did any of them make money, and how they fail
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
4. Column-name collisions when both orientations of a pair are mapped by their
   first three characters — `USDCHF`, `USDJPY` and `USDCAD` all become `USD`.
5. Spread columns in points treated as price. Check the magnitude before
   believing any drag number.
6. An ATR series cut at the training boundary while trades live in the test
   window, so every trade has a NaN risk unit and silently vanishes.
7. A rebound or pullback trigger computed from the whole day's extreme instead of
   the running extreme, which is lookahead.
8. `adfuller` returning a tuple whose length depends on its arguments, so an
   unpack of `stat, p, _, _, crit, _` is positional luck. Pass `result_object=False`.

## Not modelled

- Commission ($7/lot round turn) — modelled in some earlier runs, not in these
- Swap — material for index CFDs held overnight
- Slippage beyond the quoted spread
- Carry on any FX strategy — no money-market series is available, which
  understates 1259661 and the cointegration book
