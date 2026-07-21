# PLAN: Cheaper Universe Data Acquisition
**Status**: Ready (Karen-approved 2026-07-21)
**Revision**: 2
**Date**: 2026-07-21
**Mode recommendation**: thorough (Phase 3 contains a schema change — run that phase paranoid via `jimmy schema`)
**Original ask**: "Is there a cheaper way to get all the stock data in the universe" — followed by: "Can you scrape the web for it all?"

## Goal
Cut the monthly deep-dive's data-acquisition cost — currently ~6,200-13,500 sequential yfinance-family HTTP requests over ~3-7 hours — by at least half, with zero new money cost, by reusing the warehouse we already have, ingesting SEC EDGAR's free bulk download for US fundamentals, and stopping the re-download of six years of prices for every ticker every run. Verdicts must not silently change as a side effect.

## Non-Goals
- Universe broadening. The `extra_large` cap bucket (758 tickers) is silently excluded by the `['mega','large']` filter in `scripts/run_weekly_analysis.py:102` — flagged here as a likely-unintentional gap, but changing filters is a separate decision for Patrick.
- Methodology changes (scoring, valuation, verdict thresholds). Same inputs must produce the same outputs.
- Intraday/real-time data, new paid subscriptions (evaluated but not adopted — see Options g).
- Loosening or disabling the rate limiter. Explicitly forbidden; "cheaper" here means fewer requests, not faster illegal ones.

