# MOSEE Fixed Registry

Confirmed fixes and protected patterns. Before modifying any file listed here, agents MUST verify the protected fix survives their edit. A regression against this registry = automatic REJECTED from validator.

**How entries get here**: Jimmy's Fix Registration Gate — after a fix is confirmed working, Patrick approves which fixes to protect (never auto-registered).

## Entry Format

```markdown
### [Short description]
- **File**: `path/to/file.py`
- **Lines**: ~42-55
- **What was fixed**: [bug description]
- **What the fix looks like**: [key code pattern to preserve]
- **Date**: YYYY-MM-DD
- **Protected until**: permanent
```

Visual snapshots (from `jimmy snapshot`) use the same format plus a **Screenshot** path under `reports/snapshots/`.

---

## Protected Fixes

### Root-anchored lib/ gitignore pattern
- **File**: `.gitignore`
- **Lines**: ~13-15
- **What was fixed**: Bare `lib/` (Python packaging template) matched `web/src/lib/` too, silently untracking source files (`deep-dive.ts`, `auth-db.ts`, `wealth-tree-db.ts`) — the GitHub copy of the repo couldn't build
- **What the fix looks like**: `/lib/` and `/lib64/` root-anchored with a comment explaining why. NEVER revert to bare `lib/`. New files under `web/src/lib/` must show up in `git status`
- **Date**: 2026-06-11
- **Protected until**: permanent

### Honest cure scores 5/6/7 — null means "Not tracked", never a silent 0
- **File**: `web/src/lib/wealth-tree-db.ts` (cure score block in `getWealthDashboard`), `web/src/components/wealth-tree/CureCard.tsx`, `web/src/components/wealth-tree/TreeTierCard.tsx`, `web/src/components/wealth-tree/WealthTreeVisualization.tsx`, `web/src/app/wealth-tree/page.tsx`
- **Lines**: ~620-700 (db), null branches in each consumer
- **What was fixed**: Cures 5/6/7 were hardcoded `0`, rendering a false red "Critical" for users with no real-estate/retirement/skills data
- **What the fix looks like**: `cure_scores: Record<CureNumber, number | null>`; missing data → `null` → gray "Not tracked" pill. Averages EXCLUDE nulls (never coerce `null` to 0 with `|| 0`). Cure formulas clamp to [0, 100] and guard every denominator
- **Date**: 2026-06-12
- **Protected until**: permanent

### TeachingCard UTC day-of-year (hydration safety)
- **File**: `web/src/components/wealth-tree/TeachingCard.tsx`
- **Lines**: ~17-22
- **What was fixed**: Local-timezone day-of-year made server (UTC) and client disagree near midnight → React hydration mismatch
- **What the fix looks like**: `dayOfYear()` computed entirely from `Date.UTC`/`getUTC*` parts; initial teaching index stays deterministic (`dayOfYear() % pool.length`). NEVER use `Math.random()` or local-time date math for the initial render
- **Date**: 2026-06-12
- **Protected until**: permanent

### Cure 5 home-equity score clamped to [0, 100]
- **File**: `web/src/lib/wealth-tree-db.ts`
- **Lines**: ~633-638
- **What was fixed**: Equity branch only floored at 0; bad data (negative mortgage balance) could push the score above 100
- **What the fix looks like**: `Math.max(0, Math.min(100, Math.round(((reValue - mortgageBalance) / reValue) * 100)))` — both branches of cure 5 carry both clamps
- **Date**: 2026-06-12
- **Protected until**: permanent

### FX never-fabricate contract — None propagates, never a fake 1.0
- **File**: `MOSEE/data_retrieval/market_data.py` (`get_exchange_rate_to_usd`, `convert_value_to_usd`, `convert_dataframe_to_usd`), `MOSEE/data_retrieval/rate_limiter.py` (`get_fx_pair_rate`), `MOSEE/analysis_runner.py` (skip-on-None-rate block, ~151-163 — the single shared engine; the per-script blocks in run_local_report.py/run_weekly_analysis.py were consolidated here on 2026-07-06)
- **Lines**: see functions above
- **What was fixed**: FX rates now come exclusively from yfinance pair tickers (`{CCY}USD=X`) through the rate limiter with TTL cache — freecurrencyapi/forex_python removed. A failed/unknown rate returns `None`, the ticker is skipped with a warning, and the on-demand path no longer crashes with TypeError
- **What the fix looks like**: NO code path may return or substitute a default rate (1.0 or otherwise). `get_fx_pair_rate` guards empty history/NaN/Inf/zero/negative and never caches None. `convert_value_to_usd` returns None and `convert_dataframe_to_usd` returns the df unconverted (with warning) when the rate is None. Both analysis scripts skip the ticker on a None rate. NEVER reintroduce a keyed FX API or a fabricated fallback rate
- **Date**: 2026-06-12
- **Protected until**: permanent

### History-depth source chain — sources stack until 10+ years, EDGAR never shadowed
- **File**: `MOSEE/data_retrieval/fundamental_data.py` (source-chain loop ~324-420), `MOSEE/data_retrieval/yahoo_timeseries.py` (retry ~154-200)
- **Lines**: see above
- **What was fixed**: SEC EDGAR (20yr US history) was skipped whenever Yahoo Timeseries added even one year (`if extended_source is None` gate); a single Yahoo timeout silently shrank the sample to ~5 years with no retry
- **What the fix looks like**: depth-driven loop — try Yahoo TS → EDGAR → FMP while `max(income, balance, cashflow) years < 10`, never stopping because an earlier source "succeeded"; `[History] {ticker}: N years (sources: ...)` logged per ticker; transient timeouts retried 2x through the rate limiter; empty/failed fetches NEVER cached. Do not reintroduce first-success gating
- **Date**: 2026-06-12
- **Protected until**: permanent

### Currency-stitch guard — never merge histories with unverifiable units
- **File**: `MOSEE/data_retrieval/fundamental_data.py` (`_fmp_currency_ok` + FMP merge gate ~404-415), `MOSEE/data_retrieval/fmp_client.py` (`reported_currency` in return)
- **Lines**: see above
- **What was fixed**: the multi-source chain could stitch FMP years (potentially different currency) into a Yahoo-based history, distorting growth math
- **What the fix looks like**: FMP years merge ONLY when FMP's `reported_currency` matches the ticker's reporting currency (normalized); missing currency metadata → skip with `[History] ... FMP skipped` log. Never stitch unverifiable units
- **Date**: 2026-06-12
- **Protected until**: permanent

