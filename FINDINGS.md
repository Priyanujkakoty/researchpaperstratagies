# Every paper strategy tested — results

13 unique SSRN papers on disk. 14 distinct strategies. 122 parameter cells.

## Did any of them make money? Yes.

| | |
|---|---|
| cells tested | 122 |
| positive full-sample mean R | **72** |
| positive in-sample **and** out-of-sample | **52** |
| ... and OOS t ≥ 1.5 | 11 |
| ... and prop pass rate ≥ 25% | 10 |

Most of them were profitable. That was never the question. The question was
whether the profit was reliable enough to run on a funded account, and that is a
different bar. `169_profit_tally.py` reports the narrow question on its own.

The cells worth looking at:

| Paper | Strategy | /yr | mean R | IS R | OOS R | OOS t | Prop pass |
|---|---|---|---|---|---|---|---|
| 4771108 | simple pairs λ=2 | 164 | +0.078 | +0.085 | +0.035 | 0.23 | **42.3%** |
| 4771108 | simple pairs λ=3 | 57 | +0.120 | +0.085 | +0.428 | 2.05 | 27.3% |
| 4824172 | noise area XAUUSD US band | 175 | +0.089 | +0.108 | +0.058 | 1.08 | 24.4% |
| 4824172 | noise area USDJPY London | 176 | +0.067 | +0.081 | +0.045 | 0.90 | 17.7% |
| 3362142 | XAUUSD VPM δ=0.90 | 15 | +0.502 | +0.052 | +1.581 | 1.31 | 8.8% |
| 3362142 | USDJPY OVR n=10 S1 | 19 | +0.272 | +0.212 | +0.533 | 1.45 | — |
| 4771108 | coint pairs λ=3 | 11 | +0.236 | +0.192 | +0.615 | 1.02 | 5.2% |

## Why none of them beats the incumbent

Two cells reach a 42% prop pass rate, close to S2+S4's 53.8%. Then you look at
*how* they fail:

```
                          pass   failDD   failDaily   timeout   full t
simple pairs λ=2          42.3     3.9       52.4        1.3      1.20
simple pairs λ=1          42.1     4.3       53.6        0.0      2.07
simple pairs λ=3          27.3     2.0       34.2       36.4      1.29
S2 + S4 (incumbent)       53.8    39.5        0.00       6.8      1.85
```

A 52–54% daily-limit breach rate is not an edge. It is a race: the account
either reaches +10% or blows the daily limit, and it blows the daily limit first
about half the time. S2+S4 breaches the daily limit in **zero** of 10,000
simulated paths, because it risks 0.75% and its worst day is bounded. That is
the entire difference, and it is the difference between a strategy you can run
for twelve months and one that is a coin flip with a payout.

Evaluation frame: AquaFunded 2 Step Pro $5,000. Gate: ≥8 trades/pair/yr,
IS mean R > 0 (to 2024-12-31), OOS mean R > 0 (from 2025-01-01), OOS t ≥ 1.5,
OOS n ≥ 40, spread drag ≤ 10% of R, and prop pass rate ≥ 25% at 1.00% risk.
Every rule is charged the broker's own per-bar spread. Nothing is optimised.

## Coverage

| Paper | Author | Strategy | Status |
|---|---|---|---|
| 4771108 | Lemishko & Landi | Cointegration pairs, EG-gated | Tested — dead |
| 4771108 | Lemishko & Landi | Cointegration pairs, always-trade | Tested — 1 nominal pass, rejected |
| 3362142 | Caporale & Plastun | Price overreaction, 5 pairs × 3 lookbacks × 2 signs × 2 rules | Tested — best is USDJPY, underpowered |
| 3362142 | Caporale & Plastun | Volatility persistence momentum | Tested — dead |
| 3362142 | Caporale & Plastun | Market intraday momentum | Tested — dead |
| 4824172 | Zarattini, Aziz, Barbon | Noise-area intraday momentum | Tested — dead |
| 4631351 | Zarattini, Aziz, Barbon | VWAP trend | Tested — dead, structurally |
| 2488539 | Donninger | ORB, Gap-Fade-In, Sid-Gap, Rebound | Tested unfiltered — all long beta |
| 1259661 | Harris, Stoja, Yilmaz | HP-filter low-frequency momentum | Tested — dead |
| 4729284 | Zarattini, Barbon, Aziz | 5-minute ORB | Mechanics tested on SPX500 — dead |
| 4879527 | Zarattini, Stamatoudis | Price action on overnight gaps | **Blocked** — needs 6% stock gaps + pre-market volume |
| 2198816 | — | Sentiment | **Blocked** — needs RavenPack |
| 2419243 | — | Carry / rate differentials | **Blocked** — needs an interest-rate series |
| 3693753 | Agrawal et al. | G10 ML classifier | **Blocked** — needs LIBOR; model selected on the test set |
| 3396597 | Evans | Front-running microstructure | Not a strategy paper |

