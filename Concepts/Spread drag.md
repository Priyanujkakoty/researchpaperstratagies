---
type: concept
tags: [concept, costs, spread]
---

# Spread drag

Spread is charged once per round turn, from **the entry bar's own spread
column**. Not a fixed pip assumption, not a median.

```
drag = spread_at_entry / risk_unit
```

Gate 6 requires drag ≤ 10% of R. Above that the cost is eating the edge, and no
amount of statistical significance fixes it.

## The bug that nearly poisoned everything

> [!danger] The D1 spread column is in **points**, not price
> It must be multiplied by the symbol's point size before use.
>
> Skipping this inflated costs by **five orders of magnitude**. The first run of
> [[ssrn-1259661]] reported a median spread of 27,157 bp — that is 271% of
> notional — and every result was nonsense until it was caught.

```python
sp = d["spread"].astype(float) * point   # EURUSD 1e-5, USDJPY 1e-3
```

## Which papers die on this alone

| Paper | Gross edge | Spread | Verdict |
|---|---|---|---|
| [[ssrn-4631351]] | −0.12 to +0.06 bp/trade | 0.19–0.57 bp | structurally dead |
| [[ssrn-4771108]] | thin | 2 bp round trip | dead |
| [[ssrn-1259661]] | ~0 | 0.27–4.40 bp | dead |

[[ssrn-4631351]] is the cleanest example: 5,400–6,800 trades per year because the
VWAP stop is a 3-minute hair, so the edge per trade is smaller than the spread
per trade by construction.

## Instruments where spread is not the problem

SPX500 median spread is 0.50–1.00 index points. On a 15-point stop that is
6.7% of R and passes. On a 10-point stop it is 9.3% and fails. On an M15 ATR stop
it fails. H1 ATR (14.8 points) passes, barely.

The stop width has to be sized to the instrument, not copied from the paper.

## Related

- [[Gate]]
- [[R unit]]
- [[Known bugs]]
