---
type: template
tags: [template, paper]
---

# Template - Paper

Copy this into `Papers/ssrn-<id>.md` when adding a paper.

````markdown
---
paper: "<id>"
title: "<exact title>"
authors: "<surnames>"
status: untested
strategies: 0
cells_tested: 0
tags: [paper]
---

# ssrn-<id> — <title>

**<authors>.** [SSRN](https://ssrn.com/abstract=<id>)
Source text: `papers/ssrn-<id>.txt`

> [!abstract] One line
> The single sentence that says what happened.

## Rules as published

Reproduce the rules **exactly as written**, before any modification. Quote the
paper. If a rule is ambiguous, say so here, not in the results.

## Missing rules — flagged, not invented

> [!warning] What the paper does not state
> List every parameter, exit, or filter that is absent. State what value was
> used and why. Never silently fill a gap.

## Results

| Cell | n | /yr | meanR | t | OOS n | OOS R | OOS t | Verdict |
|---|---|---|---|---|---|---|---|---|

## Verdict

**Dead / Alive but underpowered / Blocked / Pass** — and the specific gate that
decided it.

## Open questions

- Things genuinely untested, not things that were skipped.

## Related

- [[122 cells]] · [[Gate]] · [[R unit]] · [[Spread drag]]
````

## Rules for a new note

1. **Never invent a rule.** If the paper does not state it, it goes in the
   missing-rules callout with the value used.
2. **Never claim profitability from the author's reputation.** A published
   method is not a tested method.
3. **Every cell gets reported**, not just the best one. See
   [[Parameter discipline]].
4. **State the data window actually used**, and whether it matches the paper's.
   It usually does not — see [[Data inventory]].
5. **Name what would unblock it** if blocked, so it is not re-opened by accident.

## Related

- [[Home]] · [[122 cells]] · [[Gate]]
