# MOSEE Consistency Audit — 2026-07-06

**Trigger**: `jimmy review` — complete review focused on consistency of implementation.
**Method**: Three agents in parallel, read-only — `drift-detector` (pattern/naming/dual-stack drift), `reviewer` (bugs caused by inconsistency + security checklist), `quant-reviewer` (numeric invariants on every code path). Findings below are deduplicated across the three reports; corroboration is noted where agents converged independently.

**Quant-reviewer gate verdict: BLOCKED** — the platform currently runs two divergent analysis engines; the same ticker can receive opposite verdicts depending on which button triggered the analysis.

---

## The root cause (found independently by all three agents)

`scripts/run_weekly_analysis.py` and `scripts/run_local_report.py` each carry a private ~700-line copy of `run_single_analysis` (557 lines still identical, diff-measured). The web "Run Analysis" button (`web/src/app/api/analyze/[ticker]/route.ts:15-18` → `scripts/run_on_demand.py:49-58`) imports the **local** copy; the GitHub Actions cron runs the **weekly** copy. Several correctness fixes landed in the weekly copy only — its comments explicitly warn against things the local copy still does. Both paths upsert into `mosee_stock_analyses` on `(ticker, analysis_date)` (`db_client.py:692`), so a web re-analyse **overwrites the honest weekly row with the divergent on-demand row**.

At least 7 of the P0/P1 findings below are symptoms of this single fork.

---

## P0 — Invariant breaches / bugs / security

### P0-1. Forked pipeline: on-demand path produces different (and wrong) numbers vs weekly
*Corroborated by all three agents.* Concrete deltas, each verified in source:

| # | Delta | On-demand (`run_local_report.py`) | Weekly (`run_weekly_analysis.py`) | Impact |
|---|-------|-----------------------------------|-----------------------------------|--------|
| a | Growth sign flipped | `abs(earnings_growth)` at `:342, :488` | signed, floor −10% (`:373, :477`) | Traced numerically: FCF $100M/100M shares/−10% growth/10% discount → DCF base **$5.87 weekly vs $24.71 on-demand (4.2×)**. Decliner verdicts flip SELL→BUY. Lynch `growth < 0` branch (`mosee_intelligence.py:351`) unreachable on-demand. |
| b | Phantom growth imputation | `if earnings_growth == 0: earnings_growth = 0.05` (`:334-335`) | explicitly refuses — comment at `:371-373` | OE perpetuity fair value doubles (10× → 20× OE) |
| c | Fabricated EPS history | `eps_10yr_ago = eps * 0.7` (`:291`) hard-codes 42.9% growth → Graham criterion 5 auto-passes; also passes **total** net income where per-share is needed (`:298` vs `indicators.py:173-191`) | real history or honest 0 (`:315-327`) | Graham lens + composite quality (20% weight) wrong on-demand |
| d | No empty-income-statement gate | absent | aborts (`:134-136`, "zeroed earnings" comment) | Zeroed-EPS/revenue rows producible from the web, upsert over weekly rows |
| e | `None`-unsafe MoS math | `pad_mos = ... if pad_value != 0 else 0` (`:390-396`) — `mos_dollar` returns `None` for values ≤0/NaN (`MOS.py:33-35`) → `TypeError` at `None < 0` / `1/None` | `_calc_mosee` checks `is None` (`:437-448`) | Distressed/loss-making tickers **crash** on-demand (masked as "No data found" by the blanket except at `:789` + `run_on_demand.py`), succeed weekly |
| f | Negative/0-sentinel MOSEE stored | stores 0 or genuine negatives (`:396-403`) | stores `None` | Same DB columns carry three meanings (NULL / 0 / negative); `profile.py:69-73` `max()`es negatives |
| g | `implied_annual_return` never computed | key absent → `db_client.py:757` writes NULL | computed (`:751-755`) | Any user re-analyse **drops the ticker from the Doubler screen** (`ScreenerClient.tsx:46`) regardless of merit. Weekly conversely lacks the local path's scuttlebutt (`run_local_report.py:422-470`). |