## Current Cost Baseline (measurable "before")
- Universe: 7,049-row CSV; effective run universe ≈ 1,035 tickers (US/UK/CA/DE/FR/JP/AU, mega+large).
- Per ticker: ~6-13 HTTP requests — `get_stock_data` (yf.download full 2020→today + fast_info, currently UNTHROTTLED = open F7 debt), 3 statement fetches, 1-5 extended-history fetches (Yahoo TS / EDGAR / FMP), up to 2 info fetches; plus ~7-19 FX fetches per whole run.
- Wall-clock: single-threaded, 1.5s min interval → ~3-7h monthly (`.github/workflows/weekly-analysis.yml`, 18h timeout).
- Money: $0 (optional FMP — but note FMP's 2025 plan restructure: Starter $22/mo is US-only; international coverage needs Premium $59/mo (UK/CA) or Ultimate $149/mo (global + bulk); free tier is now a 250-calls/day EOD sandbox. Unknown whether `FMP_API_KEY` is set in GH secrets — open question).
- Cache: in-memory only, 30-min TTL — every monthly run starts cold. On-demand runs are worse: `scripts/run_on_demand.py:78` calls the engine **without** `db_client`, so the warehouse-first read is skipped and everything is re-fetched.

## Options Considered

### (a) DIY web scraping — the user's direct question. **Rejected.**
Direct answer: we already do this. yfinance and our own `yahoo_timeseries.py` ARE scrapers of Yahoo's undocumented endpoints — there is no cheaper "raw scraping" layer underneath them. Writing our own scraper for Yahoo/Google/StockAnalysis/etc. would (1) make the exact same number of HTTP round-trips against the same silent-throttle limits, so it saves nothing; (2) trade a community-maintained parser (yfinance updates when Yahoo changes markup) for one we must maintain alone — strictly more fragile; (3) for most alternative targets (Bloomberg, Morningstar, WSJ, S&P) violate ToS/paywalls, which we will not do. The *good* version of this instinct is scraping's legitimate cousin: **official bulk downloads** — one big sanctioned file instead of thousands of small scrapes. That is option (b), and it is adopted.

### (b) SEC EDGAR bulk `companyfacts.zip`. **Adopted — Phase 2.**
One free ~1GB download (`https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip`) contains XBRL fundamentals for the entire US filer universe — all ~651 US tickers in our run universe, 10-20 years deep, in ONE request instead of ~651 per-ticker `companyfacts` API calls. We already have the XBRL→yfinance field mappings and CIK resolution in `MOSEE/data_retrieval/sec_edgar.py`; the bulk file's per-CIK JSON is *believed* to be the same shape as the `companyfacts` API response — this is an ASSUMPTION, verified as the explicit first task of Phase 2 before any ingest code is built. If it holds, the parser is reused, not rewritten. Risk: 1GB download/650MB-unzipped handling in CI (disk is fine on GH runners; parse only the ~651 CIKs we need). Sanctioned by SEC, US-only.

### (c) Warehouse-first incremental fundamentals. **Adopted — Phase 1b (gated on Open Question 2).**
`mosee_financial_history` already accumulates every year ever fetched, but today the engine still fetches 3 yfinance statements + extended chain for every ticker every run — even when the warehouse already holds ≥10 years including the latest reported fiscal year. Annual statements change once a year; refetching them monthly is the single largest pure waste. Add a freshness check: skip the network statement chain when the warehouse already has depth ≥ IDEAL_DEPTH *and* a sufficiently fresh latest fiscal year. Saves ~4-6 requests/ticker on warm tickers. Risk: staleness (a restatement or a newly filed year arrives late) — mitigated by a conservative freshness window and a monthly full-refresh escape hatch. Staleness tolerance is an open question for Patrick.

### (d) Persistent cross-run cache. **Rejected in favor of (c)/(e).**
A disk/DB-backed generic response cache duplicates what the warehouse already is, but without its provenance (source, currency, per-year granularity) and with staleness semantics we'd have to invent. The warehouse IS our persistent cache for fundamentals; a price table (e) is the persistent cache for prices. A second caching layer adds surface area without adding savings beyond those two.

### (e) Price warehouse + incremental price fetch. **Adopted — Phase 3.**
Every run re-downloads full daily history 2020→today (~6.5 years, ~1,650 rows) per ticker. With a `mosee_price_history` table, each run fetches only the delta since the last stored date (~30 rows for a monthly cadence). Same request *count* per ticker but far smaller payloads, faster responses, lower throttle pressure — and it unlocks (f). Cost: one new table, dual-stack (`db_client.py` + `db.ts`). This is the only schema change in the plan.

### (f) Batched multi-ticker `yf.download`. **Adopted — Phase 3 (with e).**
`yf.download("AAPL MSFT ...", start=…)` fetches many tickers in one HTTP request. Batching the price *delta* fetch in the batch runner (chunks of ~50) turns ~1,035 price requests into ~21. Caveats: batch responses can silently omit failed tickers (must detect and fall back to the single-ticker rate-limited path — never fabricate); minor-currency (GBp) normalization must be applied per ticker exactly as `market_data.py:72-80` does today. Only used in the batch runner; the single-ticker engine path is unchanged.

### (g) Paid bulk APIs (FMP bulk, Sharadar/Nasdaq Data Link, Polygon flat-files). **Deferred — decision gate, Phase 4.**
Money-for-time trade: e.g. Sharadar SF1 (~$39+/mo) or FMP paid bulk would cover fundamentals + prices in a handful of downloads. But Phases 1-3 achieve most of the saving at $0, and `bootstrap_warehouse.py` already documents the intended pattern (one paid month to seed, then cancel). Do not adopt until the free phases land and Patrick answers the budget question. **Pricing correction (2026-07-21)**: FMP restructured its plans — Starter ($22/mo) is now US-only, so it does NOT cover MOSEE's non-US tickers (UK/CA/DE/FR/JP/AU). The tiers that do are Premium $59/mo (adds UK/CA only) and Ultimate $149/mo (global + bulk endpoints). A one-month FMP seed for the ~384 non-US tickers therefore costs ~$149 (Ultimate, one month, then cancel), not ~$25 — which strengthens the case for the $0 phases and makes Sharadar/other vendors worth re-quoting at decision time if a paid seed is ever approved. Legacy-plan holders may retain old terms — if `FMP_API_KEY` is already set (OQ4), check which plan it's on before assuming anything.

### (h) GH Actions matrix sharding. **Deferred — Phase 4 evaluation only.**
Splitting the run into N parallel jobs (`MOSEE_SKIP`/`MOSEE_LIMIT` already support offset batching) cuts wall-clock ~N×. Different runners get different IPs, which *may* sidestep per-IP throttling — but this reduces wall-clock, not request count, and Yahoo's silent empty-response throttling (rate_limiter's `empty_response_threshold`) makes it risky to adopt blind. Evaluate with a 2-shard trial only after Phases 1-3 shrink the request volume; measure empty-response rates per shard before adopting. More concurrency ≠ cheaper if it triggers silent throttling.

