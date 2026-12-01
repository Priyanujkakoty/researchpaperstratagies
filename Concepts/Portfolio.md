---
type: concept
tags: [concept, portfolio, prop, correlation]
---

# Portfolio

The 122-cell batch scored every strategy **alone**. This note asks the question
it never asked: does a *book* of paper cells reach a higher phase-1 pass
probability than any single cell?

Short answer: **yes, but the gain comes from two cells, not from strategy
count.** The corpus has exactly two cells worth holding, and adding a third
changes nothing.

## Why a book can win

Pass probability on a fixed rule set is governed by the book's daily Sharpe, not
by the mean R of any one cell:

```
need  +10% target  before  any day <= -5%  or  peak-to-trough >= -10%
```

Scale a book by `k` and both the daily mean and daily sd scale by `k`. The only
surviving quantity is `m/d`. A cell with correlation below ~0.5 raises `m/d`
even when that cell is weaker than the incumbent.

The two survivors correlate at **0.10** on daily R:

| | USDJPY noise | XAUUSD noise |
|---|---|---|
| USDJPY noise | 1.00 | 0.10 |
| XAUUSD noise | 0.10 | 1.00 |

That is the whole diversification case, and it is real.

## The book

Both cells are [[ssrn-4824172]] (Zarattini, Aziz, Barbon — noise-area intraday
momentum), the only paper in the batch whose surviving cells came from a
*symmetric* rule, so the [[S&P long-beta trap]] control does not apply.

| Cell | Session | Stop | n | mean R | sd R | m/d |
|---|---|---|---|---|---|---|
| USDJPY noise | London 03:00–11:00 | hard 1R | 865 | +0.078 | 0.86 | **0.0941** |
| XAUUSD noise | US 09:30–16:00 | opposite band | 846 | +0.089 | 1.17 | 0.0797 |
| **book** | | | 1,711 | | | **0.0999** |

`m/d` for the book is +6% over the best single cell. Modest, but it compounds
across the whole challenge.

## Result — phase 1, compliant reading

AquaFunded 2 Step Pro $5,000: 5% daily, $500 trailing DD, +10% target.
20,000 paths, 60 business days, block bootstrap of real days.

| Config | pass% | failDaily | failDD | timeout | median d |
|---|---|---|---|---|---|
| S2+S4 incumbent | 53.76 | 0.00 | 39.46 | 6.78 | 21 |
| USDJPY alone @2.00% | 46.52 | 0.00 | 22.18 | 31.30 | 29 |
| **USDJPY 2.00% + XAUUSD 0.75%** | **55.20** | **7.09** | **22.00** | 15.71 | 25 |
| USDJPY 1.50% + XAUUSD 1.50% | 56.13 | 13.47 | 20.66 | 9.74 | 23 |
| USDJPY 2.00% + XAUUSD 1.00% | 56.16 | 11.11 | 21.87 | 10.87 | 23 |
| USDJPY 2.00% + XAUUSD 1.50% | **57.86** | 11.32 | 25.67 | 5.16 | 19 |
| USDJPY 2.50% + XAUUSD 1.50% | 55.50 | 19.37 | 23.18 | 1.95 | 16 |

The book beats the incumbent on pass rate **and** nearly halves the
drawdown-failure rate (39.46% → 22.00%). It loses on daily breaches
(0.00% → 7.09%), which is the price of carrying two cells at meaningful size.

> [!important] The single-trade constraint picks the risk, not the pass rate
> XAUUSD's worst observed trade is **-5.15R**. At 1.50% risk that is **-7.72%**
> of balance — a guaranteed daily breach from one trade. At 0.75% it is
> **-3.86%** and cannot breach alone.
>
> That is why 0.75% is the recommended XAUUSD weight even though 1.50% scores
> 2.7 points higher. The extra points are one historical day.

## What does not help

### One extra cell, chosen badly

A single cell added at 0.5% against the two-cell baseline (56.13%):

| Third cell | pass% | delta |
|---|---|---|
| 159:USDJPY MIM r1&r12 | 57.01 | +0.88 |
| 159:XAUUSD MIM r1&r12 | 56.89 | +0.76 |
| 159:EURUSD MIM r1 | 56.45 | +0.32 |
| pairs:simple λ=1 | 46.24 | **-9.89** |
| orb5:reversed | 45.39 | -10.74 |
| donn:GapFade | 38.76 | -17.37 |
| hp:GBP | 20.79 | -35.34 |

