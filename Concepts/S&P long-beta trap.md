---
type: concept
tags: [concept, methodology, bias, equities]
---

# S&P long-beta trap

Any long-only intraday rule on an index that rose from 1,400 to 7,350 will look
profitable. The question is never "did it make money", it is **"did it make more
than simply being long."**

## The control

Long the 9:30 ET open, flat the 16:00 ET close, every session. No signal, no
filter, no parameters.

```
n 2,442   mean +0.0051R   t 0.33   +1.03%/yr on notional
```

That is the floor every intraday index rule must beat.

## How it killed four strategies

[[ssrn-2488539]] — Donninger's four rules, all long-only on SPX:

| Strategy | meanR | control | excess | t(excess) |
|---|---|---|---|---|
| ORB | +0.0113 | +0.0051 | +0.0062 | **0.36** |
| GapFade | +0.0364 | +0.0051 | +0.0312 | **1.02** |
| SidGap | +0.0241 | +0.0051 | +0.0190 | **0.39** |
| Rebound | −0.0231 | +0.0051 | −0.0282 | **−0.60** |

ORB clears the statistical gate at t 1.47 purely because 186 trades a year make
a small mean look precise. Against the control its excess t is 0.36. It is not a
strategy, it is long beta with extra steps.

## How to apply it

Any long-only rule on an instrument with a strong drift needs a matched control:

- **Equity index** → long the session, flat at close
- **Gold** → long spot, same holding period
- **FX carry pair** → the carry itself, not the signal

Without the control, a positive t-statistic is evidence of drift, not of skill.

## Where it does *not* apply

Strategies with genuinely symmetric long/short exposure do not need this
control, because they cannot be harvesting drift. [[ssrn-3362142]] was checked
this way instead — 172 long / 170 short, means +0.214R and +0.273R. Symmetric,
so not a drift artifact.

## Related

- [[ssrn-2488539]] · [[Gate]] · [[Parameter discipline]]
