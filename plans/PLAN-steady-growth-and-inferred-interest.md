# Plan: steady growers and the missing interest line

Status: Ready (quant-reviewer APPROVED WITH CONDITIONS on both changes, 2026-12-22; conditions are written in below)

Patrick agreed both changes in principle on 2026-12-22. Munger and Lopez de Prado reviewed them the same day: both say do it, with conditions. This plan is the rule to build.

## What the council found
- The "11% growth" cut-off in `PLAN-trust-the-number.md` is wrong. With constant margins and 10 years of EBIT and gross profit, refusal starts at 14.9% growth (19.5% with 8 years, 28.5% with 6). Measured by simulation.
- Lifting the research cap alone unblocks nothing: a refusal leaves `normal_ebitda` empty, so "normal leverage" is unknown and survival still blocks BUY.
- No stock in the frozen 20 is refused for dispersion, so they cannot validate Change 1.
- A steadiness test on 10 points cannot tell real growth from a decade-long upswing (35-74% admitted in simulation) or from high inflation (88% admitted). The rule limits this; it does not remove it.

## Shared condition: low-inflation reporting currency
Both changes apply only when the original reporting currency is on a fixed list: USD, EUR, GBP (and GBp), JPY, CHF, SEK, DKK, NOK, CAD, AUD, NZD, SGD, HKD, TWD, KRW, ILS. Unknown or unlisted: today's behaviour stays.

## Change 1: steady growers
All must hold; any missing input keeps today's block.

1. `calculate_normalized_earnings` returns a structured refusal code for every refusal path. Only `dispersion` qualifies. Never match on note text.
2. At least 8 consecutive fiscal years ending in the latest, within the 10-year window, of revenue, EBIT and net income after one-off gains. All positive.
3. At most one down year each in revenue and in EBIT. The down year is no worse than 5% for revenue and 15% for EBIT. The latest year is not down in revenue, EBIT or net income.
4. Each half of the window supplies at least one third of total log growth, for revenue and for EBIT.
5. Latest EBIT margin is at most 1.25x the window median.
6. Not bought growth, on the years held. Year-end share count (split-adjusted): earliest and latest observation in the window, at least 3 years apart, grew at most 2% a year. Goodwill and intangibles: earliest and latest observation, at least 3 years apart; the rise is at most 25% of net income summed over the same span. Either row absent or under 3 years apart: today's block stays.
7. Value on min(latest, five-year mean), as now. Normal EBITDA = min(latest, five-year mean) EBITDA, then the existing 3.5x limit. The fallback path stores this figure as `normal_ebitda` in `earnings_audit`. If unknown, survival stays unknown.
8. Method name `steady growth`. Confidence capped at LOW. No implied return, so the row stays out of the Doubler and minimum-return filters. The verdict is at most BUY, never STRONG BUY. The verdict and `return_screen.research_capped` read the same flag.

## Change 2: missing interest line
1. Applies only when the interest figure is missing (not zero, not odd-signed), total debt is known and positive, income and balance sheet share a fiscal year, and the company is not a gated financial.
2. Cautious EBIT = the lower of latest EBIT and operating income where both exist, less stated one-off gains.
3. Debt = the higher of the last two year-ends. If the earlier one is missing, use the latest and say so. Use Total Debt as held; no separate lease confirmation.
4. Pass if cautious EBIT >= 25% of that debt (1.5x cover holds up to a 16.7% rate). Otherwise unknown, never fail.
5. Stored as `interest_cover_basis: "inferred"` with the EBIT, debt and rate used. `interest_coverage` stays empty. The gate text says "pass (estimated)".
6. Quality scores, the capitulation screen and the `unknown interest` guard in `_earnings_basis` do not change.

## Not both at once
A stock that needs both changes to reach BUY stays on WATCHLIST for now, and is listed separately in the frozen-set review. quant-reviewer would drop this cap because the two risks are independent; Munger would keep it. Kept as the stricter choice until the released stocks have been read, then Patrick decides.

## quant-reviewer decisions
- No further haircut on min(latest, five-year mean); the BUY ceiling is the protection against a long upswing.
- LOW confidence does not block BUY (only SPECULATIVE does), so Change 1 is not inert. It keeps the row out of the Doubler preset.
- In practice Change 1 is US-only until deeper non-US history is held: no non-US name in the frozen set has 8 years.

## Build order
1. Refusal codes, no behaviour change (replay byte-identical).
2. Change 2.
3. Change 1.

## Checks
- Unit tests: every refusal path stays blocked, every threshold boundary, gaps and NaN, 7 versus 8 years, survival passing end to end, zero versus missing interest, mismatched years, the not-both rule.
- Fixed-seed synthetic series: cyclical at peak, one-off step, late boom, growth then drop, high inflation, long upswing. Admission rates are reported, not tuned.
- Frozen 20-stock replay, warehouse old, new and none: only names with a missing interest line may move.
- A new frozen set chosen before any result is seen, including past failures. Every stock released by either rule is listed and read.
- Thresholds are not tuned to admit named stocks. Every variant tried is logged here.

## Test set, fixed before any result was seen (2026-12-22)
- **Growers still going**: NVDA, META, GOOGL, AMZN, NFLX, MA, FTNT, ANET, NOW, LRCX, KLAC, MPWR, DECK, MEDP, FICO, ISRG, CPRT, ODFL, COST, MNST.
- **Growth that broke or halved**: ENPH, SEDG, ALGN, EPAM, PYPL, ETSY, ILMN, FIVE, DG, SMCI, REGN, INTC.
- **Peaks and cyclicals**: MU, AMD, BLDR, TPL.
- **Bought growth**: AVGO, CRM, POOL, TMO.
- **Second test, past dates**: for each name, cut the annual figures at every earlier fiscal year with enough history and ask whether the rule would have released it then. Compare the value used with the mean net income of the next three years. Later restatements are in these figures, and the list only holds companies that still exist, so it flatters the rule.

## Results (2026-12-22)
- **40 names, old engine against new**: no verdict or valuation changed. 17 were refused for dispersion; the steady-growth rule released one (MEDP), which stays REDUCE on price (14.5x cautious value) and is under the not-both cap. Interest cover was inferred for MPWR, MEDP, CPRT, ALGN, EPAM and CRM; survival moved from unknown to pass for CPRT, ALGN, EPAM and (with the steady-growth figure) MEDP.
- **Fix after the first run**: the build demanded a stated EBITDA line, held for only 4 years. Missing years are now EBIT plus depreciation, where both exist, as quant-reviewer described. No threshold changed.
- **Past dates**: 348 company-years with enough EBIT history. Four passed conditions 1-5 (GOOGL 2023; MEDP 2023, 2024, 2025). In the three with later results, the later mean net income was 1.8 to 2.3 times the value used. That is two companies, so it proves nothing about the rule's hit rate.
- **What blocks the rest**: among the refused 40, mostly EBIT falling more than once (7) or a year of nil or negative EBIT in the window (6).
- **GOOGL multi-class check**: shares used 12.294bn, consistent with all classes together. Closed.
- **Final gate (quant-reviewer, 2026-12-22)**: Change 2 APPROVED. Change 1 APPROVED on correctness, with the advice to hold it: safe, but too narrow to do the job it was written for. Change 2 ships alone from `job/interest-cover`. Change 1 waits on `job/steady-growth` for Patrick's decision.
