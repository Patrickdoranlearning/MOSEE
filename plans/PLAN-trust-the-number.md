# PLAN: Trust the number (build step 1 of the half-price screen)
**Status**: Ready. Phases 0-3 (Karen, 2026-12-21, cycle 2). Phases 4-6 Ready too (Karen cycle 3, edits applied)
**Revision**: 4 (Karen cycles 1 to 3 applied)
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
- *Weighted average as cautious value* (revision 1 of this plan): it contradicts Patrick's own decision D2 of 2026-06-12, "winner = price below the credible floor", which was never built. Cautious value is the **lowest credible method**. Patrick confirmed this on 2026-12-21.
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

### Phase 4: Cautious value is the lowest credible method (Patrick confirmed 2026-12-21: "yes to all")
| Task | Files | Agent | Notes |
|---|---|---|---|
| 4.1 Conservative = lowest conservative among credible methods. Base and optimistic stay weighted averages. Remove the upward floor | `valuation_range.py:123-230` | Astra | Credible = method confidence MEDIUM or HIGH. If fewer than two are credible, use the lowest of all methods. **Cautious value = the lower of the lowest credible method and the Phase 3 weighted average**, so ignoring a method can never raise it. An ignored method is named in the rationale. Today "credible" only ever excludes P/E when quality is under 50: the other methods have fixed confidence (`valuation_range.py:460, 544, 609, 672`) |
| 4.1b Book value left out for companies with few physical assets | `valuation_range.py` (`build_composite_valuation`), `analysis_runner.py` | Astra | All must hold: (net PP&E + inventory) / total assets < 20%; **ROIC >= 12% and ROE >= 15%**, equity positive, total debt known (ROIC at `analysis_runner.py:427` counts debt and goodwill, so borrowing or buybacks cannot buy a pass); both tests hold in **each of the last three years held**; at least two other positive methods of MEDIUM or better remain, not counting an averaged cash-flow method from 4.2. Net PP&E, inventory and total assets must each be present with a non-NaN latest cell, fetched with `default=None` for this rule (`fundamental_data.py:567-585`, `analysis_runner.py:476, 485` turn a missing row into 0 today). Any input unknown: book stays in. Left out of the lowest **and** the average, named in the rationale. No price in the rule. Thresholds are proposals. |
| 4.2 Cash burn is a flag, **not** a zero-value range | `valuation_range.py:714-768`; `mosee_intelligence.py:889-984` | Astra | Keeps it out of every method count (`valuation_range.py:266, 270, 276`; `mosee_intelligence.py:939, 1143`). Test the average free cash flow over the years held: negative = no cautious value, margin null, reason "burns cash". One negative year with a positive average uses the average, but that method does not count towards `MIN_VALUATION_METHODS` and caps the BUY side at WATCHLIST until Phase 6 tests its cash runway |
| 4.3 Verdict for a cash burner | `mosee_intelligence.py` | Astra | If the earnings-power gate already gives a bearish verdict, that stands. **Profitable on normal earnings but negative average cash flow: WATCHLIST, no margin, "investing heavily: research only"** (Patrick, 2026-12-21; 7203.T is the sample case, probably through its finance arm). Profitable means latest earnings until Phase 5. Decided after the data-quality and sector gates. Needs its own recommendation text: the WATCHLIST wording at `mosee_intelligence.py:950` prints a buy-below price. Otherwise INSUFFICIENT DATA with the reason |
| 4.4 `profile.py` may not turn INSUFFICIENT DATA into BUY | `profile.py:466-482` | Astra | Local report only |

**Tests**: MEDIUM methods 100, 60, 20 = 20. HIGH 100, MEDIUM 60, LOW 20 = 60 with the LOW one named. MEDIUM 100 and 100, LOW 10 = 82 (the average), not 100. Base 100, cautious 30, quality 80 stays 30. Cash flow +10, +10, -5 uses +5; +2, -5, -9 = burns cash.
**Exit**: no stock's cautious value rises, except (a) a one-year negative cash flow replaced by its average, or (b) book value left out under 4.1b. Every case is listed and quant-reviewer signs it. (b) may not by itself create a new BUY-side verdict in the frozen sample. No ticker leaves INSUFFICIENT DATA or gains a BUY-side verdict in this phase. Count the companies left with no value for burning cash, and how many of those are profitable.

### Phase 5: Normal earnings (three commits)
| Task | Files | Agent | Notes |
|---|---|---|---|
| 5.1 Under 6 years of statements: BUY side capped at WATCHLIST, "short history: research only" | `mosee_intelligence.py:499-595` | Astra | First, because it can only tighten |
| 5.2 One normal-earnings figure feeds EPS, ROE, earnings yield, payback, PAD and owner earnings | `fundamental_analysis/normalized_earnings.py:415-656`; `analysis_runner.py:285-353, 419-518, 642-743, 804-897` | Astra | Replaces the outlier swap at `analysis_runner.py:339-350`. Under 6 years, **or** when the module refuses (`normalized_earnings.py:550, 582`): the lower of latest and average, BUY side capped. Latest figures stay visible beside it |
| 5.3 Remove one-off gains only where a statement line shows them | `data_retrieval/{yahoo_timeseries,fmp_client,sec_edgar,fundamental_data}.py` | Astra | Skip a source that has no such line. Never infer a gain from a sharp rise. Never subtract overlapping lines twice |