## Results

Full table in `168_all_results.csv`. Headline cells:

| Paper | Strategy | n | /yr | meanR | t | OOS t | prop% | Verdict |
|---|---|---|---|---|---|---|---|---|
| 3362142 | USDJPY OVR n=10 S1 pooled | 87 | 18.6 | +0.272 | 2.51 | 1.45 | — | OOS n 31 |
| 3362142 | XAUUSD VPM δ=0.94 | 70 | 16 | +0.808 | 1.54 | 1.68 | 12.1 | OOS n 24 |
| 2488539 | GapFade | 709 | 73 | +0.036 | 1.38 | 2.15 | 1.01 | long beta |
| 2488539 | ORB | 1,801 | 186 | +0.011 | 1.47 | 1.58 | 0.02 | long beta |
| 4824172 | XAUUSD noise area, band stop | 846 | 175 | +0.089 | 2.20 | 1.08 | 4.3 | OOS flat |
| 4771108 | simple pairs λ=3 | 876 | 57 | +0.120 | 1.29 | 2.05 | 27.3 | see below |
| 4729284 | ORB5 as written | 1,914 | 198 | −0.071 | −1.08 | −0.06 | — | dead |
| 1259661 | HP momentum, pooled | 2,351 | 66 | −0.018 | −0.63 | −1.08 | — | dead |

## The one nominal pass, and why it is rejected

`simple pairs λ=3` is the always-trade variant of 4771108: no cointegration
screen, alphabetical OLS hedge, enter when |z| > 3, exit through zero.

```
full   n 876  mean +0.120R  t 1.29
IS     n 786  mean +0.085R  t 0.84
OOS    n  90  mean +0.428R  t 2.05
```

Rejected on four counts, each independently sufficient:

1. **IS is flat.** t 0.84 over fourteen years. The entire result is 90 trades
   in the last 23 months. A rule that does nothing for 14 years and then works
   is noise, not a discovery. The gate was written to catch the opposite
   pattern (IS strong, OOS flat); this is the mirror image and it is the same
   failure.
2. **Non-monotone in λ.** λ=1 gives t 2.07 with OOS −1.42; λ=2 gives t 1.20
   with OOS +0.23; λ=3 gives t 1.29 with OOS +2.05. There is no surface here,
   only three unrelated cells. Parameter discipline fails.
3. **It contradicts the paper's own mechanism.** Lemishko & Landi report that
   the always-trade book has no edge (λ=1 Sharpe −0.04, −15.9% max drawdown)
   and that the entire result comes from the Engle-Granger screen. Our
   EG-gated version at the same λ=3 scores t 0.97 — worse than the unfiltered
   one. If the paper is right, this cell should not exist. If it exists, the
   paper's mechanism is wrong, which is a much larger claim than one cell
   supports.
4. **Multiple comparisons.** 122 cells were tested. At a nominal 5% level,
   six false positives are expected. One surviving cell at a 27% prop pass
   rate is inside that expectation.

The remaining OOS is also thin: 90 trades across 21 pairs, about four per
pair. Leave-one-pair-out holds (t 1.97–2.33), so it is not one pair carrying
it, but that test cannot rescue an IS that never worked.

## What the batch established

**The S&P is a long-beta trap.** Three separate papers (2488539, 4729284,
and the ORB family generally) produce long-only intraday rules on US indices.
Run against a buy-and-hold control that is long the 9:30 open and flat the
16:00 close every session, the excess over that control is t = 0.36, 1.02,
0.39 and −0.60 for Donninger's four rules, and the 5-minute ORB's direction
filter is *worse* than its own reverse (Welch t −0.84). None of them add
anything to being long the index for the day.

