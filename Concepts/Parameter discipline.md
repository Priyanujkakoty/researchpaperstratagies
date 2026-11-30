---
type: concept
tags: [concept, methodology]
---

# Parameter discipline

Rules for how much searching a result may involve before it counts.

## The rules

1. **3×3 grid maximum.** Report the whole surface, never the best cell.
2. **Non-monotone = fail.** If λ=1, λ=2, λ=3 do not line up, there is no
   surface, only three unrelated cells.
3. **Single-cell edge = fail.** If one cell works and its neighbours do not, the
   cell is noise.
4. **IS-strong / OOS-flat = fail.**
5. **IS-flat / OOS-strong = fail too.** This is the mirror image and it is the
   same failure. A rule that does nothing for fourteen years and then works is
   not a discovery.

## The case that forced rule 5

`simple pairs λ=3` from [[ssrn-4771108]] cleared the gate:

```
full   n 876  mean +0.120R  t 1.29
IS     n 786  mean +0.085R  t 0.84     ← flat
OOS    n  90  mean +0.428R  t 2.05     ← the entire result
```

Rejected on four independent counts:

| Count | Evidence |
|---|---|
| IS flat | t 0.84 over fourteen years |
| Non-monotone in λ | t = 2.07 / 1.20 / 1.29 |
| Contradicts the paper | the paper says the EG filter *is* the edge; our EG version scores t 0.97, worse |
| Multiple comparisons | 122 cells tested, ~6 false positives expected at 5% |

The leave-one-pair-out test held (OOS t 1.97–2.33), so it was not one pair
carrying it. That test cannot rescue an IS that never worked.

## Why 122 cells matters

At a nominal 5% significance level, 122 tests produce about six false positives.
Finding one is not a discovery. Finding one and *reporting the count* is how you
know it is not.

## Related

- [[Gate]]
- [[122 cells]]
- [[ssrn-4771108]]
