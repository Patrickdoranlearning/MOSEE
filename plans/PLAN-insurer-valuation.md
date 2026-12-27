# PLAN: Value property and casualty insurers
**Status**: Ready (Karen 2026-12-27, cycle 1: Ready with edits; all 8 applied)
**Date**: 2026-12-27
**Mode recommendation**: paranoid (new valuation method)
**Original ask**: Patrick on Berkshire, 2026-12-27: "I don't like that we can't model this... we should easily be able to value it." Then: "build the insurer valuation".
**Council**: Buffett, Actuary, Lopez de Prado (2026-12-27). Data: 168 insurers in the live database.

## Goal
Insurers whose own record supports a value show a valuation range and margin of safety. Every other insurer says in one line why it has none.

## Non-Goals
- Banks, REITs, asset managers, brokers, life and specialty insurers: still not valued.
- No BUY, and no SELL/REDUCE/AVOID either. The verdict for every insurer stays what it is today (WATCHLIST or INSUFFICIENT DATA).
- No new quality score. The current grade uses factory measures (gross margin, capex) and is unfair to insurers; changing it is a separate decision.
- No separate Berkshire method (investments per share plus operating businesses). Needs segment figures we do not hold.
- No schema change, no new Yahoo or SEC calls.

## The method (one method, not two)
Book x ROE / k and average earnings / k share the same net income, so the council counts them as one. Confidence is always LOW.