### Confidence depth honesty — deepest statement measured, per-statement counts visible
- **File**: `MOSEE/confidence.py` (~134-172)
- **Lines**: see above
- **What was fixed**: history-depth scoring read only the cash-flow dataframe; deep income history was invisible to confidence
- **What the fix looks like**: `years_of_data = max(income, balance, cashflow)` column counts via `income_statement_df` param; additive numeric detail keys `income_years`, `balance_sheet_years`, `cash_flow_statement_years`. NOTE: `cash_flow_years` (string, "5 years (sufficient)") is a SEPARATE pre-existing key consumed by `ConfidenceBreakdown.tsx:127-130` — never overwrite it with a number. Penalty/bonus shape (IDEAL_YEARS=10, MAX_PENALTY=15, MAX_BONUS=5) unchanged
- **Date**: 2026-06-12
- **Protected until**: permanent

### Calculator "Total Repaid" derived from the computed schedule
- **File**: `web/src/app/wealth-tree/calculator/page.tsx`
- **Lines**: ~350
- **What was fixed**: Total Repaid read the live balance input, so editing inputs after calculating silently desynced it from the displayed schedule
- **What the fix looks like**: `schedule.reduce((sum, row) => sum + (Number(row.payment) || 0), 0)` — always derived from the schedule rows, never from input state
- **Date**: 2026-06-12
- **Protected until**: permanent

### Single analysis engine — on-demand can never diverge from weekly
- **File**: `MOSEE/analysis_runner.py` (new, single source of truth for `run_single_analysis`), consumed by `scripts/run_weekly_analysis.py`, `scripts/run_on_demand.py`, `scripts/run_local_report.py`
- **Lines**: whole module
- **What was fixed**: `scripts/run_local_report.py` carried a stale, buggy fork of the per-ticker engine (fabricated 5% phantom growth, `abs(earnings_growth)` flipping decliners into "growers", fabricated `eps_10yr_ago = eps * 0.7`, total-vs-per-share net income mismatch feeding Graham criterion 5, MoS stored as `0` instead of `None` causing `TypeError` on distressed tickers). The web's on-demand "Re-Analyse" button called this fork and upserted its output over the correct weekly-computed row in the same DB table the site serves
- **What the fix looks like**: exactly ONE `run_single_analysis(ticker, start_date, end_date, ticker_info, db_client=None)` implementation, extracted verbatim from the (correct) weekly script. All three entry-point scripts import it. NEVER let `run_local_report.py` or any new on-demand path grow its own duplicate per-ticker analysis logic again — it must always call `MOSEE.analysis_runner.run_single_analysis`
- **Date**: 2026-07-06
- **Protected until**: permanent

### Market MoS / Market MOSEE — both sides of the ratio in the same currency
- **File**: `MOSEE/analysis_runner.py` (~232-240, market-average price conversion)
- **Lines**: see above
- **What was fixed**: `current_price` was FX-converted to USD but the historical average price used for Market MoS was computed from the never-converted `stock_data['Close']` series — comparing a USD number to a local-currency number. For JPY tickers this made Market MoS wrong by ~150x (fairly-priced stocks read as absurdly undervalued); for GBP it flipped the direction of the error. Verified live: 7203.T Market MoS went from ~0.007 to 1.32 (now consistent with PAD/DCF/Book MoS in the 0.7-0.8 range); SHEL.L from a GBP-skewed ratio to 1.31 (consistent with PAD/DCF/Book MoS in the 1.2-2.0 range)
- **What the fix looks like**: the average price (or the `Close` series before averaging) is converted with the SAME `trading_to_usd_rate` used for `current_price`, inside the same guarded block that already skips the ticker on an unknown FX rate (see FX never-fabricate contract above — never fabricate a rate here either)
- **Date**: 2026-07-06
- **Protected until**: permanent

### Verdict rationale discloses the actual risk-adjusted MoS threshold
- **File**: `MOSEE/mosee_intelligence.py` (`_determine_verdict` ~443-451, `thresholds` dict ~483-489, Gate 3 detail string ~589-598, caller `generate_mosee_intelligence` ~697-780)
- **Lines**: see above
- **What was fixed**: `generate_mosee_intelligence` risk-adjusts `required_mos` to 0.60 (cyclical/turnaround) or 0.50 (distressed) and uses it correctly for the actual `has_mos` gate decision, but `_determine_verdict` hardcoded `0.70` in both the disclosed `thresholds` dict and the printed Gate 3 rationale string — so a cyclical stock failing at MoS 0.65 showed a rationale claiming "0.65 > 0.70 threshold — FAILED", which is arithmetically false. Verified live: SHEL.L (classified Cyclical) now correctly discloses "MoS ratio 1.52 > 0.60 threshold"; 7203.T (not cyclical) correctly discloses the standard "0.70 threshold"
- **What the fix looks like**: `required_mos` is threaded as an explicit parameter into `_determine_verdict` and used in place of any hardcoded 0.70 in both the thresholds payload and the detail string. This is a disclosure-only fix — it must never change what `has_mos`/the verdict actually decides, only what the rationale says was decided
- **AMENDED 2026-12-27 (Patrick-approved)**: the 0.70/0.60/0.50 thresholds are gone. The buy price is `BUY_PRICE_FRACTION` (50c) of the middle value for every stock, never over `MAX_BUY_OVER_CAUTIOUS` (1.5) times the cautious value, with grade C or better (`MIN_BUY_QUALITY`). What stays protected: the disclosed thresholds and gate text come from the same constants the decision uses, and each gate's pass or fail is the decision's own input (`tests/test_buy_price.py::test_reasons_match_the_decision`)
- **Date**: 2026-07-06
- **Protected until**: permanent

### NaN earnings_equity no longer bypasses the loss-maker gate
- **File**: `MOSEE/mosee_intelligence.py` (~517-538, earnings-power gate)
- **Lines**: see above
- **What was fixed**: the gate checked `earnings_equity <= 0` and `earnings_equity is None`, but `float('nan') <= 0` is `False` and NaN `is not None` — so a NaN `earnings_equity` (produced when `get_earnings_equity` divides by a NaN market cap from yfinance) skipped both checks and fell through as if earnings power were acceptable, potentially reaching a BUY-capable verdict on unknown data
- **What the fix looks like**: an explicit `math.isnan(earnings_equity)` check alongside the existing `<= 0` and `is None` branches, routing NaN to the same "Earnings power unknown" outcome as `None`. NEVER let a NaN financial value silently pass a gate that's supposed to catch missing/invalid data — treat NaN the same as unknown, not the same as "fine"
- **Date**: 2026-07-06
- **Protected until**: permanent