**Fix**: Extract one `run_single_analysis` into the `MOSEE/` package (superset: weekly's corrected math + implied return + scuttlebutt + warehouse); all three scripts become thin wrappers. Also snake_case the Title-Case result-dict contract (`db_client.py:727-757` reads `"Ticker Symbol"`, `"PAD MoS"`, …) in the same move.
**Interim mitigation**: point `run_on_demand.py` at the weekly implementation (or disable the re-analyse button) until unification ships.
**Protected-fix warning**: the FX never-fabricate blocks (`run_local_report.py:~166-178`, `run_weekly_analysis.py:~186-193`, per `.claude/FIXED-REGISTRY.md`) must survive consolidation verbatim.
**Gate**: quant-reviewer requires a before/after verdict comparison on named tickers after the merge (methodology rule).

### P0-2. Unauthenticated mutation/spawn routes (auth convention split)
*Corroborated: reviewer + drift-detector.*
- `/api/knowledge-base` POST/DELETE (`route.ts:102-204`): anonymous file **write** (`writeFileSync:129`), **delete** (`unlinkSync:160`), and 600s Python spawns — no `auth()`, no concurrency guard, uncaught `request.json()` (500 instead of 400).
- `/api/analyze/[ticker]` POST (`route.ts:62-96`) and `/api/ai-analysis/[ticker]` POST (`route.ts:65-121`): unauthenticated Python spawns; ai-analysis spends paid Gemini credits. Per-ticker `Set` guard is per-process only.
- Contrast: `/api/deep-dive/trigger:7-10` and every `/api/wealth-tree/*` route require a session.
**Fix**: apply the deep-dive trigger's `auth()` pattern to all mutating routes; add the in-flight guard to knowledge-base.

### P0-3. `composite_ai_score` NUMERIC-as-string crashes the AI analysis card exactly when data exists
`@vercel/postgres` returns NUMERIC as strings; `db.ts:12-34` converts everywhere except `api/ai-analysis/[ticker]/route.ts:52-58`, whose raw row reaches `AnnualReportAnalysis.tsx:172,181` where `"72.50".toFixed(0)` throws. Works only when the score is null. Same latent trap across `wealth-tree-db.ts` (`:203, :252, :291, :323, :378, :462` — `rows as unknown as T[]`, only `getWealthProfile` coerces).
**Fix**: one shared numeric row-mapper used by `db.ts`, `wealth-tree-db.ts`, and route-level SQL.

### P0-4. On-demand runs silently suppress the monthly deep dive
`run_on_demand.py:81` writes a `mosee_analysis_runs` row per web analysis (kind defaults `'scheduled'`, `db_client.py:522`); the cron's cooldown check (`deep-dive.ts:51-75` via `db.ts:304-325`) has no kind/scope filter. One single-ticker analysis inside 28 days re-arms the cooldown → the full-market deep dive can be **perpetually skipped**. Also: an in-flight 2-minute on-demand run 409s the deep-dive trigger, and the status UI shows a "1 stock" run as the latest deep dive.
**Fix**: tag on-demand runs (`kind='on_demand'`) and filter cooldown/active checks to full-market runs. Schema-adjacent → db-engineer parity check on both stacks.

### P0-5. Three quality-grade scales for the same 0–100 score
*Corroborated by all three agents.*
- `mosee_intelligence.py:181-194`: A+≥90, A≥80, B≥70, C≥60, D≥50 (stored `quality_grade`)
- `composite_score.py:653-662`: A≥80, B≥70, C≥55, D≥40, no A+ (rendered via `QualityScoreBreakdown.tsx:98`)
- `MarketPulse.tsx:10-17`: A+≥90, A≥75, B≥60, C≥40, D≥20 (TS re-derivation)
Score 58 = "D" on the stock badge and "C" in the quality panel **on the same page**; 76 = B/B/A.
**Fix**: one grading function in Python, grade shipped in the payload (the pattern `VerdictExplanation.tsx:94-124` already gets right); delete the two rogue scales.

---

## P1 — Wrong-advice surfaces & likely bugs

1. **Top-picks ranks the *least*-discounted stock first** — `db.ts:85` tiebreaks `margin_of_safety DESC`; engine convention is lower MoS ratio = cheaper = better (`valuation_range.py:64-73`). Fix: `ASC`; audit other MoS sorts. *(quant)*
2. **PDF report maps WATCHLIST → "exit position"** — `api/report/[ticker]/route.ts:1863-1868` defaults everything below HOLD to exit; engine semantics: WATCHLIST = quality company, wait for entry (`mosee_intelligence.py:42, 654-657`). Fix: add WATCHLIST/INSUFFICIENT DATA branches. *(quant)*
3. **NaN `earnings_equity` passes the earnings-power verdict gate** — `mosee_intelligence.py:517-522` checks `<= 0` and `is None`; NaN is neither, downstream checks all skip → unknown-earnings stock can reach BUY. NaN is producible (`fundamental_data.py:640` unguarded division). Fix: `math.isnan` guard (one line). *(quant)*
4. **Two confidence systems, same vocabulary, different scales** — `confidence.py:311-316` (HIGH≥80, floor 30) vs `valuation_range.py:265-273` `ValueConfidence` (HIGH≥70, has SPECULATIVE; this one gates verdicts at `mosee_intelligence.py:489`). "HIGH" means different things on adjacent UI. Fix: unify or rename surfaces ("data confidence" vs "valuation confidence"). *(quant)*
5. **Web MoS color band contradicts the buy threshold** — `ValuationMethodsCard.tsx:68-74` colors <0.75 "good"; engine BUY requires ≤0.70. MoS 0.72 renders emerald while the engine just refused it a BUY. *(quant)*
6. **StockLookup MOSEE bands 3–4× looser than everywhere else** — `StockLookup.tsx:45-47` (0.012/0.03/0.07) vs engine + 4 other components (0.05/0.10/0.15); MOSEE 0.04 is an automatic BUY-blocker but colors "OK". *(quant)*
7. **Doubler screen gates differ web vs CLI** — `ScreenerClient.tsx:43-53` adds a valuation-confidence gate, has no freshness gate; `screen_stocks.py:38-43` is the inverse (60-day staleness vs the web's separate 45-day constant). Same preset name, different stock lists. *(reviewer + drift)*
8. **Rate-limiter bypass on the primary price path** — `market_data.py:52,54,101` raw `yf.download`/`yf.Ticker`; `fetch_preview.py:24,45` raw `yf.Search`. The chokepoint (`data_retrieval/rate_limiter.py`) is skipped for price/history. Previously flagged in `reports/DEEP-DIVE-2026-06-12.md:79`, still open. Invariant 7 (rate-limit respect). *(drift)*
9. **Python spawn boilerplate copy-pasted 4×** with divergent timeouts (120s/180s/20s/600s), output handling, and concurrency guards (2 of 4). Fix: `runPythonScript()` in `lib/python.ts`. *(drift)*
10. **API error envelope in three dialects** — `{status:'error',error}` vs bare `{error}` vs `error` as a **boolean** (`ticker-search/route.ts:44,62`); wealth-tree success shapes also disagree. Plus mixed snake_case/camelCase payloads (`current_price` vs `currentPrice`; `symbol` vs `ticker`). *(drift)*
11. **Four failure conventions + five NaN-guard idioms in Python** — return-None / inf-sentinel / `{'error':...}` / `{'status':...}`; `math.isnan` / `pd.isna` / `np.isnan` / `x != x` / try-except-float, with three private "coerce or default" re-implementations. Fix: shared `MOSEE/numeric.py` + documented failure contract. *(drift)*
12. **Email uniqueness checked case-insensitively, enforced case-sensitively** — `auth-db.ts:20-27` vs `db_client.py:291` (`TEXT UNIQUE`); duplicate-case signups both insert, login then resolves nondeterministically. Fix: lowercase at insert + `LOWER(email)` unique index. *(reviewer)*
13. **Verdict/score presentation constants duplicated across TS** — PDF RGB palette already diverged from `types/mosee.ts:390-423`; MOSEE color bands hard-coded 4×; verdict priority re-encoded as SQL CASE 5× in `db.ts`; confidence bands copied from `confidence.py` into `ConfidenceBreakdown.tsx`. *(drift)*

---

## P2 — Hardening / hygiene (abridged; see agent reports for full lists)

- **Range ordering only enforced at composite level** — per-method constructors invert (cons > base > opt) at growth ≤ −15% (`valuation_range.py:417-439, 638-651`); currently unreachable only because the −10% floor lives in a *different module* (`fundamental_data.py:884`). Invariant 3 defended by coincidence. *(quant)*
- **Composite score treats missing data as 0, silently** — data-poor ≡ genuinely-poor, confidence unaffected (invariant: confidence honesty); nothing asserts weights sum to 1.0 (`composite_score.py:646` `weights.get(name, 0.2)` fallback). *(quant)*
- **Lens vs component missing-data defaults disagree** (PEG: 50 vs 0; Fisher: 50 vs 0; Buffett D/E: 10pts vs 0). *(quant)*
- **PAD discounts at 4% while DCF uses 10%** → `pad_mos` systematically more generous. *(quant)*
- **`'Net Interest Income'` as Interest-Expense fallback** breaks interest coverage for banks (`fundamental_data.py:633-640`). *(quant)*
- **Years-to-payback bands differ within the web** (SnapshotSection 15/25 vs EarningsChart 10/20). *(quant)*
- **Historical statements converted at today's FX rate** — growth rates unaffected, absolute chart values anachronistic; identical both paths. *(quant)*
- **`has_margin_of_safety` fallback hardcodes 0.7** ignoring risk-adjusted 0.60/0.50 (`profile.py:181`); **LOW confidence → INSUFFICIENT_DATA in `profile.py:316-318`** contradicting the engine's floor-at-LOW design. *(reviewer)*
- **Minor-currency map duplicated in `fetch_preview.py:118-128`** and already drifted (`ZAr` missing). *(reviewer)*
- **Ticker matching mixed** — `UPPER()=UPPER()` in db.ts vs exact-match in ai-analysis route + db_client.py. *(reviewer)*
- **Dead code (caller-verified)**: `technical_analysis.py`, `history.py`/`filters.py` re-exports, `MOS.mos_debt`, unreachable `AVOID` verdict branches (`mosee_intelligence.py:671, 781`), stale `AnalysisRun` interface (`types/mosee.ts:140-147`), 6 unwired wealth-tree update/delete handlers, unused `reportlab`/`matplotlib`/`rich` deps, undeclared `requests` dep, stale scripts with raw `DELETE FROM mosee_stock_analyses`. *(drift)*
- **Pattern outliers**: scripts using `client._get_conn()` + raw SQL; `stocks/page.tsx` reading a CSV instead of Postgres; 7 needless `'use client'` components; 4+ divergent market-cap formatters; ticker sanitizer copied 3×; `weekly-analysis.yml` actually monthly; the money-math primitives (`valuation.py`, 0/8 functions) untyped while orchestration is typed; `industry_pe: 15` hard-coded in the weekly script. *(drift)*

---

## What's clean (verified, not assumed)

- **SQL injection**: clean throughout — psycopg2 params + tagged templates; the one f-string interpolates a whitelisted column name.
- **Verdict vocabulary**: consistent 3-way (Python enum / DB CHECK / TS union), and verdict *derivation* is server-side only — `VerdictExplanation.tsx` reading thresholds from `verdict_rationale` is the pattern to replicate.
- **Wealth-tree routes**: uniformly session-checked and user-scoped; cron route has the correct bearer-secret pattern.
- **MoS display semantics** (lower = better): consistent across engine, `formatMoS`, PDF, and sorts — inversion specifically checked, none found (except the P1-1 tiebreak).
- **Runs-table migrations**: properly mirrored dual-stack (`db_client.py:123-153` vs `ensureDeepDiveSchema`).
- **All 6 FIXED-REGISTRY entries verified intact.** Two remediation collisions to respect: pipeline unification must preserve the FX never-fabricate blocks; confidence centralization must not merge the protected `cash_flow_years` key distinction in `confidence.py`.

---

## Remediation order (Jimmy's routing)

| # | Action | Closes | Route |
|---|--------|--------|-------|
| 1 | **Unify `run_single_analysis`** into `MOSEE/` package (weekly math is canonical; add implied return + scuttlebutt; snake_case result dict). Interim: point `run_on_demand.py` at weekly. | P0-1 a–g | `jimmy plan unify-analysis-pipeline` → execute paranoid; quant-reviewer before/after verdict comparison mandatory |
| 2 | **Quick-fix batch** (each ≤5 lines): NaN guard in earnings-power gate; `getTopPicks` sort `ASC`; PDF WATCHLIST branch; `composite_ai_score` numeric conversion | P1-3(quant), P1-1(quant), P1-6(quant), P0-3 | `jimmy fix` (thorough — no existing tests) |
| 3 | **Auth sweep**: `auth()` on knowledge-base/analyze/ai-analysis mutations + shared `runPythonScript` helper | P0-2, P1-9 | `jimmy fix` (reviewer security checklist) |
| 4 | **Deep-dive cooldown**: `kind='on_demand'` + filtered cooldown | P0-4 | `jimmy schema` (touches both stacks) |
| 5 | **One grade scale + centralized presentation constants** (grades, MoS/MOSEE/payback bands, Doubler preset, verdict palette) — Python-authoritative, shipped in payload | P0-5, P1-5/6/7/13, P2 payback | `jimmy methodology` (touches verdict-adjacent display thresholds) |
| 6 | **Confidence system rename/unification** | P1-4 | `jimmy methodology` (council-consult worthy) |
| 7 | Rate-limited yfinance wrappers; `MOSEE/numeric.py`; error-envelope sweep; email lowercasing; dead-code removal | P1-8/10/11/12, P2s | `jimmy fix` batches, standard mode |