One definition for the whole series: the shareholders' equity row (`Stockholders Equity`) and `Net Income`, which SEC and Yahoo both carry. Never `Common Stock Equity` in the series: only Yahoo's years have it, so 2021-22 would join two definitions (ALL's seam read -38% instead of -30%).

Window: the latest consecutive years with equity at both ends and net income, up to 10. No bad year is dropped.
- ROE of a year = net income / average of opening and closing equity
- `mean`, `median`, `se` = sample standard deviation / sqrt(years)
- `R` = min(mean, median, 20%)
- Book per share = latest `Common Stock Equity` (preferred excluded) / `Ordinary Shares Number` on the same balance sheet (BRK-B: x 1,500, its accounts count A shares). Today's count must be within 20%, which catches splits and wrong counts. Unknown: not valued
- Cautious = book per share x (R - se) / 12%
- Base = book per share x R / 10% (`DISCOUNT_RATE`)
- Optimistic = book per share x (mean + se) / 10%
- Margin of safety = price / cautious. No growth credit. Stated book with stated ROE; tangible book is only a gate.

Where the council split: cap on R (Buffett 15%/20%, LdP 20%, Actuary a fade) -> 20%. Cautious (Actuary subtracts se from a longer mean, LdP from R) -> LdP. The Actuary's shock-year test (-25% year, refuse if cautious falls over 35%) refuses almost every insurer, Berkshire included -> not used, recorded here.

## Not valued, with the reason shown (first match wins)
| Rule | Reason shown | Catches |
|---|---|---|
| Industry is not Property & Casualty, Diversified or Reinsurance | "Sector not modelled" (as today) | Life, Specialty, brokers |
| Newest year lacks profit or equity | "YYYY accounts are not complete yet" | the weeks between results and full accounts |
| Fewer than 8 ROE years | "needs 8 years of accounts, has N" | BBSE3.SA, 8766.T, ALV.DE |
| Latest accounts more than 2 calendar years old | "latest accounts are from YYYY" | delisted, stale data |
| Equity <= 0 in any window year | "negative equity in YYYY" | GSHD, LMND, KMPR |
| Tangible book missing or < 50% of equity | "book value is mostly goodwill" / "tangible book unknown" | STC |
| Equity up > 50% or down > 40% in a year | "equity jumped in YYYY: accounts not comparable" | CB (2016 merger), RNR, EG |
| R - se <= 0 | "returns too uneven to value" | AIG |
| Latest ROE < half of R | "latest year far below normal" | the shape of reserve trouble |
| (Equity change + dividends + buybacks) / net income < 0.6 | "reported profit did not reach book value" | hidden losses |

The last check: a missing payout line is unknown, not zero, and leaving it out can only lower the ratio. So 0.6 or more passes even with gaps; below 0.6 refuses when every payout is known, and when some are not the gate says "profit-to-book check not possible".

## Expected results (written before the build, from stored data)
21 of 168 valued, 0 BUY: ACGL ORI CINF AFG MKL UVE SIGI RLI SAFT BRK-B HMN TRV WRB THG ALL PGR HIG DGICA MCY GBLI UFCS. Per share, cautious / base / optimistic, against price: BRK-B 245 / 381 / 468 v 578. ACGL 68 / 97 / 123 v 101. MKL 871 / 1408 / 1769 v 1839. TRV 143 / 192 / 227 v 379. PGR 71 / 105 / 151 v 225. ORI 21 / 29 / 37 v 38. The best cautious value / price is ACGL at 0.68; a BUY would need 1.43. Figures move a little with a fresh price or share count.

## Phases (one commit each)
| Task | Files | Notes |
|---|---|---|
| 1 Pure method | `MOSEE/insurers.py` (new), `tests/test_insurers.py` (new) | `value_insurer(metrics)` returns a value or a reason. No imports from the runner |
| 2 Feed it | `MOSEE/analysis_runner.py` `financial_statements` | Add yearly common equity, tangible book, common net income, dividends paid, buybacks, straight from the statement frames; missing stays missing, never 0 |
| 3 Hook | `MOSEE/mosee_intelligence.py` `outside_model` branch, `_determine_verdict`, `compute_implied_annual_return`; `MOSEE/valuation_range.py` | Build the composite with a named constructor that sets the three values and LOW confidence itself: the normal path would mark one method SPECULATIVE and clip the optimistic value by the industrial quality score. Gates: "Insurer value" (passed) and "Reserves and solvency" (failed: not checked). Summary: "WATCHLIST: valued on book value and return on equity. Claims reserves and solvency are not checked, so this is never a BUY." For the three industries, a refusal reads "Insurer not valued: <reason>"; other financials keep "Sector not modelled". `buy_below` null, `has_margin_of_safety` False. Implied return: explicit `outside_model` guard. INSUFFICIENT DATA rows stay so |
| 4 Web | see "Every place the range shows" | Caveat text comes from one stored field, `insurer_valuation.caveat` in `all_metrics`, so no page invents its own |
| 5 Stamp and docs | `MOSEE/constants.py` -> `insurers-1`; registry entry "Financials sector gate"; `DRAFT-one-set-of-definitions.md` | |

## Every place the range shows
| Place | Change |
|---|---|
| Stock page header, valuation tab, methods card | Caveat beside the range, and the working (years, returns, formula) |
| PDF report | Caveat line under the range; no "Fair" label for insurers |
| Every list (Home, Picks, Stocks, Screener, search) | No room for the caveat, so the value and margin are left out |
| Competitor table | Values shown with a caveat, not ranked or coloured |
| Data and plots pages | Caveat line |
| Home "Closest to a buy", Undervalued filter, Doubler and return screens, capitulation | Insurers stay out (Karen checked: already true). Pinned by a test |
| Listing order | Unchanged: insurers stay with the unvalued stocks |

BRK-B adds: "Its railroad, energy and other businesses are on the books at old cost, so this is probably low."

## Invariants
Range order holds because R <= mean and k is lower in base. NaN/Inf/zero guarded. No look-ahead. Registry: financials gate stays for all others; FX never fabricated; single engine; two-method minimum is not weakened (the insurer branch never reaches a directional verdict); Home "Closest to a buy" must exclude insurers (failed gate).

## Verification
Precondition: real inputs for 43 companies in `~/mosee-lanes/frozen-insurers-2026-12-27c`, with the 10+ year histories the live database holds fed through the engine's warehouse path, as the nightly run does. Plus the 20 in `frozen-2026-12-21`. Replay before and after.
- Zero change to any stock outside the three industries, field by field (except the methodology stamp and the new raw rows of phase 2).
- Zero verdict changes. Zero BUY.
- Must be null, each with its reason: MBI, GNW, BHF, STC, RYAN, GSHD, 8766.T, BBSE3.SA, AIG, MET, NMIH, EIG, JPM, O, AJG.
- Values within 5% of the expected table, or explained.
- Before/after report in `reports/`.

## Risks
| Risk | Guard |
|---|---|
| Hidden under-reserving looks like good profit | Never a BUY; the gate says reserves are not checked; latest-year and profit-to-book rules |
| The last decade was kind to insurers (recent median ROE 14.6% v 10.2% over ten years) | R - se, 12% in the cautious case |
| Berkshire read as "worth $381" | Shown as a range with the conglomerate note |
