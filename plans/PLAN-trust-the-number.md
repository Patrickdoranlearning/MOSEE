# PLAN: Trust the number (build step 1 of the half-price screen)
**Status**: Ready for Phases 0-3 only (Karen, 2026-12-21, cycle 2). Phases 4-6 wait for Open question 1
**Revision**: 3 (Karen cycles 1 and 2 applied)
**Date**: 2026-12-21
**Mode recommendation**: paranoid (changes valuation and verdicts for every stock)
**Original ask**: "I want to find stocks which have a great margin of safety" · "1-10baggers across 5 year window" · "I feel we have loads of inconsistencies" · "yes we want a minimum of 20% a year gain"
**Definitions**: `plans/DRAFT-one-set-of-definitions.md` (Patrick said yes 2026-12-21)
**Evidence**: `reports/TURNAROUND-CONCEPT-REVIEW-2026-12-21.md`; Astra research session `01a299cf-cadc-7e81-840d-c4a5982f173a`

## Goal
The margin-of-safety figure can no longer come out falsely high because data is missing, a bad result was dropped, one year was freakish, or the company is a type the engine cannot value. Every verdict that moves is traced to one named cause.

## Non-Goals
- No display changes, new screen, new tickers, or 20% target (steps 2-4). No holdings or yearly check.
- No change to verdict thresholds (0.70 / 0.60 / 0.50, quality 65) or to the 40% return ceiling.
- No proper property or bank valuation method. They stop being valued, nothing more.
- No schema change. No deploy, push or database write.

## Approach
Six changes, one commit each, in this order, with the same frozen inputs replayed after each: missing data, property, discount rate, cautious value, normal earnings, survival. The unsafe direction to watch: removing an unreliable low method can make the remaining estimate look **cheaper**. So method eligibility, confidence and BUY eligibility change together in each commit.

Rejected:
- *Weighted average as cautious value* (revision 1 of this plan): it contradicts Patrick's own decision D2 of 2026-06-12, "winner = price below the credible floor", which was never built. Cautious value is the **lowest credible method**. Patrick to confirm before Phase 4 starts, because the definitions page he approved said average.
- *Removing the cautious-case rate premium* (Astra, part F): cautious cases use 12-13%, above the 10% base. Removing that raises cautious value. **Keep the premium.** "10% everywhere" means one base rate.
- *Falling back to an older year when the latest is missing*: hides the gap. Unknown stays unknown.

## Supersedes
- `PLAN-bagger-methodology.md` task 4.1 and OQ3 (closed: 10%, not 9.5%) and OQ9 (closed: mortgage REITs are gated).
- `PLAN-world-class-mosee.md` D2 / task 0.4: built here at last. Its range-position verdicts (3.8b) are not.
- FIXED-REGISTRY "Financials sector gate": the WATCHLIST cap stays; valuation, margin and buy-below become null. Covered by the approved definition "Property, banks, insurers: not valued". Update the entry when this ships.
- `PLAN-quality-capitulation.md` Non-Goal "does not gate BUY/SELL", for the shared survival checks only.

## Invariant Checklist
- [ ] Dual-stack schema: not touched. New detail goes in the existing `all_metrics` / rationale JSON.
- [ ] NaN/Inf: test the latest-period **cell** for NaN, not only whether the row exists. An explicit zero is a real zero.
- [ ] Range order: conservative <= base <= optimistic after the floor is removed. No infinity: `range_width` returns None at base 0.
- [ ] Rate limiting: no new Yahoo calls.
- [ ] Verdict consistency: gates and thresholds disclosed in the rationale. Web reads the stored gates; confirm a null valuation renders.
- [ ] No look-ahead: normal earnings use only statements in the snapshot.
- [ ] Registry: re-verify FX never-fabricate, single analysis engine, NaN earnings gate, NII/interest, loss-maker growth, unknown ROE/book, financials gate, two-method minimum, missing-rows, negative-equity buyback, price-free business quality, confidence bonus, single MIN_VALUATION_METHODS, Market MoS same currency (`analysis_runner.py:317-325`), rationale discloses the real threshold, ROE and D/E None, scuttlebutt capital stewardship, history-depth chain.

## Phases (paths relative to `MOSEE/`)

### Phase 0: Freeze the inputs
| Task | Files | Agent | Notes |
|---|---|---|---|
| 0.1 Script that saves raw inputs (statements, prices, info, FX) per ticker and replays the engine from them offline | `scripts/` (new) | Astra | No database. Calls the real `run_single_analysis` with `db_client=None`. Patch `get_stock_data`, `fundamental_downloads`, `resolve_cik`, `get_reporting_currency`, `get_exchange_rate_to_usd`, `get_shares_outstanding`, `get_scuttlebutt_info`; save `ticker_info`; pin the clock (`analysis_runner.py:685`). Imports are function-local, so patch the source modules. **Also save the raw EDGAR companyfacts, Yahoo timeseries and full yfinance statements**, so 1.1 and 5.3 replay from the same freeze through the real parsers |
| 0.2 Capture and baseline | `reports/before-after/` | Claude (needs network) | Frozen 12 in STATUS.md, plus LEG.DE, one REIT, SYF, SUS.ST, NELLY.ST, ABDP.L, DUE.DE (not in the universe file: supply industry by hand), and a cash-burning non-biotech. Record which tickers carry unusual-item, tax-effect or normalised-income rows; no source maps them today |