### One quality-grade scale, not three
- **File**: `MOSEE/mosee_intelligence.py` (`_calculate_quality_grade` ~181-194, source of truth), `MOSEE/scoring/composite_score.py` (~650-665), `web/src/components/MarketPulse.tsx` (~10-20)
- **Lines**: see above
- **What was fixed**: three independent grade-letter scales existed for the same 0-100 score — Python's `_calculate_quality_grade` (90/80/70/60/50), `composite_score.py`'s own grading (80/70/55/40, no A+), and the web dashboard's `MarketPulse.tsx` (90/75/60/40/20). The same score could be a "D" on one component and a "C" on another on the same page
- **What the fix looks like**: all three now use the SAME breakpoints — A+≥90, A≥80, B≥70, C≥60, D≥50, else F. If a fourth grading surface is ever added, it must copy these breakpoints exactly, not invent new ones "for that context"
- **Date**: 2026-07-06
- **Protected until**: permanent

### Auth required on mutating on-demand analysis routes
- **File**: `web/src/app/api/analyze/[ticker]/route.ts` (~67-74), `web/src/app/api/ai-analysis/[ticker]/route.ts`, `web/src/app/api/knowledge-base/route.ts`
- **Lines**: see above
- **What was fixed**: these routes spawned Python processes and wrote to the production DB (or, for ai-analysis, spent paid Gemini API credits; for knowledge-base, wrote/deleted files on disk) with zero session/auth check — anyone on the internet could trigger them
- **What the fix looks like**: `const session = await auth(); if (!session?.user?.id) return 401` before any mutation/spawn, matching the existing pattern already used by `api/deep-dive/trigger`. Any new mutating API route must follow this same pattern — check `api/deep-dive/trigger/route.ts` for the reference implementation
- **Date**: 2026-07-06
- **Protected until**: permanent

### Email uniqueness enforced consistently (lowercase at write)
- **File**: `web/src/lib/auth-db.ts` (`createUser` ~40-50, `findOrCreateOAuthUser` ~62-72)
- **Lines**: see above
- **What was fixed**: `getUserByEmail` looks up case-insensitively (`LOWER(email)`) but `createUser`/OAuth user creation inserted the raw-case email, so two signups differing only in case both inserted successfully and login resolution became nondeterministic
- **What the fix looks like**: `email.trim().toLowerCase()` at both insert sites, storing the canonical lowercased form. Any new user-creation path must normalize the same way before insert
- **Date**: 2026-07-06
- **Protected until**: permanent

### Top Picks sorts cheapest-first, not most-expensive-first
- **File**: `web/src/lib/db.ts` (`getTopPicks` ~82-88)
- **Lines**: see above
- **What was fixed**: the tiebreak within a verdict+quality tier sorted `margin_of_safety DESC`, surfacing the LEAST discounted (most expensive) stock first — inverted from the engine's convention that a lower MoS ratio (price/conservative value) means cheaper and better
- **What the fix looks like**: `margin_of_safety ASC NULLS LAST`. Any other MoS-based sort in the codebase must sort ascending for "best/cheapest first" — never assume higher-is-better for a MoS ratio
- **Date**: 2026-07-06
- **Protected until**: permanent

