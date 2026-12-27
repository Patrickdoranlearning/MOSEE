# Insurer valuation: before and after (2026-12-27)

Plan: `plans/PLAN-insurer-valuation.md`. Stamp: `insurers-1`.

## Result
- **21 of 168 insurers now show a value.** 147 still do not, each with its reason.
- **No verdict changed.** Every insurer stays WATCHLIST. None can be a BUY, SELL or REDUCE.
- **Nothing else moved.** 20 frozen companies (technology, banks, property, biotech, five currencies) replay identically, field by field.

## Valued (US dollars per share, real engine, prices of 24-26 December)
| Insurer | Cautious | Base | Optimistic | Price | Cautious / price |
|---|---|---|---|---|---|
| ACGL | 62 | 88 | 111 | 103 | 0.60 |
| ORI | 20 | 28 | 36 | 39 | 0.52 |
| CINF | 88 | 134 | 163 | 181 | 0.49 |
| AFG | 71 | 98 | 113 | 147 | 0.48 |
| UVE | 21 | 34 | 42 | 45 | 0.46 |
| SIGI | 46 | 60 | 68 | 103 | 0.45 |
| MKL | 846 | 1,367 | 1,719 | 1,886 | 0.45 |
| SAFT | 45 | 62 | 70 | 104 | 0.43 |
| RLI | 27 | 39 | 48 | 62 | 0.43 |
| HMN | 19 | 28 | 33 | 47 | 0.41 |
| BRK-B | 241 | 375 | 461 | 588 | 0.41 |
| WRB | 27 | 36 | 43 | 75 | 0.36 |
| TRV | 135 | 181 | 214 | 386 | 0.35 |
| THG | 74 | 108 | 127 | 227 | 0.33 |
| ALL | 82 | 145 | 198 | 264 | 0.31 |
| PGR | 70 | 103 | 148 | 230 | 0.30 |
| HIG | 38 | 71 | 96 | 129 | 0.29 |
| DGICA | 4 | 9 | 13 | 17 | 0.26 |
| MCY | 15 | 40 | 62 | 73 | 0.21 |
| GBLI | 2 | 11 | 19 | 20 | 0.10 |
| UFCS | 2 | 12 | 20 | 48 | 0.05 |

A BUY would need 1.43 in the last column, so the "never a BUY" cap changes nothing today.

Small differences from the plan's table (BRK-B 245 -> 241, ACGL 68 -> 62) come from Astra's review: book value is now divided by the share count on the same balance sheet, not today's count after buybacks.

## Not valued
| Reason | Count | Examples |
|---|---|---|
| Life, specialty and similar types | 69 | MET, AFL, GNW, BHF, MBI, NMIH, EIG, RYAN |
| Fewer than 8 years of accounts in a row | 61 | BBSE3.SA, 8766.T, ALV.DE |
| Equity moved too much in one year | 9 | CB (2016 merger), KNSL, RNR, RGA |
| Negative equity in the window | 6 | LMND, ROOT, KMPR |
| Returns too low or uneven | 1 | AIG |
| Book value mostly goodwill | 1 | STC |

## How it was checked
- All 21, plus 17 insurers that must be refused, through the real engine on frozen inputs, with the stored 10-year history fed in by the nightly run's own path.
- 20 non-insurers and banks replay identically, field by field.
- The method alone on stored data for all 168.
- Council (Buffett, Actuary, Lopez de Prado), Karen on the plan, Astra and quant-reviewer on the build.
- Not checked: whether the values predict returns. Survivors only, and the last ten years were kind to insurers.