**Exit**: replay with no code change gives identical output twice. Any ticker Yahoo cannot supply is listed, not replaced silently.

### Phase 1: Missing means unknown
| Task | Files | Agent | Notes |
|---|---|---|---|
| 1.1 Total liabilities, total debt, capex unknown when absent | `data_retrieval/fundamental_data.py:441-611, 788-825, 1229-1345`; `data_retrieval/sec_edgar.py:217-228` | Astra | Drop the "Total Liabilities And Stockholders Equity" alias. Long-term debt alone is not total debt |
| 1.2 Method drops out with a stored reason | `fundamental_analysis/valuation.py:197-256`; `analysis_runner.py:304-369, 396-437, 456-555, 590-654, 840-897, 1019-1054` | Astra | No liabilities: no book value. No capex: no FCF method or owner earnings |
| 1.3 Consumers survive unknown | `fundamental_analysis/{indicators,magic_formula,normalized_earnings}.py`, `scoring/{business_quality,scuttlebutt,quality_capitulation}.py`, `mosee_intelligence.py`, `capitulation.py` | Astra | Keep the 8-point confidence deduction per missing row |
| 1.4 Any method dropped for a missing input caps the BUY side at WATCHLIST, with a disclosed gate | `mosee_intelligence.py:499-595` | Astra | Needed because dropping a low or disagreeing method can raise both the value and the confidence (`confidence.py:232-243`) |

**Tests**: assets 100, liabilities absent: book unknown; liabilities 70: 30. Operating cash 20, capex absent: unknown; explicit 0: 20. Debt 40+10, cash 15, investments 5: net debt 30.
**Exit**: blank Total Liabilities, Capital Expenditure and Total Debt in turn on three frozen tickers. No cautious value or confidence rises unless the verdict is also capped. No BUY-side verdict appears that was not there before.

### Phase 2: Property, banks and insurers not valued
| Task | Files | Agent | Notes |
|---|---|---|---|
| 2.1 Extend the unmodeled-sector gate to `REIT - *`, `Real Estate - *`, `Real Estate Services` | `analysis_runner.py:23-53, 647-650`; `mosee_intelligence.py:597-648, 871-939` | Astra | Null valuation, margin, buy-below and implied return. Verdict WATCHLIST, "sector not modelled". Too little data stays INSUFFICIENT DATA |
| 2.2 A null margin must not crash | `mosee_intelligence.py:139, 742-784, 950, 976-984`; check the web reads null | Astra | `analysis_runner.py:1066` swallows the error and the stock silently vanishes |

**Exit**: LEG.DE, the REIT, JPM and USB **each return a row** with WATCHLIST and null margin, buy-below and implied return. A software control is unchanged.

### Phase 3: One base discount rate
| Task | Files | Agent | Notes |
|---|---|---|---|
| 3.1 `DISCOUNT_RATE = 0.10` in `constants.py`, used by PAD, DCF and the range defaults | `fundamental_analysis/valuation.py:26,78,131`; `valuation_range.py:430-450, 632-665, 721-750` | Astra | The ranges already run at 0.10 because the runner passes no rate. Do not thread one through. Cautious and optimistic offsets unchanged |

**Tests**: 110 in one year is worth 100; owner earnings 10 at zero growth, base case, is worth 100.
**Exit**: composite ranges identical to Phase 2. Only the PAD/DCF side values, and confidence through them, move.

### Phase 4: Cautious value is the lowest credible method (starts only after Patrick confirms)
| Task | Files | Agent | Notes |
|---|---|---|---|
| 4.1 Conservative = lowest conservative among credible methods. Base and optimistic stay weighted averages. Remove the upward floor | `valuation_range.py:123-230` | Astra | Credible = method confidence MEDIUM or HIGH. If fewer than two are credible, use the lowest of all methods. **Cautious value = the lower of the lowest credible method and the Phase 3 weighted average**, so ignoring a method can never raise it. An ignored method is named in the rationale. Today "credible" only ever excludes P/E when quality is under 50: the other methods have fixed confidence (`valuation_range.py:460, 544, 609, 672`) |
| 4.2 Cash burn is a flag, **not** a zero-value range | `valuation_range.py:714-768`; `mosee_intelligence.py:889-984` | Astra | Keeps it out of every method count (`valuation_range.py:266, 270, 276`; `mosee_intelligence.py:939, 1143`). Test the average free cash flow over the years held: negative = no cautious value, margin null, reason "burns cash". One negative year with a positive average uses the average, but that method does not count towards `MIN_VALUATION_METHODS` and caps the BUY side at WATCHLIST until Phase 6 tests its cash runway |
| 4.3 Verdict for a cash burner | `mosee_intelligence.py` | Astra | If the earnings-power gate already gives a bearish verdict, that stands. Otherwise INSUFFICIENT DATA with the reason |
| 4.4 `profile.py` may not turn INSUFFICIENT DATA into BUY | `profile.py:466-482` | Astra | Local report only |