### On-demand runs excluded from the deep-dive cooldown
- **File**: `scripts/run_on_demand.py` and `MOSEE/db_client.py` (`claim_on_demand_run`, `start_analysis_run(kind='on_demand', ...)`) and `web/src/lib/db.ts` (`getLatestRun`/`getActiveRun` + `AnalysisRun.kind`)
- **Lines**: see functions above
- **What was fixed**: a single-ticker web re-analyse wrote a `mosee_analysis_runs` row with the default `kind='scheduled'`; the cooldown/active readers had no kind filter, so a routine re-analyse re-armed the monthly cooldown and the full-market deep dive could be perpetually skipped (and an in-flight on-demand run 409'd the deep-dive trigger / showed as the "latest deep dive")
- **What the fix looks like**: on-demand runs are tagged `kind='on_demand'` (Python write side); `getLatestRun` and `getActiveRun` both carry `WHERE ... kind <> 'on_demand'` (TS read side); `AnalysisRun.kind` union includes `'on_demand'`. This is a DUAL-STACK pair — the write tag and BOTH read filters must stay together. No CHECK constraint on `kind`, so no DDL. Never drop the read filters while keeping the write tag (or vice versa)
- **Date**: 2026-07-06
- **Protected until**: permanent

### Analysis engine derives cap_size and computes scuttlebutt for all paths
- **File**: `MOSEE/analysis_runner.py` (`_derive_cap_size`, cap_size fallback in the result dict; scuttlebutt block gated by `include_scuttlebutt`)
- **Lines**: see functions above
- **What was fixed**: during the pipeline unification the on-demand path lost two things the old forks had — (1) `cap_size` came from `ticker_info.get('cap')`, which is None for on-demand (yfinance has no 'cap' key), so a re-analyse upserted `cap_size=NULL` and the ticker vanished from cap-size filters; (2) the scuttlebutt / competitive-advantage block was dropped, so `all_metrics.scuttlebutt` was never produced and `CompetitorAnalysis.tsx`'s "re-run analysis to generate scuttlebutt" prompt became permanently false
- **What the fix looks like**: `cap_size = ticker_info.get('cap') or _derive_cap_size(stock_cap)` — always resolves to a real bucket. Scuttlebutt is computed for ALL paths (`include_scuttlebutt=True` default), additive to `all_metrics` only, and failure-tolerant. Keep both in the single engine — do not let a future refactor drop them on one path only
- **Date**: 2026-07-06
- **Protected until**: permanent
- **AMENDED 2026-07-21 (Patrick-approved)**: the original "NEVER feeds a verdict/score" clause is lifted for `PLAN-bagger-methodology.md` Phase 2 — scuttlebutt's price-free dimensions MAY feed the business-quality score. The surviving invariant is failure-tolerance: scuttlebutt computation failure or missing inputs must degrade the quality score honestly (missing dimension → no points/lower confidence), NEVER crash a ticker or fabricate a dimension score

### A+ grade maps to STRONG BUY recommendation (not AVOID fallthrough)
- **File**: `MOSEE/scoring/composite_score.py`
- **Lines**: ~678
- **What was fixed**: the recommendation ladder checked grades "A"/"B"/"C"/"D" only, so "A+" (score ≥ 90, the canonical scale's top grade) fell to the else branch → "AVOID - Poor performance across most criteria" on the best-scoring stocks
- **What the fix looks like**: `if grade in ("A+", "A")` on the STRONG BUY branch. Any future grade-scale change must update BOTH the grade ladder (~654) and the recommendation ladder together
- **Date**: 2026-07-21
- **Protected until**: permanent

### Net Interest Income is never treated as interest expense; tax-rate calc tolerates missing interest row
- **File**: `MOSEE/data_retrieval/fundamental_data.py`
- **Lines**: ~633 (fallback list), ~679 (tax-rate guard)
- **What was fixed**: (1) the interest-expense fallback list contained 'Net Interest Income' — a bank's REVENUE line — which was `.abs()`'d into "interest expense", producing garbage coverage ratios for financials; (2) removing it exposed a `Series - None` TypeError in the tax-rate calc for companies with no genuine interest-expense row
- **What the fix looks like**: fallback list holds genuine expense rows only ('Interest Expense', 'Interest Expense Non Operating'); tax-rate denominator uses `_ie = interest_expense if isinstance(interest_expense, pd.Series) else 0`. Missing interest data degrades to missing-coverage (no points), never a fabricated ratio and never a ticker crash
- **Date**: 2026-07-21
- **Protected until**: permanent

### Loss-maker earnings growth is never a fabricated positive rate
- **File**: `MOSEE/data_retrieval/fundamental_data.py`
- **Lines**: ~893
- **What was fixed**: `growth = slope / weighted_avg_NI` with only a `!= 0` guard sign-flipped for loss-makers — deepening losses (slope<0, avg<0) produced POSITIVE growth capped at +15%, inflating Lynch points and DCF/owner-earnings fair values for exactly the most dangerous companies
- **What the fix looks like**: denominator guard is `if net_income_average > 0 else 0` — weighted-avg NI ≤ 0 yields growth 0.0 (float, never None — downstream comparisons at mosee_intelligence.py:829, indicators.py:410, valuation.py:42-69 would crash on None). Positive-avg decliners keep their legitimate negative growth. Never "fix" this back to a slope-sign-based rate
- **Date**: 2026-07-21
- **Protected until**: permanent

### get_stock_data routes ALL yfinance access through the rate limiter (F7 closed)
- **File**: `MOSEE/data_retrieval/market_data.py` (~46-59), `MOSEE/data_retrieval/rate_limiter.py` (`download_stock_data`, `get_fast_info`)
- **Lines**: see functions
- **What was fixed**: the first yfinance touchpoint per ticker (raw `yf.download` + raw `.fast_info`) bypassed the rate limiter entirely — a mid-run Yahoo IP block turned into a zero-backoff death spiral burning every remaining ticker as "No data", invisible to the limiter's silent-block detector
- **What the fix looks like**: `get_stock_data` calls `rl_download_stock_data` and `rl_get_fast_info`; no raw `yf.download(`/`.fast_info` anywhere in market_data.py; `get_fast_info` caches only non-empty results (never-cache-failures). The GBp/minor-unit conversion block (~76-84) stays downstream and untouched
- **Date**: 2026-07-21
- **Protected until**: permanent

### Doubler screen defaults to a quality + buy-side-verdict floor
- **File**: `scripts/screen_stocks.py` (`_apply_filters`)
- **Lines**: ~119-183
- **What was fixed**: the screen filtered only on implied return ≥14.87%, confidence ≥50, MoS ≤1.0, freshness — ranking by the size of the price-vs-value gap with no quality gate made it a value-trap magnet (melting ice cubes with towering trailing-earnings "fair values")
- **What the fix looks like**: defaults `quality_score >= 65` AND verdict in ('STRONG BUY','BUY','ACCUMULATE','WATCHLIST') — strings exact-match the db_client CHECK constraint (spaces, not underscores). Escape hatches: `--min-quality`, `--no-quality-gate`, `--verdicts`, `--all`. Never ship the screen with both gates silently removed
- **Date**: 2026-07-21
- **Protected until**: permanent

### Weekly run has a consecutive-failure circuit breaker and an honest failure ledger
- **File**: `scripts/run_weekly_analysis.py`
- **Lines**: run loop (~140-230)
- **What was fixed**: per-ticker exceptions were swallowed with a print; a 90%-failed run exited green with no failure counts. A Yahoo block mid-run could burn thousands of tickers with zero backoff and no abort
- **What the fix looks like**: `MAX_CONSECUTIVE_FAILURES=25` aborts the run loudly (run marked failed, non-zero exit, per-ticker upserts preserve partial work); failure ledger tallies `failed_count` + reason Counter, prints a RUN SUMMARY block, and `MAX_FAILURE_RATE=0.5` fails the run. Consecutive counter resets on success. Since 2026-12-21 the breaker first probes a known-good ticker (`yahoo_is_reachable`): Yahoo answering means the symbols are dead, so the run carries on; not answering aborts and records nothing against the tickers. Do not remove the ledger or breaker when refactoring the loop (universe-coverage plan extends, never replaces, this)
- **Date**: 2026-07-21
- **Protected until**: permanent

### On-demand analysis passes db_client (warehouse-first reads)
- **File**: `scripts/run_on_demand.py` (`run_on_demand`, `_analyse_and_save`)
- **Lines**: see above
- **What was fixed**: the on-demand path called `run_single_analysis` without `db_client`, skipping warehouse-first history reads — every web re-analyse re-fetched everything from yfinance
- **What the fix looks like**: `MOSEEDatabaseClient` constructed before the engine call, passed as `db_client=db`, reused for the save block; DB failure falls back to `db=None` (non-fatal). `kind='on_demand'` tagging and cooldown exclusion untouched (see that entry)
- **Date**: 2026-07-21
- **Protected until**: permanent

### Verdict-outcome enrollment sequencing and never-fabricate marking
- **File**: `scripts/run_weekly_analysis.py` (`_enroll_outcome` hook), `MOSEE/db_client.py` (outcome methods), `scripts/mark_verdict_outcomes.py`
- **Lines**: enrollment hook inside `if db_client and run_id:` block
- **What was fixed**: n/a — new prospective-validation system (PLAN-verdict-outcomes.md), protected from birth because its integrity IS the product
- **What the fix looks like**: (1) the enrollment hook runs AFTER `save_analysis_result` and BEFORE `result.pop('raw_data')` — entry price/currency/FX live only in `raw_data['market_data']`; (2) enrollment is double-walled (own try/except + never-raise client method) and must never break the analysis loop; (3) FX never fabricated — missing leg → NULL fx + blocked reason, never 1.0; (4) marking computes returns from ONE adjusted series (stored entry prices are audit anchors, never the denominator); (5) labeled rows are immutable (`WHERE status='OPEN'` guards); (6) DELISTED/ACQUIRED are manual/evidence-gated, never inferred from empty responses; (7) outcome FKs are SET NULL — outcome history must survive `clear_all_data()`
- **Date**: 2026-07-21
- **Protected until**: permanent

### ROE and D/E are None (not 0.0/inf) for equity ≤ 0 or non-finite inputs
- **File**: `MOSEE/fundamental_analysis/indicators.py`
- **Lines**: `calculate_roe` ~251-276, `calculate_debt_to_equity` ~363-386
- **What was fixed**: equity ≤ 0 returned ROE 0.0 ("bad company") and D/E inf; NaN inputs slipped the guards entirely (NaN <= 0 is False)
- **What the fix looks like**: both return `Optional[float]` — None for None/≤0 equity AND for non-finite inputs (`math.isfinite` guards). Consumers treat None as not-meaningful (no points, honest concern strings), never as zero or infinity. Test-pinned in `tests/test_negative_equity_indicators.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Scuttlebutt capital stewardship: negative equity scores 0/35 debt points, never full marks
- **File**: `MOSEE/scoring/scuttlebutt.py` (`_score_capital_stewardship` ~230-255)
- **What was fixed**: None/inf D/E fell through `_safe_float(..., 0)` into the ≤0.3 "pristine balance sheet" branch → negative-equity firms got full 35/35 debt points (the inversion)
- **What the fix looks like**: None/non-finite D/E → 0 debt points + detail "negative equity — debt burden unknown"; None interest coverage → explicit 0 IC points. Test-pinned in `tests/test_scuttlebutt_capital_stewardship.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Unknown ROE can never inflate the book-value leg
- **File**: `MOSEE/mosee_intelligence.py` (~852-858), `MOSEE/valuation_range.py` (`create_book_value_range` roe_multiple)
- **What was fixed**: a None-ROE coalesce of 0.10 fed roe_multiple = 1.5 → +50% book-leg fair value from MISSING equity data (caught at the Phase 1 quant gate before ship)
- **What the fix looks like**: None ROE coalesces to 0.0 → roe_multiple 1.0 (the conservative pre-change path). Invariant: unknown roe must NEVER produce a roe_multiple above the roe=0.0 result. Test-pinned in `tests/test_book_value_no_inflation.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Sector gate: banks, insurers and property are not valued, WATCHLIST, "sector not modelled"
- **File**: `MOSEE/sectors.py` (`_is_unmodeled_financial`, `outside_model`), `MOSEE/mosee_intelligence.py` (`generate_mosee_intelligence` early return, `_determine_verdict` Sector Model Fit gate), `MOSEE/analysis_runner.py` (per-method nulls), `MOSEE/capitulation.py`, `MOSEE/scoring/quality_capitulation.py`
- **What was fixed**: banks/insurers (~15-20% of the universe) got confident directional verdicts computed from fabricated-zero balance-sheet rows and NII-as-interest-expense garbage. Property companies (REIT, Real Estate) got industrial-model values too (LEG.DE read BUY).
- **What the fix looks like**: Banks*/Insurance*/REIT - */Real Estate - * prefixes plus the exact set (including Real Estate Services) get valuation None, margin None, buy-below None, implied return None, no capitulation valuation band, and a WATCHLIST verdict reading "Sector not modelled — <industry>". The SPECULATIVE data gate still wins, giving INSUFFICIENT DATA. Unknown industry strings fail open. The web shows "Not valued" and sorts nulls last. Test-pinned in `tests/test_unknown_inputs.py` and `tests/test_verdict_gates.py`. Extended 2026-12-21 (trust-the-number Phase 2).
- **Insurer exception (2026-12-27, Patrick's request)**: property & casualty, diversified and reinsurance insurers with a long, clean record get a value from `MOSEE/insurers.py`. They still never get a direction: verdict stays WATCHLIST, buy-below and implied return stay None (which keeps them off Home's "Best 5-year return"), `has_margin_of_safety` stays False, and the "Reserves and solvency" gate always fails. Every page that shows the range shows `insurerCaveat`. Test-pinned in `tests/test_insurers.py`. Banks, property, life and specialty insurers are unchanged
- **Date**: 2026-07-21, extended 2026-12-21 and 2026-12-27
- **Protected until**: permanent (until a real financials lens ships)

### Net cash passes the debt check when average profit is unknown
- **File**: `MOSEE/scoring/quality_capitulation.py` (`survival_checks`), `MOSEE/mosee_intelligence.py` (Survival gate note)
- **What was fixed**: "normal leverage" (net debt against average EBITDA) read "unknown", and so capped the rating, for companies with no net debt at all. 1,491 of 6,210 stocks
- **What the fix looks like**: normal leverage passes only when average EBITDA is unknown AND net debt is known and at or below zero, marked `normal_leverage_basis: net cash`. That includes an average the engine refused to publish, even because it was not positive. Unknown net debt stays unknown, and so do banks, insurers and property (`is_unmodeled_financial`): a bank's cash is deposits. It lifts no other cap: under 6 years of accounts and "normalisation refused" still stop at WATCHLIST. Test-pinned in `tests/test_survival.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### Customers' prepaid money is not the company's cash
- **File**: `MOSEE/data_retrieval/fundamental_data.py` (`customers_money`), `MOSEE/scoring/quality_capitulation.py` (`survival_checks`), `MOSEE/analysis_runner.py` (Lynch net cash)
- **What was fixed**: net cash counted money customers had paid in advance as the company's own, so it could pass the debt check above ("Net cash passes the debt check"), which this entry amends
- **What the fix looks like**: a debt or cash check that passes only with customers' money in the cash reads "unknown", which blocks a buy. It never reads "fail", because a failed check above the middle value is a reason to REDUCE and nothing got worse. The amount is Yahoo's Current Deferred Revenue, else a ceiling (current liabilities less debt, payables, accruals, provisions and pensions). Net cash per share, and so the Lynch points, take out the reported figure only. The Magic Formula and the capitulation screen keep all the cash on purpose. No ceiling when payables or total current liabilities are missing. Banks, insurers and property are skipped. Test-pinned in `tests/test_survival.py`. The debt sign on the "weaker than it was" card follows the same rule with each year's own figure (`_debt` in `MOSEE/scoring/deterioration.py`, `tests/test_deterioration.py`)
- **Date**: 2026-12-27
- **Protected until**: permanent

### Directional verdicts require ≥2 independent valuation methods
- **File**: `MOSEE/mosee_intelligence.py` (`MIN_VALUATION_METHODS = 2`, `_finalize` cap, `compute_implied_annual_return` guard)
- **What was fixed**: single-method (usually book-only) valuations emitted confident SELL/"MoS inf%" verdicts from a meaningless anchor
- **What the fix looks like**: `MIN_VALUATION_METHODS = 2` defined ONCE and shared by the verdict cap and the doubler guard; <2 methods → BUY-side capped WATCHLIST, bearish capped HOLD, gate disclosed either way; INSUFFICIENT DATA is never upgraded by the cap. Test-pinned in `tests/test_verdict_gates.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Missing critical statement rows propagate as None + confidence penalty — never zero-fabrication
- **File**: `MOSEE/data_retrieval/fundamental_data.py` (`_get_row_safe` default=None mode, dict builders), `MOSEE/analysis_runner.py` (missing_critical_rows aggregation), `MOSEE/confidence.py` (`MISSING_CRITICAL_ROW_PENALTY = 8`)
- **What was fixed**: `_get_row_safe` fabricated zero-Series for ANY absent row — missing debt read as debt-free, missing equity as ROE 0, with zero confidence impact (the E1/Munger-#1 defect)
- **What the fix looks like**: balance-sheet criticals (current assets/liabilities, total_debt, stockholders_equity) propagate None into metrics; every missing critical row is recorded in `missing_critical_rows` and deducts 8 confidence points (de-duped, floored at 0, additive detail keys; `cash_flow_years` string key untouched). Income criticals zero-coalesce (downward-only, quant-verified) but are still recorded+penalized. Test-pinned in `tests/test_missing_critical_rows.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Negative-equity buyback alt-read only when the cause is unambiguous
- **File**: `MOSEE/analysis_runner.py` (~419-434 detection), `MOSEE/scoring/composite_score.py` (`calculate_buffett_score` re-normalization), `MOSEE/mosee_intelligence.py` (lens)
- **What was fixed**: buyback-driven negative-equity compounders (AZO archetype) read as junk (ROE 0, D/E inf, quality collapse)
- **What the fix looks like**: alt-read (equity-free dims re-normalized to 100: composite base 55, lens base 50 — each its own base, no cross-mixing) fires ONLY when equity is known-negative AND avg NI > 0 AND buyback history present; ambiguous cause (losses) → no alt-read, quality stays low honestly; `equity_note` disclosed. Test-pinned in `tests/test_buffett_buyback_altread.py`
- **Date**: 2026-07-21
- **Protected until**: permanent

### Daily rolling refresh covers the full universe (supersedes the 1,035-ticker production pin)
- **File**: `.github/workflows/market-refresh.yml`, `scripts/run_weekly_analysis.py` (`select_due_tickers`, `run_analysis`), `web/src/lib/deep-dive.ts`
- **What was fixed**: runs stopped after 2026-10-01 because GitHub disables schedules after 60 quiet days, and the Vercel backup had no credentials; production was also pinned to 1,035 of 7,049 stocks because one pass cannot fit GitHub's 6h job limit. Patrick asked for all stocks on 2026-12-21, which releases the pin (PLAN-universe-coverage Stage D)
- **What the fix looks like**: a DAILY run takes only stocks that are due, longest-waiting first, and stops cleanly on a time budget under 6h; the next run carries on. Never return to one all-or-nothing pass. Order is by last attempt, never by size alone (that starves small stocks). Workflow env states `MOSEE_COUNTRIES`/`MOSEE_CAPS` explicitly. The website cron restarts a missed run and must keep retrying after a failed one. Test-pinned: `tests/test_rolling_refresh.py`, `tests/test_universe_filters.py::test_production_workflow_covers_the_whole_universe`
- **Date**: 2026-12-21
- **Protected until**: permanent

### resolve_filters precedence — explicit env > MOSEE_FULL > legacy defaults
- **File**: `scripts/run_weekly_analysis.py` (`resolve_filters`, `_parse_filter_env`, `DEFAULT_COUNTRIES`/`DEFAULT_CAP_SIZES`)
- **What was fixed**: `MOSEE_FULL=1` previously only lifted the batch LIMIT — country/cap defaults were hardcoded inside run_analysis, so "full market" analyzed 1,035 of 7,049 tickers (E5/I1)
- **What the fix looks like**: pure function `resolve_filters(full_market, countries_env, caps_env)`; explicit env (list or 'all') always wins, else full → all/all, else legacy defaults (returned as copies — never the module constants by reference). `None` filter = lifted; `run_analysis` signature defaults are the legacy constants so a bare call stays safe
- **Date**: 2026-07-22
- **Protected until**: permanent

### Single universe-filter implementation shared by production and tests
- **File**: `scripts/run_weekly_analysis.py` (`apply_universe_filters`), `tests/test_universe_filters.py`
- **What was fixed**: the 1,035/7,049 exit-criteria proofs originally tested a hand-copied mirror of the filter block — mirror drift would make the proofs stop proving
- **What the fix looks like**: `apply_universe_filters(df, countries, cap_sizes)` (Russia guard + allow-lists) is THE filter implementation; run_analysis calls it and the tests import it. Never duplicate the filter block
- **Date**: 2026-07-22
- **Protected until**: permanent

### Cap-size taxonomy — canonical CSV scheme only, mid/micro never return
- **File**: `MOSEE/analysis_runner.py` (`_derive_cap_size`), `web/src/app/screener/ScreenerClient.tsx` + `web/src/app/stocks/StockLookup.tsx` (display maps), `scripts/migrate_cap_sizes.py`
- **What was fixed**: three cap vocabularies existed — the CSV scheme, the filter defaults, and `_derive_cap_size`'s `mid`/`micro` outputs that matched neither, landing on-demand rows in phantom screener buckets (E10 taxonomy half)
- **What the fix looks like**: `_derive_cap_size` emits only `mega/extra_large/large/medium/small/extra_small` (+`unknown`); web maps carry `mid`/`micro` ONLY as legacy display aliases until `scripts/migrate_cap_sizes.py --apply` is run against the DB (dry-run default, idempotent, rowcount-honest). The registry-protected `ticker_info.get('cap') or _derive_cap_size(...)` fallback pattern is unchanged
- **Date**: 2026-07-22
- **Protected until**: permanent

### Business quality is price-free — no price-derived input may enter business_quality.py
- **File**: `MOSEE/scoring/business_quality.py`
- **What was fixed**: the old "quality" (BALANCED composite) was ~half price terms — price fell → "quality" rose → fair value rose (the falling-knife/winner-ejector circularity)
- **What the fix looks like**: `calculate_business_quality_score` reads ONLY statement/ownership data (persistence, margins, growth durability, stewardship, earnings quality, dilution, R&D/leverage, insider/employee). NO price-derived field (current_price, P/E, PEG, earnings yield, graham_mos, market cap, mos_ratio) may enter, directly or transitively. Proof pinned: `tests/test_business_quality.py::test_price_perturbation_moves_business_quality_by_exactly_zero` (±30% + extreme perturbation → delta EXACTLY 0). Weights sum 1.0 (import-time assert)
- **Date**: 2026-07-22
- **Protected until**: permanent

### Valuation-confidence quality bonus requires ≥ MIN_VALUATION_METHODS
- **File**: `MOSEE/valuation_range.py` (`_calculate_confidence` ~266)
- **What was fixed**: the quality bonus let single-method tickers cross the SPECULATIVE threshold — with the empty-input business-quality floor (38.65), INSUFFICIENT DATA became structurally unreachable for ANY single-method ticker (data-void biotechs read "HOLD")
- **What the fix looks like**: `quality_score * 0.4` applies only when `len(individual_ranges) >= MIN_VALUATION_METHODS`. Data sufficiency ≠ business quality — a great business with one valuation method is still unvaluable. Pinned: `test_single_method_high_quality_stays_speculative` (quality 90, 1 method → SPECULATIVE) + `test_two_method_ticker_can_exceed_speculative`
- **Date**: 2026-07-22
- **Protected until**: permanent

### MIN_VALUATION_METHODS has exactly one definition
- **File**: `MOSEE/valuation_range.py:32` (imported by `mosee_intelligence.py`)
- **What was fixed**: the constant lived in mosee_intelligence while valuation_range hardcoded `>= 2` — a change to one would silently desync the gates
- **What the fix looks like**: single definition in valuation_range (no import cycle: intelligence imports valuation_range); all method-count checks reference it. Grep must find zero bare method-count literals
- **Date**: 2026-07-22
- **Protected until**: permanent

### Legacy DB rows render as "Composite", never "Business Quality"
- **File**: `web/src/app/stock/[ticker]/BusinessQualityBreakdown.tsx` (null-guard), `QualityScoreBreakdown.tsx` + `plots/PlotsClient.tsx` + `web/src/lib/report/facts.ts` (`qualityView`, labels)
- **What was fixed**: DB `quality_score`/`quality_grade` changed MEANING (composite → business quality) with no DDL; pre-overhaul rows must not masquerade under the new label
- **What the fix looks like**: `business_quality_breakdown` in all_metrics is the discriminator — absent → only the Composite card renders, labeled "Composite Score (value + quality blend)". Never present a legacy score as "Business Quality"
- **Date**: 2026-07-22
- **Protected until**: permanent (until a full-universe re-run retires all legacy rows)

### Growth consistency is asymmetric — deceleration penalized, acceleration never
- **File**: `MOSEE/fundamental_analysis/growth_metrics.py` (`_asymmetric_growth_consistency`, `calculate_regression_cagr`, `calculate_per_share_growth`)
- **What was fixed**: CV-based consistency punished accelerating growth (the classic multi-bagger inflection) identically to decay; endpoint CAGR was noise-hostage; dilution was invisible to growth
- **What the fix looks like**: only deceleration reduces the consistency score (accelerator == stable == 1.0, fixture-pinned); CAGR via log-linear regression over all points (non-positive/non-finite dropped); per-share growth divides by share COUNT only (price-free). Valuation-side growth caps (15% DCF / 6% perpetuity) unchanged
- **Date**: 2026-07-22
- **Protected until**: permanent

### Price history is split-adjusted exactly once
- **File**: `MOSEE/data_retrieval/market_data.py` (`get_stock_data`), `MOSEE/data_retrieval/rate_limiter.py` (`download_stock_data`)
- **What was fixed**: closes were divided by the split factor after Yahoo had already done so, shrinking every pre-split price (NVDA Jan 2023: 1.43 instead of 14.31)
- **What the fix looks like**: `auto_adjust=False` turns off only the DIVIDEND adjustment; `Close` arrives split-adjusted and is used as is. Never apply the `Stock Splits` column to it. Test-pinned: `tests/test_stock_prices.py`
- **Date**: 2026-12-21
- **Protected until**: permanent

### Re-Analyse never reports success unless the result was saved
- **File**: `scripts/run_on_demand.py` (`_analyse_and_save`, `run_on_demand`)
- **What was fixed**: a failed database save was only logged, so the site said "Updated!" while showing the old figures
- **What the fix looks like**: `saved` must be true before `status: success`; every path closes its run row and its database connection. Test-pinned: `tests/test_on_demand_run.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### One on-demand run per stock, three at once, enforced in the database
- **File**: `MOSEE/db_client.py` (`claim_on_demand_run`)
- **What was fixed**: the only guard was an in-memory set, which does nothing when Vercel serves two clicks from different servers
- **What the fix looks like**: a transaction-scoped advisory lock (safe on the port 6543 pooler; session locks are not) around the sweep, count and insert. Runs older than 3 minutes are marked failed; keep that longer than the service's 120 s limit
- **Date**: 2026-12-27
- **Protected until**: permanent

### Live analysis runs in its own Vercel project behind a shared key
- **File**: `api/analyze.py`, `api/requirements.txt`, root `vercel.json`, `web/src/lib/python.ts` (`analysisService`, `canAnalyse`), `web/src/app/api/analyze/[ticker]/route.ts`
- **What was fixed**: the live site had no Python, so Re-Analyse was hidden
- **What the fix looks like**: the web route checks the session, then calls `mosee-analysis` with `ANALYSIS_SERVICE_KEY`; an empty or wrong key is refused. Any new package the engine imports must also go in `api/requirements.txt`. Never point it at the root `requirements.txt` (AI packages exceed the size limit)
- **Date**: 2026-12-27
- **Protected until**: permanent

### Website saves survive a pooled connection left read-only
- **File**: `web/src/lib/pg.ts` (`query`, `writeInTransaction`)
- **Lines**: ~40-80
- **What was fixed**: The website shares the pool on port 6543 with other programs. On 2026-12-27 a script set read-only for its whole session, the setting stayed on the shared connection, and live saves failed with `cannot execute ... in a read-only transaction`
- **What the fix looks like**: a query refused with code `25006` is repeated ONCE inside `BEGIN READ WRITE` ... `COMMIT` on one connection. Every other error is thrown unchanged. On failure the connection is closed (`client.release(failure)`), never returned to the pool. Do not turn this into a general retry: only a refused write is known to have changed nothing. Scripts that read the live database must use port 5432, or set read-only per transaction
- **Date**: 2026-12-27
- **Protected until**: permanent

### Statement currency comes from Yahoo's per-figure tags
- **File**: `MOSEE/data_retrieval/yahoo_timeseries.py` (`_period_currencies`), `MOSEE/data_retrieval/fundamental_data.py` (`_statement_currency`, `same_currency`), `MOSEE/analysis_runner.py` (skip before any save)
- **What was fixed**: Yahoo's company-level `financialCurrency` is sometimes wrong. HCLTECH.NS rupee accounts were read as dollars and showed a +3604% margin of safety
- **What the fix looks like**: the `currencyCode` on each figure decides. Years up to the last one in another currency are dropped from every source. A stock whose currency is unverified or conflicting is skipped, never saved. SEC EDGAR is not merged unless the verified currency is USD. Test-pinned: `tests/test_statement_currency.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### A profit worked out from EPS is research only and never raises normal earnings
- **File**: `MOSEE/data_retrieval/fundamental_data.py` (`fill_reported_eps_profit`, `presume_one_off_rise`), `MOSEE/analysis_runner.py` (`profit_from_eps`, `_book_retention_reason`), `MOSEE/mosee_intelligence.py` (`research_reason`)
- **What was fixed**: a just-reported year often has EPS but no profit line, which failed the asset-light test and the earnings checks (CPG.L was valued at $2.05 instead of about $6.34)
- **What the fix looks like**: profit = Basic EPS x Basic Average Shares, only when no profit line exists, last year is present and the same sum matches last year's profit within 5%. Always capped to WATCHLIST or below. Normal earnings are capped at the figure without that year, using LAST year's own debt. Any rise counts as one-off. The fill runs after the warehouse save, so it is never stored as reported. Test-pinned: `tests/test_reported_eps_profit.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### A stock that has just split is held until Yahoo's share count catches up
- **File**: `MOSEE/splits.py`, `MOSEE/data_retrieval/rate_limiter.py` (`download_stock_data`), `MOSEE/analysis_runner.py` (the check before currency conversion), `scripts/run_weekly_analysis.py`
- **What was fixed**: BOSCHLTD.NS was analysed on the morning of its split (2026-12-23). Yahoo's price was re-based, its share count was not, so the stock read as 20 times too cheap
- **What the fix looks like**: the download asks for two days past `end` (yfinance drops events dated on its own end date, so the day of the split would be invisible) and `take_events` cuts the prices back. `SplitPending` is raised, no row is saved, and the hold is never a failure: no ledger strike, checked again every night. Test-pinned in `tests/test_splits.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### Tickers are accepted whole or refused, never altered
- **File**: `web/src/lib/ticker.ts`, `MOSEE/constants.py` (`TICKER_PATTERN`), `MOSEE/data_retrieval/fmp_client.py`
- **What was fixed**: tickers over 10 characters were refused (285 stocks), and "&" was stripped or left unencoded, so M&M.NS was looked up as a different company
- **What the fix looks like**: one rule, the same on both sides (test-pinned), up to 15 characters. Encode a ticker before putting it in a query string
- **Date**: 2026-12-27
- **Protected until**: permanent

### No rating from partial data
- **File**: `MOSEE/sources.py`, `MOSEE/analysis_runner.py` (`@complete_or_nothing`, `require_all_sources` before the history save), `scripts/run_on_demand.py`, `scripts/run_weekly_analysis.py`
- **What was fixed**: a dropped connection became an empty table (yfinance hides its own errors), and the rating was saved without the newest year, the SEC history or the industry. On 2026-12-27, 15 of 73 stocks were saved this way
- **What the fix looks like**: every request to Yahoo, SEC, FMP and the stored history is retried twice, then remembered as unanswered. The engine raises `SourceUnavailable` while any remain, before anything is stored. A new fetcher must use `attempt()`. yfinance 1.9 asks again in pieces after a failed statement request; `_ask_for_statements_once` stops that only when the first request never got through (else a slow stock waits twice and is still held back). The pieces must keep working in every other case, or accounts come back empty with no warning. The nightly run gives no strike for it, but it counts towards the circuit breaker. A 404 is an answer, not a lost connection. Test-pinned: `tests/test_sources.py`
- **Date**: 2026-12-27
- **Protected until**: permanent

### MOSEE score — one scale everywhere, 1 = priced correctly
- **File**: `web/src/types/mosee.ts` (`moseeParts`, `rescaleMosee`, `plainMoseeText`, `withMosee`, `isMoseeWarned`), `web/src/lib/db.ts` (`convertNumericFields`)
- **What was fixed**: the score ran from 0.000 to 3.4 with a middle of 0.010, pages used three different picks of it, and halving the price quadrupled it
- **What the fix looks like**: sqrt((middle value / price) x (earnings_equity x 15)), both halves always kept (Patrick's definition of MOSEE). Show `mosee_score`; the stored `pad/dcf/book_mosee` and rating notes are on the old scale and must go through `rescaleMosee` / `plainMoseeText`. No score for loss-makers, insurers, old rules or INSUFFICIENT DATA. Never green when `isMoseeWarned`.
- **Date**: 2026-12-27
- **Protected until**: permanent. Test-pinned: `web/tests/mosee-score.test.mjs`

### Google's own ID decides who somebody is, never the email alone
- **File**: `web/src/auth.ts` (signIn and jwt callbacks), `web/src/lib/google-rules.ts`, `web/src/lib/auth-db.ts` (`getUserByGoogleId`, `hasGoogleLink`)
- **What was fixed**: Google sign-in picked the account by email only and did not check that Google had confirmed it. If an email passed to another person, they could open the first person's account
- **What the fix looks like**: look up the Google ID (`providerAccountId`) first, in both callbacks. The email is used only for the first link, only when `email_verified === true`, and never for an account already linked to another Google ID. Test-pinned: `web/tests/google-rules.test.mjs` (the rules, not the callbacks)
- **Date**: 2026-12-27
- **Protected until**: permanent

### A new Google account needs the invite code, and uses it up
- **File**: `web/src/lib/invite.ts`, `web/src/app/api/auth/signup/google/route.ts`, `web/src/auth.ts` (signIn callback)
- **What was fixed**: Google could not open new accounts at all. The first version of the fix left the invite usable for 10 minutes after an account was made, so the next person on the same browser needed no code
- **What the fix looks like**: `inviteProblem` is the one check for email and Google sign-up, and a missing `SIGNUP_INVITE_CODE` closes both. The code waits in an HttpOnly, SameSite=Lax cookie (Strict would lose it on the way back from Google), is checked again on return, and is deleted once an account opens. Test-pinned: `web/tests/invite.test.mjs`, `web/tests/google-rules.test.mjs` (not the cookie being deleted)
- **Date**: 2026-12-27
- **Protected until**: permanent

### Anything that costs money needs an approved account
- **File**: `web/src/lib/access.ts`, and the POST in `web/src/app/api/faf/[ticker]/route.ts`, `faf-chat/route.ts`, `ai-analysis/[ticker]/route.ts`, `analyze/[ticker]/route.ts`
- **What was fixed**: being signed in was enough, so anyone with the shared invite code could use up the month's FAF reports and chats
- **What the fix looks like**: after the session check, `const refusal = await aiRefusal(session.user.id); if (refusal) return refusal`, before any work starts. It reads the database each time (the cookie would keep a removed person going for weeks) and a failed read refuses. Stopping a chat stays open to its own reader. Writing an assessment and `deep-dive/trigger` have the same check, because they change what everybody sees. A new route that does either needs it too. Test-pinned: `web/tests/access.test.mjs`
- **Date**: 2026-12-27
- **Protected until**: permanent

### Written assessments are never part of the public stock page
- **File**: `web/src/app/stock/[ticker]/NarrativeAssessment.tsx`, `web/src/app/api/qc-assessment/[ticker]/route.ts` (GET), `web/src/lib/db.ts` (`getQCAssessment`)
- **What was fixed**: the answers, notes and the writer's sign-in email were sent to every visitor. None had been saved when this was found
- **What the fix looks like**: the card asks the API after sign-in, and the author is never read. A read that fails must throw, not return "none": an empty form invites somebody to write over an assessment that is there
- **Date**: 2026-12-27
- **Protected until**: permanent