**Monthly FX momentum is dead after spread.** The HP-filter rule is the
cleanest specification in the entire batch — fully recursive, one parameter,
no discretion — and it lands at −0.018R pooled with t −0.63. Seven currencies,
sixteen years, no edge.

**Cointegration does not survive retail costs.** The EG screen works exactly
as the paper describes (19.8% of pair-windows accept), and the resulting book
still loses money at 2 bp round trip. Equal-notional legs instead of
β-hedged legs means the "spread" being traded is not the spread being tested.

**Everything the papers report is in-sample or unfiltered.** Donninger's
attractive results need VIX/VXV; Zarattini's need a stock screener; 4771108
needs β-hedged execution and institutional costs. Strip those and what is
left is the bare mechanical rule, and the bare mechanical rule does not pay.

## Data limits, stated

- EURUSD D1 begins 2010-06-29 on this broker, which bounds every multi-pair
  FX test at 2010 regardless of what the paper used.
- SEK and NOK are not listed; 1259661 tests 7 of its 9 currencies.
- No VIX, VXV, RavenPack, LIBOR, or money-market series. Carry is absent from
  every result, which understates any rule the paper ran with carry.
- No US equity universe and no pre-market tape, so 4879527 is untestable and
  4729284's screener is untestable.
- Swap is not modelled anywhere. Commission is not modelled in these tests.
- The broker's D1 spread column is in points, not price; every test multiplies
  by the symbol's point size. Getting this wrong inflates costs by five
  orders of magnitude and was caught once in this batch.

## Standing answer

S2 + S4 remains the only configuration that clears the bar:

```
0.75% flat risk, S2 EURUSD + USDJPY M15, S4 EURUSD
pass 53.76% ± 0.50, failDD 39.46%, failDaily 0.00%, timeout 6.78%
median 21 days, EV +0.0646R t 1.85, n 1,304, E[bal] $5,169
```

Nothing in 122 cells across 13 papers improves on it. Every candidate either
lacks an edge after real spread, lacks the trade frequency to compound,
lacks a specification the broker's data can support, or is a long position in
the S&P wearing a strategy's clothes.

## Portfolio — the question the batch never asked

The 122 cells were scored one at a time. `170_portfolio.py` scores them as a
book, which is a different question and a different answer.

The book's daily Sharpe, not any cell's mean R, governs phase-1 pass
probability. Two cells from 4824172 correlate at **0.10** on daily R:

| Config | pass% | failDaily | failDD | median d |
|---|---|---|---|---|
| S2+S4 incumbent | 53.76 | 0.00 | 39.46 | 21 |
| USDJPY noise alone @2.00% | 46.52 | 0.00 | 22.18 | 29 |
| **USDJPY 2.00% + XAUUSD 0.75%** | **55.20** | **7.09** | **22.00** | 25 |
| USDJPY 2.00% + XAUUSD 1.50% | 57.86 | 11.32 | 25.67 | 19 |

The book beats the incumbent on pass rate and nearly halves the
drawdown-failure rate. It loses on daily breaches, which is the price of two
cells at meaningful size.

Three limits, all load-bearing:

1. **A third cell does nothing; five of them do.** The MIM lift was a bootstrap
   artifact — shuffle its returns across its own live days and the lift survives
   within noise (`175_mim_placebo.py`). But the overreaction cells carry a real
   +0.10 to +0.33R mean at 8–11 trades a year, and five distinct ones added at
   3% each lift the book to **64.33%** with the daily-breach rate *falling* to
   11.44%. It only works after tail-gating the selection (worst trade ≥ -4R) and
   dropping duplicate parameter sets. OOS 47.09% → 55.17%.
2. **OOS is 9 points weaker.** The book at 1.50/1.50 falls from 56.13% to
   47.09% on 2025+ trades — below the incumbent.
3. **Both cells fail gate 4.** OOS t is 1.07 and 1.08 against a ≥1.5 bar.
   Correlation between two sub-significant cells makes a better-shaped book,
   not a significant one.

XAUUSD's weight is set by its worst trade, not its pass rate: **-5.15R**. At
1.50% risk that is -7.72% of balance, a guaranteed daily breach from one trade.
At 0.75% it is -3.86% and cannot breach alone.

Full detail in `Concepts/Portfolio.md`; reproduce with `170_portfolio.py`,
`171_portfolio_stress.py`, `175_mim_placebo.py` (fake lift), `185_satellite_limit.py`
and `187_satellite_control.py` (real lift).