**Tests**: MEDIUM methods 100, 60, 20 = 20. HIGH 100, MEDIUM 60, LOW 20 = 60 with the LOW one named. MEDIUM 100 and 100, LOW 10 = 82 (the average), not 100. Base 100, cautious 30, quality 80 stays 30. Cash flow +10, +10, -5 uses +5; +2, -5, -9 = burns cash.
**Exit**: no stock's cautious value rises, except where a one-year negative cash flow is replaced by its average, each listed. No ticker leaves INSUFFICIENT DATA or gains a BUY-side verdict in this phase. Count the companies left with no value for burning cash, and how many of those are profitable.

### Phase 5: Normal earnings (three commits)
| Task | Files | Agent | Notes |
|---|---|---|---|
| 5.1 Under 6 years of statements: BUY side capped at WATCHLIST, "short history: research only" | `mosee_intelligence.py:499-595` | Astra | First, because it can only tighten |
| 5.2 One normal-earnings figure feeds EPS, ROE, earnings yield, payback, PAD and owner earnings | `fundamental_analysis/normalized_earnings.py:415-656`; `analysis_runner.py:285-353, 419-518, 642-743, 804-897` | Astra | Replaces the outlier swap at `analysis_runner.py:339-350`. Under 6 years, **or** when the module refuses (`normalized_earnings.py:550, 582`): the lower of latest and average, BUY side capped. Latest figures stay visible beside it |
| 5.3 Remove one-off gains only where a statement line shows them | `data_retrieval/{yahoo_timeseries,fmp_client,sec_edgar,fundamental_data}.py` | Astra | Skip a source that has no such line. Never infer a gain from a sharp rise. Never subtract overlapping lines twice |

**Tests**: income 75 for five years then 175, **no** gain line: the module's own through-cycle answer, asserted by hand, and below 175. Same with a 100 after-tax gain line: normal 75; ten shares: EPS 7.50; equity 500: ROE 15%.
**Exit**: list every ticker where normal earnings are **above** the latest year. That is the one change that can make a stock look cheaper; quant-reviewer signs each one.

### Phase 6: Survival before BUY
| Task | Files | Agent | Notes |
|---|---|---|---|
| 6.1 Shared survival checks returning **pass, fail or unknown**, run before the verdict | extract from `scoring/quality_capitulation.py:108-121, 284-342, 716-732`; `mosee_intelligence.py:499-595, 736-786` | Astra | Interest cover 1.5x, debt 5x current and 3.5x normal EBITDA, six quarters of cash when burning. Capitulation keeps treating unknown as pass (`:297, 307, 322`), so its scores do not move. The verdict treats fail **and** unknown as a WATCHLIST cap. Verified debt-free needs no interest test |

**Tests**: cover 1.49 fails, 1.50 passes; 5.01x fails; burn 40 with cash 59 fails, 60 passes. Capitulation scores identical before and after.

## Verification
- After each phase: full tests, replay, and a table of old and new cautious value, margin, confidence and verdict with the single cause of each move. An unexplained move stops the work.
- After Phase 6: count how many tickers are blocked by **unknown** rather than **bad** data, split US and non-US. Patrick sees this before merge.
- quant-reviewer approves phases 1, 4, 5 and 6 and the final result. `web` type-check and build, with a null-valuation stock opened on its page.
- Methodology stamp (`scripts/run_weekly_analysis.py:102`) updated so old and new rows are never compared as like for like.

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Almost nothing is a BUY, mostly from missing data | High | The unknown-versus-bad count, shown to Patrick before merge |
| European companies all become research only (Yahoo gave 4 years in August) | High | Counted in Phase 5. Deeper data is a paid choice for Patrick (FMP key) |
| A dropped method makes the rest look cheaper | High | Phase 1 exit test |
| Normal earnings flatter a business in permanent decline | Medium | Keep the module's structural-decline refusal; Phase 5 list |
| Another session edits the same files | Medium | Build in lane `job/trust-the-number`; re-check git status before each commit |

## Open for Patrick
1. **Before Phase 4**: cautious value = lowest credible method (his June decision), not the average? Book value will usually be the lowest for companies with few physical assets. Accept that, or exclude it by a named rule? And is it right that a profitable company investing so heavily that cash flow is negative on average gets no value?
2. Later: pay for deeper European history, once the count shows how many stocks it would open up?