**Tests**: income 75 for five years then 175, **no** gain line: the module's own through-cycle answer, asserted by hand, and below 175. Same with a 100 after-tax gain line: normal 75; ten shares: EPS 7.50; equity 500: ROE 15%.
**Exit**: list every ticker whose 4.1b status changes, and every ticker where normal earnings are **above** the latest year. That is the one change that can make a stock look cheaper; quant-reviewer signs each one.

### Phase 6: Survival before BUY
| Task | Files | Agent | Notes |
|---|---|---|---|
| 6.1 Shared survival checks returning **pass, fail or unknown**, run before the verdict | extract from `scoring/quality_capitulation.py:108-121, 284-342, 716-732`; `mosee_intelligence.py:499-595, 736-786` | Astra | Interest cover 1.5x, debt 5x current and 3.5x normal EBITDA, six quarters of cash when burning. Capitulation keeps treating unknown as pass (`:297, 307, 322`), so its scores do not move. The verdict treats fail **and** unknown as a WATCHLIST cap. Verified debt-free needs no interest test |

**Tests**: cover 1.49 fails, 1.50 passes; 5.01x fails; burn 40 with cash 59 fails, 60 passes. Capitulation scores identical before and after.

## Verification
- After each phase: full tests, replay, and a table of old and new cautious value, margin, confidence and verdict with the single cause of each move. An unexplained move stops the work.
- After Phase 6: count how many tickers are blocked by **unknown** rather than **bad** data, split US and non-US. Patrick sees this before merge. Also count how many companies 4.1b fires on and how many reach a BUY-side verdict through it.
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
1. Later: pay for deeper European history, once the count shows how many stocks it would open up?

## Added during the build
- **1.0 (21 Dec 2026)**: the live capture showed Yahoo returning no revenue or EPS rows, and `merge_with_yfinance` blanking the newest years of any row it takes from EDGAR. US stocks lost their P/E and owner-earnings methods. Fixed first, inside Phase 1, replayed on its own. Own commit, own before-and-after table, baseline reset after it. quant-reviewer confirms EDGAR is still never shadowed.
- **Quant gate, Phase 1, cycle 1 (21 Dec 2026)**: BLOCKED on the warehouse path and on splits after a 10-K. Fixed: only rows saved with `source = mosee-fiscal-join-v1` in the matching currency are used; old rows are ignored, and replaced when a stock is refreshed; current EPS is common earnings over current shares. The replay now runs with old, new and no stored history, and all three must match.
- **The outlier swap stays until Phase 5.2 replaces it.** Astra's cycle 1 fix removed it without saying so (NELLY.ST P/E value 2.63 to 6.61). Restored and pinned in `tests/test_outlier_eps.py`.
- **Quant gate, Phase 4 (21 Dec 2026)**: APPROVED WITH CONDITIONS, all three met before commit 4be25b0. An averaged cash flow gives no implied return; a cash burner has no base or optimistic value either; leaving book out can never raise confidence. Cash burn is judged on the last five fiscal years, so every market gets the same window. AAPL's rise (77.47 to 84.04) is signed under 4.1b.
- **To confirm with Patrick before merge**: 7203.T reads WATCHLIST because its MOSEE score cannot be tested without a cautious value. On its remaining methods it would read SELL.
- **Phase 6 count also includes** stocks that pass the Doubler screen through 4.1b.
- **Quant gate, Phase 5 (21 Dec 2026)**: cycle 1 BLOCKED, because the fallback mean and the module took every year held (MSFT cautious 126 to 22.65). Rework: the module sees 10 fiscal years and the fallback mean 5; normal earnings above the latest year are capped by (normal EBIT minus today's interest) × (1 − tax, at least 25%), are research only, and publish no implied return; Greenblatt keeps EBIT/EV; gain tax relief capped at 40%. APPROVED. FLO (REDUCE to HOLD, LOW) and NELLY.ST (HOLD to SELL) signed.
- **Moved to Phase 6**: ROE on average equity over the same years; the Doubler preset excludes research-capped and short-history names; litigation tag sign check.
- **Agreed by Patrick 2026-12-22, see `PLAN-steady-growth-and-inferred-interest.md`** (the 11% below is wrong: about 15% with 10 years of accounts): a business growing faster than about 11% a year is still refused at 10 years and so can never reach BUY. Proposal: when the only cause is steady growth, allow BUY on the lower of latest and five-year mean. Council and quant first.
