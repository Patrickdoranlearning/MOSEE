# PLAN: Customers' prepaid money is not the company's cash

**Status**: Built on `job/prepaid-cash` (2026-12-27). Approved in outline by Patrick. Not released.

## Problem
Net cash is cash less debt. A tour operator holding customers' deposits looks rich. Jet2, March 2026: cash and deposits 3,291m, debt 1,280m, so "net cash" 2,012m (GBP). Customers' prepayments are 2,142m of it. Since "Net cash passes the debt check" (registry), that false net cash can also pass the average-profit debt limit.

## Rule
1. **Amount**: Yahoo's "Current Deferred Revenue" for the latest balance sheet. Without it, a ceiling: current liabilities less current debt and leases, payables and accruals, provisions and current pensions, never below 0. Never more than the cash and investments there are.
2. **Debt and cash checks**: a check that passes with that money in the cash, and would not pass without it, reads "unknown", with the reason "cash may be customers' money". That caps the buy side at WATCHLIST. It never causes a "fail", because a failed check above the middle value means REDUCE, and nothing about the business got worse. The saved net debt and leverage stay as reported.
3. **Net cash per share** (Lynch points, stock page): the reported figure comes off. With only a ceiling it stays as it is, and the page says it may be customers' money when the ceiling is at least the net cash or a check is in doubt.
4. Banks, insurers and property are untouched. Missing payables or current liabilities: no ceiling, and everything as today.

## Study (read-only, saved ratings of 22 to 25 December, 4,664 non-financial stocks)
- Labelled figure found for 1,502. 61 of the 1,325 stocks passing the debt check stop passing.
- Labelled, else ceiling: 238 stop passing, Jet2 included. No current rating changes in either case.
- Where the label exists, the ceiling is 1.0x (quartile 1), 1.1x (median), 2.0x (quartile 3) and 5.5x (90th percentile) of it.
- Jet2: ceiling 2,161.6m, reported 2,142.3m.

## Files
`data_retrieval/fundamental_data.py` (two figures), `analysis_runner.py` (pass them in), `scoring/quality_capitulation.py` (`survival_checks`), `mosee_intelligence.py` (gate note), `constants.py` (methodology version), web text for the reason and "Net Cash/Share", tests, registry note.

## Council (2026-12-27)
- **Actuary**: sound with changes, all built. The cash runway uses own cash too. The ceiling is only tried after the reported result. No ceiling when payables are missing. The Magic Formula and the capitulation screen stay as they are: that is a separate change, to be measured by itself, with the reported figure only.
- **Data engineer**: keep "Other Current Liabilities" in the ceiling, as prepayments often sit there.

## Known gaps
- The reported figure can be only part of the money: Delta's covers loyalty points, not tickets sold in advance.
- Money held for others inside payables (Airbnb) is missed.

## Gates (2026-12-27)
- **quant-reviewer**: PASS with one condition. The first build let a reported figure fail a check, which would have moved OTIS, ARHS, CDW and PSN from HOLD to REDUCE. Now it can only block a buy. 400,000 random cases: no check ever improves, no failure is ever removed.
- **Astra**: 5 faults. Fixed: "Current Deferred Liabilities" no longer counts as a reported figure (it can hold tax), leases listed apart count as debt, a check that is only not known no longer shows as FAILED on the site (every stock), and the runner now has a test. Not changed: the saved cash runway keeps all the cash in, like the other saved figures. The report shows it unless that check is in doubt, and then shows the reason instead. A second look found 5 smaller points, all fixed.
- Not run live: a bank, an insurer and a property company (Yahoo and SEC could not be reached). Tests cover them.

## Result with the built code (saved ratings of 22 to 25 December, 4,881 non-financial stocks)
- Pass the debt and cash checks: 1,325 before, 1,083 after. All 242 read "unknown": 178 on a ceiling, 64 on a reported figure. No check newly fails.
- None of the 242 is a buy, so no buy is lost, and no stock becomes REDUCE or SELL because of a check. Jet2 now reads "unknown".
- Net cash per share falls for stocks with a reported figure, which costs some of them Lynch points. At most 7 cross a score line (60 or 65), none of them under half its middle value.
