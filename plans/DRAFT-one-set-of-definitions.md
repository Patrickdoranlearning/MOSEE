# One set of definitions, then the half-price screen

**Status**: Draft. Patrick said yes on 21 Dec 2026 and set the minimum at 20% a year. Next: a plan for step 1, then the usual plan check and the quant-reviewer gate.
**Date**: 21 Dec 2026
**Replaces**: the 0-7 score and new screen in `HANDOVER-turnaround-screener.md`
**Evidence**: `reports/TURNAROUND-CONCEPT-REVIEW-2026-12-21.md`

**Goal, in Patrick's words**: "I want to find stocks which have a great margin of safety" and "1-10baggers across 5 year window".

## Part 1: The definitions

Limits marked * are proposals that have not been tested on past results.

| Term | The one meaning | What happens today |
|---|---|---|
| Margin of safety | How far the price is below cautious value. EUR 50 price, EUR 100 value = 50%. Higher is better. | LEG.DE shows +265% and 27% on one page |
| Upside | Shown separately, never called margin of safety | Snapshot calls upside "Margin of Safety" |
| Cautious value | The lowest credible method, and never above the average (Patrick, June and 21 Dec 2026). Never raised. Book value is left out when a company has few physical assets and earns well on its equity *. | An average; can be raised; bad results are dropped |
| Heavy investors | Profitable, but cash flow negative on average: no margin of safety, listed as research only (Patrick, 21 Dec 2026) | Cash-flow value silently dropped |
| Half-price test * | Price is at most 50% of cautious value | Verdict uses 70% (tighter for risky companies); Doubler accepts 100% |
| Earnings used | Normal earnings over several years, one-off gains removed | Latest year drives two methods |
| Discount rate | 10% everywhere | Verdict uses 10%; the two side methods (PAD, DCF) use 4% |
| Growth in cautious value | Existing limits stay | 15%, 20%, 6% and 5% limits in different methods |
| Growth in the upside case | Shown separately, only with evidence | No separate case |
| Target return | At least 20% a year (Patrick, 21 Dec 2026), which is about 2.5x in 5 years. Before tax. Label 2.5x, 5x (38% a year) and 10x (58%). | Doubler asks 14.87%; anything above 40% a year is hidden |
| Half price is not enough alone | Half price rising to full value in 5 years gives 14.87% a year. To reach 20%, the value must also grow about 4.5% a year, or the price must be about 40% of value. Dividends count towards the 20%. | Not shown anywhere |
| Two kinds of bargain | "One-off": the gain comes mostly from the price recovering. "Keeper": the business can keep growing its value for decades. Patrick will hold a real winner for 50 years, so keepers rank first. How to tell them apart is still to be designed and tested. | Not separated |
| Good business | Business quality of 65 or more, with no price in the score | Older rows use a different score |
| Missing figures | Unknown, never zero | Missing liabilities and capital spending become zero |
| Debt and cash | All borrowings; cash plus short-term investments; leases shown separately | Several versions |
| Property, banks, insurers | Not valued until there is a proper method. Property & casualty, diversified and reinsurance insurers have one since 2026-12-27 (`MOSEE/insurers.py`): a value, never a BUY | Banks and insurers capped; 438 property companies are not |
| Company size | The six bands in the main engine | Local report uses five with other names |
| Currency | Value in dollars, show in the listing currency at a dated rate | Everything shown in dollars; one chart puts $ on local prices |
| Fresh | Price no more than 7 days old * | Up to 28 days old |
| Short history | Under 6 years: research only, never a buy * | Left out of Capitulation |

## Part 2: Build order

1. **Make the number trustworthy.** Missing-means-unknown, no raised values, normal earnings, property rule, survival checks taken from Quality Capitulation. Before and after comparison on the frozen sample, plus LEG.DE.
2. **Make every page agree.** One shared definition for engine, screens, stock page and PDF. Tests fail if they drift. Correct currency display.
3. **Get the right companies in.** Add SUS.ST, NELLY.ST, ABDP.L and DUE.DE, then more Nordic, German and UK small companies. Small companies get an equal turn in the refresh. Prices weekly. Database space is no longer a limit: moved to Supabase on 21 Dec 2026.
4. **Half-price screen.** Survive, good business, half price, then rank. Must also reach 20% a year on the base case. Show 2.5x, 5x and 10x cases with the growth each one needs. The Doubler limit moves from 14.87% to 20%. Extends the current screener.
5. **Honest test.** Freeze the rules. Test every stock that halved in past periods, failures included. SUS is one check, not the target.
6. **Clues beside each stock, never added up.** Swedish insider buying first, then falling share count and improving operations. Missing data shows as unknown.

## Left out for now

- The 0-7 score, analyst upgrades and customer results: they arrive late or say little about value.
- UK news from Investegate or the London Stock Exchange site: their terms ban automated collection. A licensed feed would be needed.
- German insider data: BaFin's pages could not be opened, so access is unknown.

## Known limits

- Past statements as first published, and delisted companies, are not in the current data. Step 5 may need a paid source.
- Yahoo gave about four years of profit figures for the European companies tested in August, so many will be research only.
- Changing the reopened decision against a high-growth screen (`PLAN-bagger-methodology.md`, Non-Goals) needs Patrick's yes. Steps 1-3 do not depend on it.