The MIM cells add under a point and carry a mean R of **+0.002** — that is not
an edge, it is noise with a positive sign. Everything else subtracts.

This table used to say "a third cell does nothing." That was wrong, and the
error was in the search, not the market: it tested one cell at a time, chosen
from the same pool that produced the book. The section below finds the version
that does work.

### The MIM lift is a resampling artifact

That sub-point gain looked like a third slot earning its place. It is not. Two
tests kill it (`strategies/175_mim_placebo.py`):

**1. The lift does not scale with weight.** If the cell's returns were doing the
work, giving it four times the risk would move the pass rate.

| Weight on `159:EURUSD | MIM r1` | pass% |
|---|---|
| 0.50% | 56.45 |
| 1.00% | 56.52 |
| 2.00% | 56.52 |

Flat. A real edge is not flat across a 4x risk change.

**2. A shuffled cell buys the same lift.** Permute the cell's returns *among its
own traded days* — same marginal distribution, timing destroyed — and re-run
twelve times:

| Variant | pass% | vs base |
|---|---|---|
| base two-cell | 56.13 | — |
| + EURUSD MIM 1.50% real | 56.52 | +0.39 |
| + EURUSD MIM 1.50% shuffled (mean of 12) | 56.48 ± 0.22 | +0.35 |
| + USDJPY MIM 1.50% real | 57.06 | +0.93 |
| + USDJPY MIM 1.50% shuffled (mean of 12) | 57.14 ± 0.07 | +1.01 |

Real minus shuffled: **+0.03pp** for EURUSD MIM, **−0.08pp** for USDJPY MIM.
Both inside the shuffle's own standard deviation. The cell contributes timing
information worth nothing.

A third slot that never trades scores exactly 56.13% — identical to baseline.
So the lift is not the slot either. It is the calendar: adding a cell fills more
of the bootstrap's resampled rows, which perturbs the daily-breach split. Shuffle
the same returns and you get the same perturbation. That is a property of the
simulator, not of the market.

**What the drift could have bought, arithmetically:** EURUSD MIM trades ~47.6
times per 60 business days at +0.0010R, for +0.048R — **+0.07% of balance** at
1.5% risk. USDJPY MIM: +0.08%. Neither can produce a half-point of pass rate.
The measured lift was noise resampled, and the corrected test says so.

**Verdict.** Do not add a MIM cell to a live book. `172`'s top-10 ranking lists
`noise:USDJPY + noise:XAUUSD + 159:EURUSD | MIM r1` at 56.52%; that entry is
the two-cell book with a decorative third slot that pays no rent. Read the top
10 as "the two-cell book plus nine ways of saying the same thing."

### Sparse satellites — the thing that actually works

The overreaction cells trade 8–11 times a year each, which is why they cannot
pass a 60-day phase alone (`180`: 4.75% pass at 2% risk). But their mean R is
**+0.10 to +0.33R**, and several of them trade on different days. Run together,
they add the trade count a single cell cannot produce.

Three rules were needed to make it work. Each one was found by breaking it first.

**Rule 1 — tail-gate the selection.** Selecting on mean R alone picks
`pairs:simple λ=1` (mean +0.168R, worst trade **-34.9R**). At a 0.10% satellite
weight that one trade is -3.49% of balance, most of the daily budget. The naive
walk-forward scored 40.94% pass with a **34.49%** daily-breach rate — worse than
doing nothing. Requiring `worst trade ≥ -4R` removes it and the same test scores
47.78% → 50.05%.

**Rule 2 — use distinct parameter sets, not near-duplicates.** Ten OVR cells at
different lookbacks duplicate 1.58x of their trade-days: 116 of 315 are a second
cell trading an event already covered. Five cells at one lookback each duplicate
1.07x. The five-cell set beats the ten-cell set at a third of the weight.

**Rule 3 — check that the lift is drift, not the simulator.** The shuffle
placebo from the MIM section does *not* work here, because it preserves the
cell's mean and these cells have a real one. The correct control is to force the
mean to zero while keeping days, variance and tails:

| Book | pass% |
|---|---|
| noise only | 56.13 |
| + 5 OVR satellites @2.00% | **62.23** |
| + same cells, mean forced to zero | 54.72 |
| + 5 synthetic zero-mean cells, matched variance | 56.27 |

A zero-mean cell with matched variance adds **+0.14pp** — nothing. The lift is
the satellites' expected return, which is the edge. Unlike MIM, this one is real.

**The result:**

