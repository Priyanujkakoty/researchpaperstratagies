---
type: journal
tags: [journal, batch]
date: 2026-12-01
---

# 2026-12-01 — Paper batch

13 SSRN papers, 14 distinct strategies, 122 parameter cells, one gate.

## What was done

1. Screened all 13 papers and built a full strategy inventory — 14 distinct
   rules, not the 13 originally assumed. `3396597` is microstructure theory and
   carries no rule.
2. Pulled fresh data from the local MT5 terminal without touching the GUI:
   7 daily FX series, 5 minute series with real spread, and SPX500.
3. Wrote and ran 7 test scripts covering all 14 strategies.
4. Fixed 12 distinct bugs, all catalogued in [[Known bugs]].
5. Added gate 7 — the prop Monte Carlo — after three cells cleared every
   statistical gate while sitting at 0.02–4% pass probability.

## The result

**72 of 122 cells made money. 1 cleared every gate. 0 were accepted.**

The single nominal pass is `simple pairs λ=3` from [[ssrn-4771108]], rejected on
four independent counts in [[Parameter discipline]].

## What was learned

- **Most of these strategies are profitable.** The batch is not a wall of
  losses, and reporting only the gate made it look like one. See [[122 cells]].
- **Profitability and tradeability are different bars**, and the gap between
  them is wider than expected. GapFade has an OOS t of 2.15 and a 0.25% prop
  pass rate.
- **The daily limit is the binding constraint**, not the profit target. Two
  cells reach a 42% pass rate with a 52–54% daily breach rate. That is a race,
  not an edge. See [[Prop arithmetic]].
- **Long-only index rules are long beta** until proven otherwise. The
  buy-and-hold control killed four of them. See [[S&P long-beta trap]].
- **The best real candidate is USDJPY overreaction** — n 87, +0.272R, t 2.51,
  five positive years of five. It fails only `OOS n ≥ 40`, which is
  arithmetically unreachable at 8–13 trades a year over 23 months. See
  [[ssrn-3362142]].

## What was not done

- Blocked and never run: [[ssrn-4879527]], [[ssrn-2198816]], [[ssrn-2419243]],
  [[ssrn-3693753]]. Each needs data this machine does not have.
- Swap not modelled anywhere. Commission not modelled in the early tests.
- [[ssrn-3362142]]'s obvious next step — extending USDJPY back to 2010 — was not
  run.

## Related

- [[Home]] · [[122 cells]] · [[Gate]] · [[Prop arithmetic]]
