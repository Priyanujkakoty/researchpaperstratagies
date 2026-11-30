---
type: concept
tags: [concept, data, mt5]
---

# Data inventory

What is actually on disk, from the local MT5 terminal, account `9000`
AquaFunded-Server (read-only login).

Files live in:

```
C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal\
  D0E8209F77C8CF37AD8BF550E51FF075\MQL5\Files\
```

## Daily bars — `brk_<SYM>_D1.csv`

Columns: `epoch,open,high,low,close,tick_volume,spread_points`

> [!danger] The D1 spread column is in **points**, not price
> Multiply by the symbol point size. See [[Spread drag]].

| Symbol | Rows | Starts | Point size |
|---|---|---|---|
| USDJPY | 14,422 | 1971-01-04 | 0.001 |
| USDCHF | 14,376 | 1971-01-04 | 0.00001 |
| USDCAD | 8,738 | 1993-04-26 | 0.00001 |
| AUDUSD | 8,737 | 1993-04-26 | 0.00001 |
| NZDUSD | 8,538 | 1994-02-01 | 0.00001 |
| GBPUSD | 5,690 | 2005-01-03 | 0.00001 |
| EURUSD | 4,270 | **2010-06-29** | 0.00001 |

> [!warning] EURUSD starting in 2010 bounds every multi-pair FX test
> A 7-currency panel cannot start before 2010-06-29 here, regardless of what the
> paper's own sample covers. [[ssrn-4771108]] runs 2007–2025 in the paper; the
> test here starts 2010.

## Minute bars with spread — `brk_<SYM>_M1V.csv`

Columns: `epoch,open,high,low,close,tick_volume,spread_points`. 6,000,000 rows
each, ~2010-09 onward.

| File | Rows |
|---|---|
| `brk_EURUSD_M1V.csv` | 6,000,000 |
| `brk_USDJPY_M1V.csv` | 6,000,000 |
| `brk_AUDUSD_M1V.csv` | 6,000,000 |
| `brk_USDCAD_M1V.csv` | 6,000,000 |
| `brk_EURJPY_M1V.csv` | 6,000,000 |
| `brk_XAUUSD_M1V.csv` | 6,000,000 |
| `brk_SPX500_M1V.csv` | 3,301,453 (2012-08-06 → 2026-11-30) |

## Other files, and why they are not used

| Pattern | Problem |
|---|---|
| `brk_*_M5.csv` | **No spread column.** Reaches back to 1999 but unusable for costed tests. |
| `brk_*_M15.csv` | No spread column. |
| `brk_*_M1.csv` | No spread column (the `V` suffix is what adds it). |
| `m15u_*` | Poisoned — wrong timezone handling. |
| `m1s_*` | Poisoned — same. |
| `m1o_*` | Naive UTC + `spread_pips`, inconsistent with the `brk_` family. |

## Timezone

The broker observes **Europe/Athens** DST — UTC+2 winter, UTC+3 summer.

> [!important] Always `tz_convert`, never a fixed offset
> A fixed +2 or +3 is wrong for roughly half the year and silently shifts every
> session-based rule by an hour.

## Not available

- US equity universe or pre-market tape → [[ssrn-4879527]] blocked
- RavenPack sentiment → [[ssrn-2198816]] blocked
- Interest-rate / LIBOR series → [[ssrn-2419243]], [[ssrn-3693753]] blocked
- VIX and VXV levels → [[ssrn-2488539]]'s IVTS filter unreproducible
- SEK and NOK → [[ssrn-1259661]] runs 7 of 9 currencies
- Swap and commission → not modelled anywhere in this repo

## Related

- [[Spread drag]] · [[Known bugs]] · [[Gate]]