| Book | pass% | failDaily | failDD | OOS pass% | OOS failDaily |
|---|---|---|---|---|---|
| noise only | 56.13 | 13.47 | 20.66 | 47.09 | 13.02 |
| + 5 satellites @1.00% | 59.40 | 12.90 | 19.35 | 50.23 | 12.60 |
| + 5 satellites @2.00% | 62.23 | 12.24 | 19.06 | 52.65 | 12.12 |
| **+ 5 satellites @3.00%** | **64.33** | **11.44** | 19.27 | **55.17** | 11.50 |

Pass rate up 8 points, and the daily-breach rate *falls* — because the satellites
fire on days the noise cells are flat. Selected on 2022–2024 only, evaluated on
2025+.

The five: `159:USDJPY OVR n=10 {neg S1, pos S1, neg S2}` and
`ovr:AUDUSD OVR n=10 {pos S2, neg S2}`.

**What is still wrong with it.** All five are one effect — overreaction — on two
pairs. Five parameterisations of one bet, not five bets. If the overreaction
effect stops working, all five stop together, and n is 32–50 per cell with t
between 1.39 and 2.16. The book is better shaped, not better proven.

### The pairs family

`simple pairs λ=1` reaches 46.24% pass with a **47.25% daily-breach rate**. That
is the race [[Prop arithmetic]] warns about, in its purest form: the book either
hits +10% or blows the daily limit, and it does the second one half the time.
Its worst single trade is **-34.9R** — a position with no stop, sized off ATR,
held through a gap.

### The long-beta cells

Donninger's four rules and ORB5 all *lower* the pass rate when added, between
10 and 17 points. They are correlated 0.63–0.72 with each other and 0.72 with
the buy-and-hold control. Adding one adds beta, not a second bet. This is the
[[S&P long-beta trap]] reproducing itself inside a portfolio.

## Stress tests

### Tail deletion — the book degrades, it does not collapse

Two-cell book at 1.50/1.50:

| Dropped | R removed | mean/day | pass% |
|---|---|---|---|
| 0 | 0.00 | 0.0891 | 56.13 |
| 1 | 10.21 | 0.0828 | 54.93 |
| 3 | 27.22 | 0.0722 | 53.10 |
| 5 | 41.90 | 0.0631 | 51.00 |
| 10 | 69.83 | 0.0458 | 45.81 |

Removing 49% of all profit costs 10.3 points. That is a graceful degradation —
a real but concentrated edge, not a lottery ticket. The single-cell book is
worse behaved: dropping 10 trades costs 14.9 points.

### Out-of-sample — the honest weakness

Trades from 2025-01-01 only:

| Config | full sample | OOS only | delta |
|---|---|---|---|
| USDJPY @1.50% | 34.46 | 26.25 | -8.2 |
| USDJPY @2.00% | 46.52 | 37.28 | -9.2 |
| book @1.50/1.50 | 56.13 | 47.09 | -9.0 |
| book @2.00/2.00 | 54.66 | 49.24 | -5.4 |

Every config loses ~5–9 points out of sample. The book at 1.50/1.50 falls to
**47.09%**, below the incumbent's 53.76%.

> [!warning] This book fails the repo's own gate
> [[ssrn-4824172]] USDJPY London hard-1R scores **OOS t 1.07** against a gate of
> ≥ 1.5. XAUUSD US band scores **OOS t 1.08**. Both fail [[Gate]] gate 4.
>
> The portfolio does not repair that. Correlation between two sub-significant
> cells produces a better-shaped book, not a significant one. Everything on this
> page is a hypothesis with a measured shape, and the shape is the result.

## Rule compliance

| Rule | Status |
|---|---|
| Hedging | none — two instruments, independent directions |
| Reverse trading | none |
| Martingale | none — flat risk per cell |
| Min trading days | none |
| Max lots | not modelled |
| Tick scalping (<2 min) | none — session-bounded intraday holds |
| News cap (0.5%) | funded stage only, not applied here |
| Consistency (50%) | funded stage only, not applied here |

## Stops — the objection that turns out to be backwards

Only one of the three cell families carries a real protective stop.

| Family | Stop | Exit |
|---|---|---|
| `noise:USDJPY` | hard 1R, checked every minute | session close |
| `noise:XAUUSD` | opposite noise-area band (moves with σ) | session close |
| OVR S1 | **none** | session close, same day |
| OVR S2 | **none** | European open, next morning |

The OVR cells are sized as if 1 ATR were the risk. Nothing enforces it. That
looked like the largest unmodelled hazard in the book. Measuring the path
instead of the outcome says otherwise.

