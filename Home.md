---
type: hub
tags: [hub]
---

# Paper strategy research

13 SSRN papers, 14 distinct strategies, 122 parameter cells.
**72 cells were profitable.** None beats the incumbent.

> [!success] The answer to "did any make money"
> **Yes.** 72 of 122 cells had a positive mean R. 52 were positive in both
> in-sample and out-of-sample. 11 cleared OOS t ≥ 1.5. 10 cleared a 25% prop
> pass rate.
>
> The question was never whether they made money. It was whether the profit was
> reliable enough to run on a funded account.

> [!warning] The answer to "is any of it better than what I already run"
> **Not alone — but the best two cells, run together, beat it.**
>
> Every one of the 122 cells loses to S2+S4 on its own. A two-cell book from
> [[ssrn-4824172]] — USDJPY London + XAUUSD US, daily correlation 0.10 — reaches
> **55.2% pass** against the incumbent's 53.76%, and nearly halves the
> drawdown-failure rate (39.5% → 22.0%). See [[Portfolio]].
>
> The gain comes from two cells, not from strategy count. A third cell adds
> under one point. Both cells still fail the repo's OOS t ≥ 1.5 gate.

---

## Where to start

| If you want to… | Open |
|---|---|
| See the headline result | [[122 cells]] |
| Understand how a cell passes or fails | [[Gate]] |
| See why "profitable" and "tradeable" differ | [[Prop arithmetic]] |
| Know what data we actually have | [[Data inventory]] |
| Avoid re-hitting an old bug | [[Known bugs]] |
| Add a new paper | [[Template - Paper]] |
| Read the raw repo docs | [[FINDINGS]] · [[README]] |

---

## Papers

### Dead — tested, no edge survives costs

| Paper | Title | Note |
|---|---|---|
| 4771108 | Cointegration-Based Strategies in Forex Pairs Trading | [[ssrn-4771108]] |
| 4824172 | Beat the Market — noise-area intraday momentum | [[ssrn-4824172]] |
| 4631351 | VWAP Holy Grail | [[ssrn-4631351]] |
| 2440866 | Market Intraday Momentum | [[ssrn-2440866]] |
| 7545710 | Volume-Price-Adjusted MACD | [[ssrn-7545710]] |
| 2488539 | An investigation of simple Intraday Trading Strategies | [[ssrn-2488539]] |
| 1259661 | Low Frequency Momentum with Exchange Rates | [[ssrn-1259661]] |
| 4729284 | A Profitable Day Trading Strategy for the U.S. Equity Market | [[ssrn-4729284]] |

### Alive but underpowered

| Paper | Title | Note |
|---|---|---|
| 3362142 | Price Overreactions in the Forex | [[ssrn-3362142]] |

### Blocked — cannot be tested with this broker's data

| Paper | Reason | Note |
|---|---|---|
| 4879527 | Needs 6% stock gaps + pre-market volume | [[ssrn-4879527]] |
| 2198816 | Needs RavenPack sentiment | [[ssrn-2198816]] |
| 2419243 | Needs interest-rate differentials | [[ssrn-2419243]] |
| 3693753 | Needs LIBOR; models selected on the test set | [[ssrn-3693753]] |

### Not a strategy paper

| Paper | Note |
|---|---|
| 3396597 | [[ssrn-3396597]] — front-running microstructure theory |
| 1896146 | [[ssrn-1896146]] — the optimality ceiling: best rule for an indicator, and why the plateau is structural |

---

## Concepts

- [[Gate]] — the six statistical gates and the seventh one that actually decides
- [[Portfolio]] — the two-cell book that beats the incumbent, and why a third cell does not
- [[R unit]] — how risk is defined when a paper gives no stop
- [[Prop arithmetic]] — the Monte Carlo that turns R into a pass rate
- [[Spread drag]] — why a real spread column changes every verdict
- [[Parameter discipline]] — why a single good cell is a fail
- [[S&P long-beta trap]] — why long-only index rules need a control
- [[Known bugs]] — twelve ways a backtest silently lies
- [[Data inventory]] — what is actually on disk, and what is missing
- [[Template - Paper]] — copy this to add a paper

---

## Live strategies

- [[S2]] — the incumbent momentum book
- [[S4]] — the macro filter that survives on EURUSD only

---

## Journal

- [[2026-12-01 Paper batch]] — the full 122-cell run
- [[2026-12-01 Portfolio]] — the two-cell book, and the calendar bug that nearly faked it

---

## Repo

`https://github.com/Priyanujkakoty/researchpaperstratagies`

```
papers/       extracted text of every paper + its note
strategies/   implementations, one file per paper or family, + S2.md, S4.md
results/      per-trade tapes and result tables
harness/      dry-run checks that run before any real backtest
analysis/     post-hoc reads on saved tapes
tools/        PDF extraction
```
