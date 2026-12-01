---
type: journal
tags: [journal, portfolio, prop]
date: 2026-12-01
---

# 2026-12-01 — Portfolio study

The 122-cell batch asked "does any single paper strategy beat S2+S4". It answered
no. It never asked "does a *book* of them beat S2+S4", and that is a different
question with a different answer.

## What was done

1. `strategies/170_portfolio.py` — loaded all 8 tapes in `results/`, collapsed
   the cells that were byte-identical duplicates, built a day × cell matrix of
   summed daily R, and ranked every subset of the bookable cells by daily
   Sharpe rather than by pass rate.
2. `strategies/171_portfolio_stress.py` — attacked the winner four ways: tail
   deletion, out-of-sample, per-cell allocation, and a gap stress.
3. Wrote [[Portfolio]].

## The result

Two cells from [[ssrn-4824172]] correlate at **0.10** on daily R and together
beat the incumbent:

| Config | pass% | failDaily | failDD | median d |
|---|---|---|---|---|
| S2+S4 incumbent | 53.76 | 0.00 | 39.46 | 21 |
| USDJPY noise alone @2.00% | 46.52 | 0.00 | 22.18 | 29 |
| **USDJPY 2.00% + XAUUSD 0.75%** | **55.20** | 7.09 | 22.00 | 25 |
| USDJPY 2.00% + XAUUSD 1.50% | 57.86 | 11.32 | 25.67 | 19 |

The book gains ~1.4–4 points of pass rate and nearly halves the
drawdown-failure rate. It pays for that in daily breaches.

## What was learned

- **The corpus has exactly two bookable cells.** A third cell adds +0.88 points
  at best, from a cell whose mean R is +0.002. Everything else subtracts 10–17.
  The constraint is the research, not the account's position cap.
- **Risk sizing still dominates.** The same cell moves from 15.9% to 46.5% pass
  across the risk grid. Cell selection moves it by 9 points; risk moves it by 30.
- **The book's weight is set by its worst trade, not its best score.** XAUUSD
  worst is -5.15R. At 1.50% risk that is -7.72% of balance — one trade breaches
  the 5% daily limit outright. 0.75% is the highest weight that cannot.
- **Correlation between two weak cells is not significance.** Both cells sit at
  OOS t ≈ 1.07 against a gate of 1.5. The book is better shaped, not more real.

## Bugs hit

Three, all in my own first drafts of `170_portfolio.py`, all catalogued as
[[Known bugs]] item 13:

| Draft | Calendar | USDJPY @1.00% |
|---|---|---|
| 1 | union of every cell, 1991–2026 | 15.9% (wrong for the right reason) |
| 2 | active days only | 32.5% (wrong, inflated 2×) |
| 3 | book's own span, zero-filled | **15.88%** ← matches the batch's 15.8% |

Draft 1 accidentally landed on the right number because a 30-year union
calendar and an active-only calendar can dilute and inflate in ways that
coincidentally cancel. That is the worst kind of right answer. The fix was to
stop reasoning about which calendar is right and reproduce a number the repo
already trusts.

## What was not done

- No walk-forward. Every pass rate here is a bootstrap of one tape, not a
  sequence of out-of-sample retrains.
- Swap and commission still not modelled.
- The `pairs` family was excluded on shape (-34.9R worst trade, 47% daily-breach
  rate) without a dedicated attempt to give it a stop. That may be worth a
  second look.

## Related

- [[Portfolio]] · [[Prop arithmetic]] · [[Gate]] · [[122 cells]]
- [[2026-12-01 Paper batch]] · [[ssrn-4824172]]
