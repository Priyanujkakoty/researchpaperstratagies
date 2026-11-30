---
type: concept
tags: [concept, results, headline]
---

# 122 cells

Every parameter cell that was tested, one gate, one verdict.

## The tally

| | |
|---|---|
| Papers on disk | 13 |
| Distinct strategies | 14 |
| Parameter cells tested | **122** |
| Positive full-sample mean R | **72** |
| Positive in-sample **and** out-of-sample | **52** |
| ... and OOS t ≥ 1.5 | 11 |
| ... and prop pass rate ≥ 25% | 10 |
| Cells that clear every gate | **1** |
| Cells accepted | **0** |

The single nominal pass is `simple pairs λ=3` from [[ssrn-4771108]]. It is
rejected in [[Parameter discipline]] on four independent counts.

## Cells per paper

| Paper | Cells | What they are |
|---|---|---|
| [[ssrn-3362142]] | 69 | 54 overreaction + 6 MIM + 9 VPM |
| [[ssrn-4631351]] | 12 | 3 symbols × 2 sessions × 2 stops |
| [[ssrn-4771108]] | 12 | 9 cointegrated + 3 always-trade |
| [[ssrn-4824172]] | 12 | 3 symbols × 2 sessions × 2 stops |
| [[ssrn-1259661]] | 9 | 7 currencies + EWP + pooled |
| [[ssrn-2488539]] | 4 | ORB, GapFade, SidGap, Rebound |
| [[ssrn-4729284]] | 4 | as-written, long-only, reversed, short-only |
| **total** | **122** | |

Blocked and never run: [[ssrn-4879527]], [[ssrn-2198816]], [[ssrn-2419243]],
[[ssrn-3693753]]. Theory, never run: [[ssrn-3396597]].

## The headline cells

| Paper | Strategy | n | /yr | meanR | t | OOS t | prop% |
|---|---|---|---|---|---|---|---|
| 4771108 | simple pairs λ=2 | 2,513 | 164 | +0.078 | 1.20 | 0.23 | **42.3** |
| 4771108 | simple pairs λ=3 | 876 | 57 | +0.120 | 1.29 | **2.05** | 27.3 |
| 4824172 | XAUUSD noise area US band | 846 | 175 | +0.089 | 2.20 | 1.08 | 24.4 |
| 4824172 | USDJPY noise area London 1R | 865 | 179 | +0.078 | 2.66 | 1.07 | 15.8 |
| 3362142 | XAUUSD VPM δ=0.94 | 70 | 16 | +0.808 | 1.54 | 1.68 | — |
| 3362142 | **USDJPY OVR n=10 S1** | 87 | 19 | **+0.272** | **2.51** | 1.45 | — |
| 4771108 | coint pairs λ=3 cross0 | 173 | 11 | +0.236 | 0.97 | 1.02 | 5.2 |
| 2488539 | GapFade | 709 | 73 | +0.036 | 1.38 | 2.15 | 0.25 |
| 1259661 | HP momentum pooled | 2,351 | 66 | −0.018 | −0.63 | −1.08 | — |

## What "one nominal pass" means

122 cells at a 5% level produces about **6 false positives** by chance. Finding
one is not a discovery. Finding one and *reporting the count* is how you know it
is not one.

## The gate

See [[Gate]]. The statistical gates are not the objective — gate 7
([[Prop arithmetic]]) is.

## Related

- [[Gate]] · [[Parameter discipline]] · [[Prop arithmetic]] · [[Spread drag]]