**Maximum adverse excursion** — the worst point reached before the clock
closed the trade, not where it closed:

| Cell | n | realised | MAE median | MAE p10 | MAE worst |
|---|---|---|---|---|---|
| `USDJPY neg S1` | 50 | +0.327 | -0.26 | -0.94 | -1.24 |
| `USDJPY neg S2` | 38 | +0.161 | -0.30 | -0.90 | -1.32 |
| `USDJPY pos S1` | 37 | +0.196 | -0.31 | -0.64 | -1.46 |
| `USDJPY pos S2` | 29 | +0.148 | -0.19 | -0.65 | -0.93 |
| `AUDUSD pos S2` | 32 | +0.149 | -0.20 | -0.51 | -0.96 |
| `AUDUSD neg S2` | 35 | +0.098 | -0.28 | -0.63 | -1.01 |
| `AUDUSD neg S1` | 43 | -0.092 | -0.45 | -1.13 | -1.47 |
| `AUDUSD pos S1` | 41 | -0.177 | -0.37 | -0.80 | -2.23 |

**A 2 ATR stop is touched by 0.0% of USDJPY trades and 2.4% of AUDUSD ones.**
A 1.5 ATR stop by 0.0% and 4.9%. The clock closes every position before the
stop level is reached, because the maximum hold is one session or one
overnight — and one session's range is roughly one ATR by construction.

Adding the stop anyway costs almost nothing:

| OVR exit | pass% | failDay | failDD |
|---|---|---|---|
| as shipped, no stop | 64.33 | 11.44 | 19.27 |
| stop at 2.0 ATR | 63.56 | 11.61 | 19.71 |
| stop at 1.5 ATR | 63.56 | 11.61 | 19.71 |
| stop at 1.25 ATR | 63.28 | 11.56 | 20.05 |
| stop at 1.0 ATR | 62.66 | 11.59 | 20.72 |

So the missing stop is worth **0.8pp of pass rate** to fix. It is not the
book's problem.

**The cell that does have a stop is the dangerous one.** `noise:XAUUSD`'s
band sits at a moving distance, and gold gaps through it: worst realised
**-5.07R**, which is 7.6% of balance at a 1.5% weight and a guaranteed daily
breach on its own. 59% of that cell's total loss comes from trades that lost
more than the 1R it was supposed to risk. `noise:USDJPY` is the same shape,
smaller: 21% of its losses exceed 1R, and they are 40% of everything it loses.

**The real hazard is gap risk, not stop absence.** A stop converts "I will
lose 1R" into "I will lose 1R plus whatever the market gapped." The cells with
no stop hold for hours and cannot gap far. The cell with the tightest stop
holds gold overnight into a market that opens where it likes.

## The book as it should be traded

The stop goes in anyway. It costs 0.82pp of pass rate and removes 4.5pp of
daily breaches, which is the right trade — a pass rate bought with a breach
rate is a race, not an edge.

| Cell | Risk | $ on 5k | Stop | Exit |
|---|---|---|---|---|
| `noise:USDJPY` | 1.50% | $75 | hard 1R | session close |
| `noise:XAUUSD` | **0.90%** | $45 | noise band | session close |
| `USDJPY OVR neg S1` | 3.00% | $150 | **1.5 ATR** | session close |
| `USDJPY OVR pos S1` | 3.00% | $150 | **1.5 ATR** | session close |
| `USDJPY OVR neg S2` | 3.00% | $150 | **1.5 ATR** | next EU open |
| `AUDUSD OVR pos S2` | 3.00% | $150 | **1.5 ATR** | next EU open |
| `AUDUSD OVR neg S2` | 3.00% | $150 | **1.5 ATR** | next EU open |

The stop is a resting order placed at entry, not a manual exit. ATR is the
previous completed daily bar's ATR(14). Where the stop and the clock would both
fire, the stop is closer and wins.

`noise:XAUUSD` drops to 0.90% because its worst trade is -5.07R. At 1.50% that
one trade is -7.60% of balance — a daily breach with no second position
involved. At 0.90% it is -4.56%, which is 91% of the limit and the only cell
still near it.

| Config | pass% | failDay | failDD | timeout | med d |
|---|---|---|---|---|---|
| as first shipped — no stop, XAU 1.50% | 64.32 | 11.39 | 19.35 | 4.94 | 20 |
| **chosen — stop, XAU 0.90%** | **64.53** | **6.94** | 15.83 | 12.70 | 25 |
| chosen, **no deadline** | **73.55** | **7.42** | 19.03 | 0.00 | 27 |

