---
type: concept
tags: [concept, prop, monte-carlo]
---

# Prop arithmetic

The Monte Carlo that turns a trade tape into a probability of passing.

## The rules modelled

AquaFunded **2 Step Pro**, $5,000. Verified against
`help.aquafunded.com/en/articles/15281229-2-step-pro`.

| Rule | 2 Step Pro | 2 Step Standard |
|---|---|---|
| Daily drawdown | **5%** of previous day's high balance/equity | 4% |
| Max total loss | **10% trailing** from peak | 8% static |
| Step 1 target | **+10%** | +8% |
| Step 2 target | +5% | +5% |
| Time limit | none | none |
| Min trading days (eval) | none | none |
| Leverage (eval) | 1:100 FX, 1:20 commodities | same |
| Consistency | 50% (funded payouts only) | — |

| Variant | Daily limit | Max drawdown | Target |
|---|---|---|---|
| compliant | 5% | $500 | $5,500 |
| strict | 4% | $400 | $5,400 |

`compliant` **is** the 2 Step Pro rulebook. `strict` is a harsher sensitivity
check, not a different model. The `simulate()` peak tracking implements the
trailing drawdown correctly.

**The consistency rule is the one that bites.** 50% of total profit from a
single day is the cap on a payout request. On the book in [[Portfolio]], the
median best-day share of total profit is **63%**, and **74% of passing paths**
would be unable to request a payout on arrival. It does not block the
evaluation — it blocks getting paid after it.

## The simulation

- 10,000 paths, 60 trading days, seed 20261201
- Each day is drawn as a **block** from the empirical tape, so intraday
  clustering is preserved
- Risk per trade is a fraction of the **current** balance
- Daily limit is measured against the **day's starting** balance
- Max drawdown is measured against the running peak
- Pass, daily breach, drawdown breach, or timeout

## The number that matters

`failDaily` is the one to read.

A high pass rate carried by a high `failDaily` rate is **a race, not an edge**.
The account either reaches the target or breaches the daily limit first, and
whichever happens sooner wins.

```
                          pass   failDD   failDaily   timeout   full t
simple pairs λ=2          42.3     3.9       52.4        1.3      1.20
simple pairs λ=1          42.1     4.3       53.6        0.0      2.07
simple pairs λ=3          27.3     2.0       34.2       36.4      1.29
S2 + S4 (incumbent)       53.8    39.5        0.00       6.8      1.85
```

λ=2 and λ=1 both look competitive on pass rate. Both blow the daily limit more
than half the time. That is a coin flip with a payout.

[[S2]]+[[S4]] breaches the daily limit in **zero** of 10,000 paths, because it
risks 0.75% and its worst day is bounded. That is the entire difference between
fundable and survivable.

## Related

- [[Gate]]
- [[R unit]]
- [[122 cells]]
