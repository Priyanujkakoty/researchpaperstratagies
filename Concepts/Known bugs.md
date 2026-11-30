---
type: concept
tags: [concept, bugs, checklist]
---

# Known bugs

Every one of these was hit and fixed in this batch. Read before writing a new
test — each of them silently produces a plausible-looking wrong answer.

## 1. Spread points treated as price

**Hit in:** [[ssrn-1259661]]

The D1 spread column is in points. Using it directly reported a median spread of
**27,157 bp** — 271% of notional. Fix:

```python
sp = d["spread"].astype(float) * point   # EURUSD 1e-5, USDJPY 1e-3, SPX500 0.1
```

See [[Spread drag]].

## 2. Risk denominator collapsing to zero

**Hit in:** [[ssrn-4631351]], [[ssrn-4824172]]

VWAP distance and band distance both go to zero at the moment of entry. Dividing
by them produces `inf` R and a meaningless t-stat.

**Fix:** compute the edge in basis points first, guard every `risk > 0`, and only
then divide. See [[R unit]].

## 3. Whole-day extreme used as a trigger

**Hit in:** [[ssrn-2488539]] Rebound

The entry condition referenced the day's minimum, which is not known at the
moment of entry. A whole-day min is lookahead, and it manufactured an edge that
did not exist.

**Fix:** causal running min, updated bar by bar.

## 4. Daily-bar vs M1-row index in a guard

**Hit in:** several.

A condition computed on a daily series gets applied to an M1 frame by position
rather than by timestamp. Silently offsets everything.

**Fix:** join on timestamp, or reindex explicitly. Never assume alignment.

## 5. ATR cut at the train boundary

**Hit in:** [[ssrn-4771108]]

The ATR used to size a trade was computed from the training window only, while
the trades lived in the test window. That is not lookahead, but it is the wrong
window and it understates risk in a volatility regime change.

**Fix:** ATR from data up to the entry bar, always.

## 6. Column-name collision on inverted pairs

**Hit in:** [[ssrn-4771108]]

Inverting `USDCHF` to `CHFUSD` gives two series that both want to be called
`USD`. A dict keyed on currency name silently overwrote one leg.

**Fix:** key on the pair, not on the currency.

## 7. `adfuller` tuple length depends on arguments

**Hit in:** [[ssrn-4771108]]

`adfuller(x)` and `adfuller(x, autolag=...)` return tuples of different lengths,
so tuple unpacking that works in one call site breaks in another.

**Fix:** pass `result_object=False` and index, or use the named result.

## 8. Inverted unit-root test

**Hit in:** [[ssrn-4771108]]

The Engle-Granger screen requires **failing to reject** a unit root on each leg.
Testing for stationarity instead accepts the wrong pairs, and the screen still
looks like it works — 19.8% acceptance either way.

## 9. pandas keeps arbitrary datetime units

**Hit in:** `strategies/166_hp_momentum.py`

pandas 3.1.1 no longer forces `datetime64[ns]`. `.view("i8")` then returns
whatever unit the column happens to carry.

**Fix:** `.astype("datetime64[ns]")` before `.view("i8")`.

## 10. DatetimeIndex aligning as an index

**Hit in:** construction of result frames.

Passing a `DatetimeIndex` inside a dict to `pd.DataFrame(...)` aligns it as the
*index*, not as a column. The frame comes out transposed or empty.

**Fix:** `.values` or a plain list.

## 11. Always-false exit condition

**Hit in:** [[ssrn-4771108]]

An exit written as `z > band` where `z` could never exceed `band` before the
window ended. The backtest held everything to window end and looked fine.

**Fix:** assert that each exit fires at least once on a sample.

## 12. Relative spread averaged across currencies

**Hit in:** [[ssrn-1259661]]

Averaging raw spread points across a 0.00001-point pair and a 0.001-point pair
gives a number that describes neither.

**Fix:** convert to basis points or relative spread before pooling.

## Pre-flight checklist

- [ ] spread multiplied by point size
- [ ] every risk denominator guarded against zero
- [ ] no whole-period extreme used as a trigger
- [ ] ATR computed up to the entry bar only
- [ ] timestamps joined, never positional
- [ ] `adfuller` result indexed, not unpacked
- [ ] each exit path asserted to fire at least once
- [ ] `datetime64[ns]` forced before `.view("i8")`
- [ ] no `DatetimeIndex` in a `DataFrame` dict

## Related

- [[Spread drag]] · [[R unit]] · [[Gate]] · [[Data inventory]]
