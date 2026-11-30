---
type: concept
tags: [concept, gate]
---

# Gate

A cell passes only if **all** of these hold. Anything else is a fail, and the
reason is recorded.

| # | Gate | Threshold | Why |
|---|---|---|---|
| 1 | Trades per year | ≥ 8 | fewer cannot pay for the evaluation window |
| 2 | In-sample mean R | > 0 | |
| 3 | Out-of-sample mean R | > 0 | |
| 4 | Out-of-sample t | ≥ 1.5 | |
| 5 | Out-of-sample n | ≥ 40 | |
| 6 | [[Spread drag]] | ≤ 10% of R | above this the cost eats the edge |
| 7 | Prop pass rate | ≥ 25% | **the statistical gates are not the objective** |

In-sample ends **2024-12-31**. Out-of-sample starts **2025-01-01** and is never
touched before a candidate is built.

## Why gate 7 exists

It was added late, and it changed three verdicts.

Three cells clear every statistical gate while sitting at a 0.02%–4% probability
of reaching the profit target before a breach. A rule can be positive,
significant, and still nowhere near useful. The incumbent [[S2]]+[[S4]] sits at
53.8%, so a quarter of that is the floor.

Before gate 7 the summary reported **3 passes**. After it, **1**. That one is
also rejected — see [[122 cells]].

## The gate is not the question

The gate answers *"is this tradeable on a funded account"*. It does **not**
answer *"did it make money"*, and those are different questions.

72 of 122 cells made money. Only 1 cleared the gate. Reporting only the gate
makes the batch look like a wall of losses, which it is not.

## Related

- [[R unit]]
- [[Prop arithmetic]]
- [[Parameter discipline]]
- [[122 cells]]
