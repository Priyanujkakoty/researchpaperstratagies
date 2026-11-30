---
type: concept
tags: [concept, r-unit]
---

# R unit

R is one unit of risk. Every result in this repo is reported in R so that
strategies with different stop widths can be compared.

## When the paper defines a stop

R comes straight from the rules:

```
R = (exit − entry) / (entry − stop)
```

ssrn-[[ssrn-2488539|2488539]] (1.8% / 0.8% / 0.7% / 0.75% stops) and
ssrn-[[ssrn-4729284|4729284]] (10% of 14-day ATR) both define R this way.

## When the paper does not

These papers hold to a fixed clock with no stop, so R is undefined from the
rules alone — and a prop account cannot size a trade without one:

- [[ssrn-2440866]] — MIM, exit at 16:00
- [[ssrn-3362142]] — overreaction, exit at day close or European open
- [[ssrn-1259661]] — monthly momentum, hold one month
- [[ssrn-4771108]] — pairs, exit undefined by the paper itself

For those, R is the trade's net return divided by **ATR(14) of the series being
traded**, read from completed periods only:

```
R = net_return / ATR(14)
```

> [!important] This is a sizing convention, not a strategy modification
> It is applied identically to every paper in the series. Every result is also
> reported in basis points so the edge can be judged without the convention.

## The failure this guards against

A risk denominator that collapses to zero at entry. VWAP distance and band
distance both do this. Measure in basis points first, guard every `risk > 0`,
and only then divide.

See [[Known bugs]] item 2.

## Related

- [[Gate]]
- [[Spread drag]]
- [[Prop arithmetic]]