## Approach
Adopt **F7 fix + on-demand warehouse wiring** first (Phase 1a — unconditional, pure reuse of existing machinery, no schema), with **(c)**'s freshness-skip split into Phase 1b, gated on Patrick's staleness answer (OQ2) so the policy decision precedes the code; then **(b)** (bulk ingest that makes (c)'s skip condition true for the entire US half of the universe), then **(e)+(f)** (the only schema change, biggest wall-clock win). (g) and (h) are decision gates, not build work. Rejected: (a) DIY scraping (saves nothing, adds fragility/ToS risk) and (d) generic persistent cache (redundant with warehouse + price table). Each phase is independently shippable and independently measurable.

Expected end state: warm-run request volume drops from ~6,200-13,500 to roughly 1,500-3,000 (info/fast_info + price deltas + cold/stale tickers), wall-clock from ~3-7h to ~1-2h, still $0.

## Invariant Checklist
- [ ] **Dual-stack schema**: Phase 3 only — `mosee_price_history` created in `MOSEE/db_client.py` (init + save/get methods) AND typed/declared in `web/src/lib/db.ts` in the same phase, never split. Phases 1-2 touch no schema.
- [ ] **NaN/Inf safety**: batch price parsing (Phase 3) and EDGAR bulk parsing (Phase 2) must drop NaN/Inf values before warehouse writes; delta-stitched price series must guard against NaN rows at the join boundary.
- [ ] **Valuation range order / score bounds**: not touched — no methodology code changes. Enforced via before/after verdict parity checks per phase.
- [ ] **Rate limiting**: Phase 1 FIXES the existing F7 violation (`market_data.get_stock_data` raw `yf.download`/`fast_info` → route through `rate_limiter.download_stock_data` and a rate-limited fast_info). All new yfinance calls (batched download) go through the rate limiter. EDGAR bulk uses SEC's sanctioned bulk file (1 request). No limiter loosening anywhere.
- [ ] **Verdict consistency**: data-layer changes only; verification requires verdict/score parity on a fixed sample per phase (below).
- [ ] **No look-ahead**: price deltas append only dates ≤ today; EDGAR bulk ingests only filed fiscal years; freshness-skip never substitutes newer data with older, only avoids refetching what is already final.

**Protected fixes (FIXED-REGISTRY) preserved:**
1. *FX never-fabricate*: FX path untouched; batch price fallback returns per-ticker failure → ticker skipped, never a fabricated series.
2. *History-depth source chain stacks until ≥10yr, EDGAR never shadowed*: Phase 1's skip triggers only when depth already ≥ IDEAL_DEPTH; below that, the existing chain in `fundamental_data.py:328-341` runs unchanged. Phase 2 writes EDGAR data into the warehouse *before* the chain runs — it feeds the chain, doesn't bypass it. Empty/failed bulk parses are never written.
3. *Currency-stitch guard*: EDGAR bulk rows saved with `currency='USD'`, `source='sec_edgar_bulk'` — same currency discipline as the existing per-ticker EDGAR path; FMP gate untouched.
4. *Single analysis engine*: no fork. All changes are inside `get_stock_data`, `fundamental_downloads`, and callers passing `db_client` — `run_single_analysis` remains the only per-ticker path.
5. *On-demand cooldown exclusion*: Phase 1 adds `db_client=db` to the on-demand call but does NOT touch `kind='on_demand'` tagging or the db.ts read filters.
6. *Confidence depth honesty*: warehouse-served statements flow through the same `confidence.py` per-statement year counts; `cash_flow_years` key untouched.
7. *Auth on mutating on-demand routes*: untouched.

## Phases

### Phase 1a: Reuse what we have — unconditional fixes (no schema, no new sources, ship immediately)
| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| Pre-task (read-only): measure warehouse coverage — run `SELECT ticker, COUNT(DISTINCT fiscal_year) FROM mosee_financial_history GROUP BY 1` against the DB and record hit-rate/depth distribution in the plan/STATUS notes | none (DB query only) | feature-builder | Answers former Open Question 1; sizes the real savings for Phase 1b and Phase 2 before any skip logic is built |
| Fix F7: route `get_stock_data`'s `yf.download` through `rate_limiter.download_stock_data` (line 394) and replace the raw `yf.Ticker(ticker).fast_info` with a rate-limited/cached equivalent (extend `rate_limiter.py` with a `get_fast_info` wrapper if none exists) | `MOSEE/data_retrieval/market_data.py:42-93`, `MOSEE/data_retrieval/rate_limiter.py` | feature-builder | Preserve GBp minor-unit conversion (lines 72-80) exactly |
| Pass `db_client` into the on-demand engine call | `scripts/run_on_demand.py:78` (`run_single_analysis(..., db_client=db)` — construct the client before the call, reuse for the save block) | feature-builder | Closes the STATUS.md deferred debt; on-demand tickers stop re-fetching warehoused history |
| Log a per-run fetch counter (requests made vs. skipped-via-warehouse) so savings are measurable | `MOSEE/data_retrieval/rate_limiter.py` (counter already partially exists in stats), `scripts/run_weekly_analysis.py` (print summary) | feature-builder | Baseline metric for all later phases |

**Exit criteria**: `python -m pytest tests/` green; warehouse-coverage numbers recorded; every yfinance call in a sample run passes through the rate limiter (no raw `yf.download`/`fast_info` remains in `market_data.py`); on-demand run of a warehoused ticker logs `[Warehouse] N years`; verdict parity sample (below) passes.

### Phase 1b: Freshness-skip for fundamentals — **Status: UNBLOCKED (OQ2 answered 2026-07-21: 90-day window approved)**
Patrick approved the 90-day policy: skip refetch when the warehouse's latest fiscal year is present and was fetched within 90 days; `MOSEE_FORCE_REFRESH=1` escape hatch stands.

| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| Freshness-skip in `fundamental_downloads`: when warehouse depth ≥ IDEAL_DEPTH (10) AND warehouse's latest fiscal year is fresh (proposed policy pending OQ2: latest `fiscal_year` ≥ current_year − 1, `fetched_at` within 90 days — configurable via env `MOSEE_FUNDAMENTALS_MAX_AGE_DAYS`), skip `get_financial_statements` and the extended chain entirely and serve statements from the warehouse | `MOSEE/data_retrieval/fundamental_data.py:236-341`, `MOSEE/db_client.py` (expose `fetched_at` for latest year — read-only query addition, no schema change) | feature-builder | Below threshold: existing behavior byte-for-byte. Escape hatch: `MOSEE_FORCE_REFRESH=1` env bypasses the skip |

**Exit criteria**: OQ2 answered and policy constants set accordingly; a 10-ticker run with warm warehouse shows statement fetches skipped and request counter reduced; verdict parity sample passes; `MOSEE_FORCE_REFRESH=1` restores pre-skip behavior byte-for-byte.

### Phase 2: EDGAR bulk ingest (US fundamentals in one download)
| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| **FIRST — verify parser compatibility (assumption gate)**: download `companyfacts.zip`, extract one known CIK (e.g. AAPL, CIK 0000320193), run the (refactored) `sec_edgar.py` facts-parser on both the bulk-file JSON and the live `companyfacts` API response for the same CIK, assert identical statement output (same years, same line items, same values). If shapes differ, write an adapter before any ingest code | scratch script only (no production files changed by this task) | feature-builder | The plan's parser-reuse claim is an assumption until this passes; do not build the ingest script first |
| New script `scripts/ingest_edgar_bulk.py`: download `companyfacts.zip` (with SEC User-Agent header, resumable, ~1GB), stream-extract only the CIK JSONs for tickers in our universe (resolve via existing `resolve_cik`), parse with the existing XBRL mapping logic, write to warehouse via `db_client.save_financial_history(..., currency='USD', source='sec_edgar_bulk')` | new `scripts/ingest_edgar_bulk.py`; refactor-only extraction in `MOSEE/data_retrieval/sec_edgar.py` so the facts-JSON→statements parser is callable with an already-loaded dict (no behavior change to per-ticker path) | feature-builder | Zip is per-CIK JSON files — stream from zip, never unzip all 18k filers. Empty/failed parses: skip, never write |
| Add a monthly pre-step to the workflow: run bulk ingest before the analysis loop (separate step, failure non-fatal — falls back to existing per-ticker chain) | `.github/workflows/weekly-analysis.yml` | feature-builder | Keeps the per-ticker EDGAR path as fallback (protected fix #2: EDGAR never shadowed, chain unchanged) |

**Exit criteria**: parser-compatibility check passed (bulk JSON and live API JSON produce identical parsed statements for a known CIK) — a hard gate before the rest of the phase counts; ingest run populates ≥10 fiscal years for ≥80% of US tickers in the universe; subsequent analysis run shows Phase 1's skip firing for those tickers (fetch counter drops accordingly); verdict parity on US sample; the per-ticker EDGAR path still works when warehouse is empty for a ticker.

### Phase 3: Price warehouse + incremental & batched prices (SCHEMA — run paranoid via `jimmy schema`)
| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| New table `mosee_price_history` (ticker, date, close, currency, source, fetched_at; PK (ticker, date)); save/get/latest-date methods in Python; matching table declaration + typed read helper in TypeScript — ONE unit, same phase | `MOSEE/db_client.py` (init + `save_price_history`/`get_price_history`/`get_latest_price_date`), `web/src/lib/db.ts` (schema parity + `getPriceHistory` type/helper) | db-engineer | Store closes in MAJOR currency units (GBp→GBP conversion applied before write) with currency column; append-only upserts |
| Warehouse-first prices in `get_stock_data`: read stored series 2020→latest stored date, fetch only the delta (latest+1→today) via the rate-limited path, stitch, persist delta | `MOSEE/data_retrieval/market_data.py:42-93`, `MOSEE/analysis_runner.py:97` (pass `db_client` down — signature extension with default None so paths without DB behave exactly as today) | feature-builder | NaN guard at stitch boundary; if delta fetch fails, serve warehouse-only ONLY if the stored series reaches within 5 trading days of today (constant `MAX_PRICE_STALENESS_TRADING_DAYS = 5` — bounds how stale a `current_price` can silently be; one week of price drift is the most a valuation snapshot may absorb without a fresh quote), else full refetch or skip the ticker |
| Batched delta pre-fetch in the batch runner: before the per-ticker loop, group tickers by needed delta window, fetch in ~50-ticker `yf.download` chunks through the rate limiter, persist to price table; per-ticker loop then hits price warehouse | `scripts/run_weekly_analysis.py:129-186`, `MOSEE/data_retrieval/rate_limiter.py` (batched download wrapper) | feature-builder | Detect silently-missing tickers in batch response → those tickers fall back to single-ticker fetch; never fabricate |

**Exit criteria**: dual-stack parity check passes (db-engineer gate); second consecutive run fetches only ~1 month of prices per ticker; batch runner price requests ≤ 30 for the full universe; verdict parity sample passes (current_price, 52wk hi/lo, average-price valuations identical to a fresh-fetch control run for the sample).

### Phase 4 (decision gates, no build until Patrick answers)
| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| Sharding trial: 2-shard matrix using `MOSEE_SKIP`/`MOSEE_LIMIT`, measure empty-response throttle rate per shard | `.github/workflows/weekly-analysis.yml` | feature-builder | Adopt only if empty-response rate does not rise; wall-clock lever, not request lever |
| Paid seed decision: if budget approved, one-month FMP run of existing `bootstrap_warehouse.py` for the ~384 non-US tickers | `scripts/bootstrap_warehouse.py` (exists — no changes expected) | — | Gated on open question 3 |

**Exit criteria**: explicit go/no-go recorded in STATUS.md.

## Verification
- **Fetch-count metric** (Phase 1a instrumentation): monthly-run HTTP request count reduced ≥40% after Phases 1b+2 (warm warehouse), vs. the logged baseline. Phase 3's further reduction is MEASURED, not promised: the ~70% aspiration hinges on the unverified assumption that Yahoo throttles a 50-ticker batch as ~1 request — record the observed batch throttle-cost (requests counted, empty-response rate) and report the actual percentage.
- **Wall-clock**: full run < 3h after Phase 2; < 2h after Phase 3 (baseline 3-7h).
- **Verdict parity sample** (run before AND after each phase, same day, compare verdict + composite score + valuation range) — 10-12 tickers covering every changed code path. Fixed members: `AAPL`, `MSFT` (US mega, EDGAR-covered), `AZN.L` (UK, GBp minor-currency), `7203.T` (Japan, FX conversion), `SAP.DE` (Germany, non-US non-EDGAR). Criteria-selected members, concrete tickers chosen at execution time:
  - **2 threshold-straddlers**: tickers whose latest composite score sits within ~2 points of a verdict boundary — pull from the latest run's `mosee_stock_analyses` rows (`ORDER BY ABS(score − nearest_threshold)`); these are the tickers a data-layer change would flip first.
  - **1 US ticker absent from the EDGAR bulk file** (no resolvable CIK match in `companyfacts.zip`) — exercises the per-ticker fallback chain (Phase 2).
  - **1 ticker forced down the single-ticker price-fetch fallback** — deliberately excluded from (or synthetically failed in) a batch `yf.download` chunk — exercises the batch-omission fallback (Phase 3).
  - **1 distressed/NaN-heavy ticker** (negative equity or sparse statements, pick from known low-confidence rows in the DB) — exercises NaN/Inf gates through the new stitch/parse paths.
  - Requirement: identical verdicts and scores within float noise; ANY difference must be explained by fresher data (e.g. a genuinely newer filing), never by the mechanism change. A silent flip is a phase-blocking failure. Record the concrete criteria-selected tickers in STATUS.md when chosen so before/after runs use the same set.
- **Warehouse honesty**: for a skipped ticker, `confidence.py` year counts equal the warehouse year counts (no phantom depth).
- **On-demand** (Phase 1): re-analyse of a warehoused ticker completes measurably faster and logs the warehouse read; `kind='on_demand'` tagging and cooldown exclusion verified unchanged in db.ts reads.
- **Fallbacks**: with an empty warehouse row (new ticker), full existing chain runs; with a poisoned batch response (ticker missing), single-ticker fallback fires.
- Standard gates: `python -m pytest tests/`, TypeScript build, and for Phase 3 the db-engineer dual-stack review.

## Risks
| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Freshness-skip serves stale fundamentals (late filing/restatement missed) | Medium | Conservative 90-day window on latest-year `fetched_at`; `MOSEE_FORCE_REFRESH=1` escape hatch; latest-year upsert in warehouse already allows revision |
| companyfacts.zip format/URL drift or CI download flakiness | Low-Med | Ingest step is non-fatal — per-ticker chain remains as fallback; checksum/size sanity check before parse |
| Batched `yf.download` silently omits tickers or mangles multi-index columns | Medium | Explicit per-ticker presence check; fallback to existing single-ticker rate-limited path; never fabricate |
| Price-stitch boundary bugs (duplicate/missing days, currency unit mix) | Medium | PK (ticker,date) upsert; store major units + currency column; NaN guard; parity check on 52wk hi/lo & average price |
| More parallelism (Phase 4) trips Yahoo silent throttling | Medium | Trial-gated with empty-response-rate measurement; never adopted by default |
| Warehouse hit-rate is lower than assumed (savings under-deliver) | Unknown | Open question 1 — measure `mosee_financial_history` coverage before building Phase 1's skip; Phase 2 exists precisely to raise US coverage to ~100% |

## Out of Scope
- `extra_large` universe expansion (flagged for Patrick as a probable filter bug — 758 tickers silently excluded).
- Any scoring/valuation/verdict logic.
- Scraping paywalled or ToS-prohibited sources; any new scraper of undocumented endpoints beyond what yfinance/yahoo_timeseries already provide.

## Open Questions for Patrick — ALL ANSWERED 2026-07-21
1. ~~Warehouse coverage today~~ — executed as the read-only pre-task of Phase 1a (coverage SQL query); its answer sizes Phase 1b/2 savings.
2. **Acceptable staleness** — ANSWERED: 90-day window approved. Phase 1b unblocked.
3. **Budget** — ANSWERED: $0 for Phases 1-3; a one-time ~$149 FMP Ultimate month for the non-US seed is pre-approved for a few weeks out, AFTER the free phases are set up. Phase 4's paid seed is a sequencing gate ("free phases done?"), no longer a budget question.
4. **`FMP_API_KEY` in GH secrets** — ANSWERED: Patrick unsure; `gh` CLI unavailable locally to check. Workflow wires it (`weekly-analysis.yml:64`); if unset it resolves empty and the FMP leg silently skips — consistent with STATUS.md's "Patrick to sign up" note. Confirm in repo Settings before the Phase 4 seed; if a key exists, check which plan (legacy terms may differ).