**The stop costs nothing.** Re-scored with correct day alignment, a 1.5 ATR
stop produces the identical matrix — the same 64.33%, to two decimals, at 2.0
and 1.5 ATR. It fires on **2 of 192 trades**. The only place it changes
anything is at 1.25 ATR (64.04) and 1.0 ATR (63.52). So it is free insurance
that also happens to be the honest sizing rule.

Two things move the numbers more than the stop does:

- **The deadline was imaginary.** 2 Step Pro has no time limit. Removing it
  lifts the book from 64.53% to 73.55% because the sparse cells are allowed to
  wait for their trades.
- **The XAUUSD cap is free.** 1.50% → 0.90% costs 0.04pp of pass rate and
  removes 4.45pp of daily breaches. It was the single largest breach source in
  the book and it was not the stop's fault.

## What it returns

Daily return of the book is the weighted sum of each cell's daily R, because
the simulator sizes every trade at `risk * balance` and the weight is that
risk. Compounded over the tape:

| | value |
|---|---|
| mean daily return | +0.2234% |
| sd daily | 1.978% |
| annualised, arithmetic | +56.28% |
| annualised, compounded | +67.73% |
| Sharpe (252) | 1.79 |

Year by year, realised and compounded:

| Year | Return | Max DD | Best day | Worst day |
|---|---|---|---|---|
| 2022 | +94.2% | -10.8% | 9.92% | -3.80% |
| 2023 | +40.6% | -22.4% | 8.15% | -7.08% |
| 2024 | +129.6% | -9.0% | 12.80% | -3.62% |
| 2025 | **+5.6%** | -19.9% | 8.11% | -5.59% |
| 2026 YTD | +107.6% | -13.6% | 35.12% | -3.04% |

2025 is the honest year in that table. It is also the out-of-sample year, and
it returned 5.6%.

Bootstrap, 40,000 years of 252 business days:

| | value |
|---|---|
| mean annual return | +75.0% |
| median | +65.8% |
| sd | 52.2% |
| 5th percentile | +8.7% |
| 95th percentile | +172.2% |
| P(losing year) | 2.3% |

**And then the funded account dies.** The 10% trailing limit does not stop
applying after the evaluation:

| | value |
|---|---|
| P(10% trailing breach within a year) | **76.6%** |
| median day of breach | **94** |
| return at the moment of breach | +11.1% |
| return if it survives the year | +100.3% |
| median max drawdown over a year | -12.7% |

The median annual drawdown is 12.7%, against a 10% limit. So the account is
lost in three quarters of years, around day 94, having made about 11%.

That makes the annualised return the wrong number to plan against:

| Profit realised per account | |
|---|---|
| median | **+23.3%** ($1,165 gross) |
| mean | +41.9% ($2,093 gross) |
| 5th percentile | -10.0% (-$498) |
| 95th percentile | +150.0% ($7,502) |
| median after the 90% split | **$1,049** |

A $5,000 account is worth about **$1,050 of median net profit before it dies**,
not $2,960 a year. The annualised figure describes a compounding that the
drawdown rule does not permit.

The lever is payouts. Withdrawing profits keeps the balance low and the
trailing floor close, which is the opposite of what the compounding maths
wants. That is a feature of the account, not a bug in the strategy.

## Why the corpus runs out

The constraint is not the account. It is that **only two of 122 cells have a
positive edge that survives the broker's own spread, at a frequency that can
compound inside a challenge.** Every other cell fails on one of four things:

1. edge smaller than spread ([[Spread drag]])
2. frequency too low to reach +10% in any horizon
3. a risk denominator that produces -30R tails
4. long beta wearing a strategy's clothes

No amount of pairing repairs any of those. Adding a cell with no edge to a book
with an edge dilutes the edge; it does not diversify it.

## Reproduce

```
python strategies/170_portfolio.py        # inventory, correlation, frontier
python strategies/171_portfolio_stress.py # tail, OOS, allocation, gap
```

Outputs: `results/170_cell_daily.csv`, `results/170_corr.csv`,
`results/170_portfolio.csv`.

## Related

- [[Prop arithmetic]] · [[Gate]] · [[R unit]] · [[122 cells]]
- [[Spread drag]] · [[S&P long-beta trap]] · [[Parameter discipline]]
- [[S2]] · [[S4]] · [[ssrn-4824172]]
