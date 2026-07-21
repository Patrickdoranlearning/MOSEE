# PLAN: Prospective Validation Schema — `mosee_verdict_outcomes`
**Status**: Implemented (2026-07-21 — feature-builder, db-engineer PARITY PASS; §10 open questions for Patrick still outstanding, defaults adopted: stop −50%, EUR barriers, ACWI benchmark)
**Date**: 2026-07-21
**Mode**: paranoid (`jimmy schema` — design → Jimmy review → implementation later)
**Origin**: `reports/UNIVERSE-BAGGER-REVIEW-2026-07-21.md` (Lopez de Prado validation gap, Phase 2 recommendation #11), approved by Patrick.
**Prime references**: `MOSEE/db_client.py`, `web/src/lib/db.ts`, `scripts/run_weekly_analysis.py`, `MOSEE/analysis_runner.py:150-227`, `plans/PLAN-cheaper-universe-data.md` (Phase 3 coordination).

## Goal

Give MOSEE a prospective, triple-barrier outcomes ledger: every verdict the engine emits becomes a trackable bet with an entry price, a +100% profit-take barrier (Patrick's Doubler threshold: 2x in 5y ≈ 14.87% CAGR), a stop barrier, and a 5-year expiry — labeled by first touch, marked monthly, across ALL verdict cohorts (AVOID rows are the free control group). Until ~250 independent BUY-cohort labels exist, the dashboard's honest status remains **unvalidated** — this table is how that changes.

## Non-Goals

- No backtesting on the current universe file (survivorship-biased — explicitly forbidden by LdP).
- No ML models, no bet-sizing, no tuning of weights based on outcomes (zero labels exist yet).
- No UI pages this pass (db.ts read helpers + types only; a dashboard is a later `jimmy build`).
- No changes to verdict logic, scoring, or valuation.
- No `mosee_price_history` table creation (that is PLAN-cheaper-universe-data Phase 3's deliverable — this plan only coordinates with it).

---

## Current State (from reading both clients)

| Piece | State |
|---|---|
| `mosee_stock_analyses` | Keyed `UNIQUE(ticker, analysis_date)`, upserted per run. Holds `verdict` (9-value CHECK incl. `INSUFFICIENT DATA`), `current_price` (**USD-converted**), quality/MoS/confidence columns. `run_id` is `ON DELETE CASCADE` → `clear_all_data()` in `run_weekly_analysis.py:189-202` can vaporize analysis rows. |
| `mosee_analysis_runs` | Has `scope JSONB DEFAULT '{}'` (added additively, merged via `||` in `start_analysis_run`) — **an existing column that can hold the universe snapshot hash; no new column needed**. |
| Native price + FX at analysis time | `analysis_runner.py:207-227`: `raw_data['market_data']` carries USD `current_price`, `stock_currency`, `trading_to_usd_rate`. Native close = `current_price_usd / trading_to_usd_rate`. `raw_data` is popped and discarded right after save in `run_weekly_analysis.py:175` — the enrollment hook must run **before** that pop. |
| FX discipline | `get_exchange_rate_to_usd` returns `None` on failure — never a fabricated 1.0 (FIXED-REGISTRY protected). All FX to EUR below inherits this rule. |
| `web/src/lib/db.ts` | Read-only consumer; `AnalysisRun` type defined in db.ts itself (precedent for run-adjacent types living there); NUMERIC→number conversion via explicit field lists; missing-column tolerance via try/catch fallback (see `getStockSummaries`). |
| Migration pattern | `init_database()`: `CREATE TABLE IF NOT EXISTS` + `ADD COLUMN IF NOT EXISTS` loops + `CREATE INDEX IF NOT EXISTS`. Idempotent, runs at the start of every analysis. |

---

## Proposed Change

### 1. SQL — new table (additive only; runs inside `init_database()`)

```sql
CREATE TABLE IF NOT EXISTS mosee_verdict_outcomes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Identity + provenance. SET NULL (never CASCADE): outcomes must survive
    -- clear_all_data() and any analysis-row deletion. History is the product.
    ticker TEXT NOT NULL,
    entry_analysis_date DATE NOT NULL,
    analysis_id UUID REFERENCES mosee_stock_analyses(id) ON DELETE SET NULL,
    run_id UUID REFERENCES mosee_analysis_runs(id) ON DELETE SET NULL,

    -- The signal being tested. INSUFFICIENT DATA is deliberately absent from
    -- the CHECK: it is not a signal and is never enrolled.
    verdict TEXT NOT NULL CHECK (verdict IN (
        'STRONG BUY', 'BUY', 'ACCUMULATE', 'HOLD',
        'WATCHLIST', 'REDUCE', 'SELL', 'AVOID'
    )),

    -- Covariate snapshot: self-sufficient even if the analysis row is deleted.
    quality_grade TEXT,
    quality_score NUMERIC,
    margin_of_safety NUMERIC,
    confidence_score NUMERIC,

    -- Entry pricing, fully auditable. Native close is the snapshot close in
    -- trading-currency MAJOR units (GBp already normalized upstream).
    -- fx_native_to_eur is the composed cross rate at entry
    -- (= trading_to_usd_rate / eur_to_usd_rate). NULL = FX unavailable —
    -- NEVER a fabricated 1.0. entry_price_eur = native × fx (NULL if fx NULL).
    entry_price_native NUMERIC,
    entry_currency TEXT,
    fx_native_to_eur NUMERIC,
    entry_price_eur NUMERIC,
    entry_price_usd NUMERIC,
    entry_price_source TEXT NOT NULL DEFAULT 'analysis_close',

    -- Triple-barrier configuration (per-row, so policy changes never rewrite
    -- history). Returns are FRACTIONS: 1.00 = +100%, -0.50 = -50%.
    barrier_up NUMERIC NOT NULL DEFAULT 1.00 CHECK (barrier_up > 0),
    barrier_down NUMERIC NOT NULL DEFAULT -0.50 CHECK (barrier_down > -1 AND barrier_down < 0),
    horizon_days INTEGER NOT NULL DEFAULT 1826 CHECK (horizon_days > 0),  -- 5y incl. one leap day
    expiry_date DATE NOT NULL,          -- entry_analysis_date + horizon_days, computed at insert
    benchmark_ticker TEXT NOT NULL DEFAULT 'ACWI',

    -- Lifecycle. OPEN is the only non-terminal state; first touch wins.
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN (
        'OPEN', 'PT_HIT', 'STOP_HIT', 'EXPIRED', 'DELISTED', 'ACQUIRED'
    )),
    label_date DATE,                    -- date of first barrier touch / expiry / event
    time_to_barrier_days INTEGER,       -- label_date - entry_analysis_date
    terminal_return NUMERIC,            -- EUR total return at label_date
    max_drawdown NUMERIC,               -- worst peak-to-trough of the EUR series, entry→label
    benchmark_return NUMERIC,           -- benchmark EUR total return over the same window

    -- Marking bookkeeping (OPEN rows). A blocked mark records WHY — a row is
    -- never silently stale and never fabricated.
    last_marked_at TIMESTAMPTZ,
    last_mark_date DATE,                -- last price date used
    last_return NUMERIC,                -- EUR total return as of last_mark_date
    mark_source TEXT,                   -- 'price_history' | 'yfinance_batch' | 'yfinance_single' | 'manual'
    mark_blocked_reason TEXT,           -- e.g. 'missing_fx:SEK', 'no_price_data', 'missing_entry_fx'
    consecutive_blocked_marks INTEGER NOT NULL DEFAULT 0,

    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- One enrollment per ticker per analysis day → set-based idempotence.
    UNIQUE(ticker, entry_analysis_date),

    -- Terminal states must carry their evidence.
    CHECK (status = 'OPEN' OR label_date IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_mvo_status  ON mosee_verdict_outcomes(status);
CREATE INDEX IF NOT EXISTS idx_mvo_ticker  ON mosee_verdict_outcomes(ticker);
CREATE INDEX IF NOT EXISTS idx_mvo_verdict ON mosee_verdict_outcomes(verdict);
CREATE INDEX IF NOT EXISTS idx_mvo_open_expiry ON mosee_verdict_outcomes(expiry_date) WHERE status = 'OPEN';
```

**How it runs**: appended to `init_database()` in `MOSEE/db_client.py`, matching the existing `CREATE TABLE IF NOT EXISTS` pattern — migrates automatically on the next analysis run. No manual psql step. No ALTER/DROP of any existing table.

### 2. Key design decisions (and why)

**D1 — Enrollment rule: one row per (ticker, verdict change), not per weekly row.**
A row is enrolled when the run's verdict for a ticker **differs from the verdict on that ticker's most recently enrolled outcome row** (any status), or when the ticker has no outcome row at all. Rationale: weekly `(ticker, analysis_date)` rows would create thousands of ~totally-overlapping 5y windows — pseudo-replication that inflates apparent sample size (exactly LdP's overlapping-label objection). A verdict *change* is a genuine new signal event; an unchanged verdict is the same bet restated. Consequences accepted: (a) initial run enrolls one row per analyzable ticker (~1,035); (b) a ticker can hold multiple concurrent OPEN rows from successive verdict regimes — intended, each is an independent signal record; (c) verdict oscillation (HOLD↔WATCHLIST) creates a row per flip — see OQ2 for an optional damper. `INSUFFICIENT DATA` never enrolls (no signal; often no usable price), enforced by the CHECK.

**D2 — Return basis: recomputed from a single dividend-adjusted series at marking time; stored entry prices are audit anchors, not the divisor.**
At each marking run the job fetches the **dividend/split-adjusted** native close series from `entry_analysis_date` to today (one source, one adjustment basis) and computes `r_t = (P_t · fx_t) / (P_0 · fx_0) − 1`, where `P_0` is the adjusted close **from that same fetched series** at (or first trading day after) entry, and `fx` is the daily native→EUR rate. This makes returns immune to retroactive split/dividend re-adjustment (the ratio shares one basis) and captures total return. The stored `entry_price_native/eur/usd` columns exist for auditability and sanity checks (`P_0_raw ≈ entry_price_native` within adjustment), never as the return denominator.

**D3 — Currency: barriers are evaluated on EUR total return.**
Patrick is an Irish investor; a "double" that evaporates in FX terms is not a double. EUR series built as daily `adjusted_native_close × fx_native_to_eur(t)`, with the cross rate composed from the existing USD-pair machinery (`native→USD ÷ EUR→USD`). FX gap policy: weekend/holiday gaps forward-filled to a maximum of 7 calendar days; beyond that the affected dates are unmarkable (blocked, reasoned), never bridged. Missing FX at entry → row enrolls with `fx_native_to_eur`/`entry_price_eur` NULL and is marked blocked (`missing_entry_fx`) until rates for its currency exist — it is never labeled from fabricated FX. (Entry FX is re-derivable later from FX history since `entry_analysis_date` is known — see marking job step 6.)

**D4 — First-touch semantics at daily-close granularity.**
Because marking refetches the full daily series since entry, first touch is detected retrospectively at daily resolution even though the job runs monthly: earliest date with `r_t ≥ barrier_up` → `PT_HIT`; earliest with `r_t ≤ barrier_down` → `STOP_HIT`; whichever date is earlier wins; if neither by `expiry_date` → `EXPIRED` with `terminal_return` at the last trading day ≤ expiry. Intraday touches are invisible — documented honestly as "daily-close barrier" semantics.

**D5 — Down barrier: column per row, default −50%.**
LdP: "an explicit stop — deciding it is itself valuable." −50% is the proposed default (deep enough that quality theses aren't stopped out by ordinary drawdowns; Patrick holds through volatility). Per-row column means a future policy change applies only to new enrollments; history is never rewritten. Patrick can override the default before implementation (OQ1).

**D6 — Benchmark: `ACWI` (iShares MSCI ACWI ETF) adjusted close, EUR-converted.**
Simplest honest proxy for "the whole investable world Patrick could have bought instead": one liquid yfinance ticker, dividend-adjusted, converted USD→EUR with the same FX discipline. Stored per row (`benchmark_ticker`) so a later benchmark change never silently re-bases old rows. `benchmark_return` computed over exactly the row's entry→label window.

**D7 — Universe snapshot: reuse `mosee_analysis_runs.scope` — no new column.**
The brief asked to check for an existing column first; `scope JSONB` exists and is already merged additively by `start_analysis_run`. Per run, `run_weekly_analysis.py` computes sha256 + row counts of `data/ticker_data_enhanced.csv` and passes:
```json
"universe": {"file": "data/ticker_data_enhanced.csv", "sha256": "<64 hex>", "rows_total": 7049, "rows_after_filter": 1035}
```
This gives point-in-time integrity (which universe produced which cohort) with zero schema change.

**D8 — Delisting/acquisition are evidence-gated, not auto-inferred.**
An empty yfinance response is ambiguous (throttle vs. delist). Policy: an empty series for a previously-priced ticker increments `consecutive_blocked_marks` with reason `no_price_data`; at ≥ 2 consecutive monthly blocks the marking job prints a loud review list. `DELISTED`/`ACQUIRED` are set by an explicit resolution path (`mark_outcome` with a manual final price/date), never automatically from silence. No fabricated terminal marks.

### 3. Dual-stack touchpoints — ONE unit

#### `MOSEE/db_client.py` (Python)

| Function | Signature | Notes |
|---|---|---|
| `init_database()` | (modified) | Appends the DDL block above. |
| `MOSEEDatabaseClient.enroll_verdict_outcome` | `(self, *, ticker: str, run_id: Optional[str], verdict: str, entry_price_native: Optional[float], entry_currency: Optional[str], fx_native_to_eur: Optional[float], entry_price_usd: Optional[float], quality_grade: Optional[str] = None, quality_score: Optional[float] = None, margin_of_safety: Optional[float] = None, confidence_score: Optional[float] = None, barrier_up: float = 1.00, barrier_down: float = -0.50, horizon_days: int = 1826, benchmark_ticker: str = 'ACWI') -> Optional[str]` | Applies rule D1 internally (SELECT latest row's verdict for ticker; skip-and-return-None if unchanged or verdict == 'INSUFFICIENT DATA'). Resolves `analysis_id` and `entry_analysis_date` via `(ticker, CURRENT_DATE)` lookup in the INSERT's SELECT. Computes `entry_price_eur = native × fx` (NULL-safe) and `expiry_date`. `ON CONFLICT (ticker, entry_analysis_date) DO NOTHING` → idempotent re-runs. Errors print + rollback, return None (matches `save_analysis_result` style — enrollment must never crash the run loop). |
| `MOSEEDatabaseClient.get_open_outcomes` | `(self) -> List[Dict[str, Any]]` | All `status='OPEN'` rows, ordered by ticker; input set for the marking job. |
| `MOSEEDatabaseClient.mark_outcome_progress` | `(self, outcome_id: str, *, last_mark_date: date, last_return: float, max_drawdown: Optional[float], mark_source: str) -> bool` | OPEN row survived another mark: updates last_* fields, resets `consecutive_blocked_marks=0`, clears `mark_blocked_reason`, bumps `updated_at`. |
| `MOSEEDatabaseClient.mark_outcome_blocked` | `(self, outcome_id: str, reason: str) -> bool` | Sets `mark_blocked_reason`, increments `consecutive_blocked_marks`, stamps `last_marked_at`. Never touches return fields. |
| `MOSEEDatabaseClient.label_outcome` | `(self, outcome_id: str, *, status: str, label_date: date, time_to_barrier_days: int, terminal_return: float, max_drawdown: Optional[float], benchmark_return: Optional[float], mark_source: str) -> bool` | Terminal transition; guarded `WHERE status = 'OPEN'` so a labeled row can never be re-labeled by a re-run. |
| `MOSEEDatabaseClient.backfill_entry_fx` | `(self, outcome_id: str, *, fx_native_to_eur: float) -> bool` | Fills entry FX (and derives `entry_price_eur`) on rows enrolled with NULL FX, guarded `WHERE fx_native_to_eur IS NULL`. Used by the marking job when historical FX for the entry date becomes resolvable. |

#### `web/src/lib/db.ts` (TypeScript) — read-only consumer

```ts
export type VerdictOutcomeStatus = 'OPEN' | 'PT_HIT' | 'STOP_HIT' | 'EXPIRED' | 'DELISTED' | 'ACQUIRED'

export type VerdictOutcome = {
  id: string
  ticker: string
  entry_analysis_date: string
  analysis_id: string | null
  run_id: string | null
  verdict: Exclude<Verdict, 'INSUFFICIENT DATA'>
  quality_grade: string | null
  quality_score: number | null
  margin_of_safety: number | null
  confidence_score: number | null
  entry_price_native: number | null
  entry_currency: string | null
  fx_native_to_eur: number | null
  entry_price_eur: number | null
  entry_price_usd: number | null
  entry_price_source: string
  barrier_up: number
  barrier_down: number
  horizon_days: number
  expiry_date: string
  benchmark_ticker: string
  status: VerdictOutcomeStatus
  label_date: string | null
  time_to_barrier_days: number | null
  terminal_return: number | null
  max_drawdown: number | null
  benchmark_return: number | null
  last_marked_at: string | null
  last_mark_date: string | null
  last_return: number | null
  mark_source: string | null
  mark_blocked_reason: string | null
  consecutive_blocked_marks: number
  notes: string | null
  created_at: string
  updated_at: string
}

export type OutcomeCohortSummary = {
  verdict: string
  total: number
  open: number
  pt_hit: number
  stop_hit: number
  expired: number
  delisted: number
  acquired: number
  median_last_return: number | null   // OPEN rows' marked-to-date median
}
```

| Function | Signature | Notes |
|---|---|---|
| `getVerdictOutcomes` | `(status?: VerdictOutcomeStatus): Promise<VerdictOutcome[]>` | NUMERIC→number via a `convertOutcomeNumericFields` field list (same pattern as `convertNumericFields`). **Missing-relation tolerance**: catch Postgres `42P01` (table not yet created by Python migration) and return `[]` — same deploy-order-safety philosophy as `getStockSummaries`' column fallback. |
| `getOutcomeCohortSummary` | `(): Promise<OutcomeCohortSummary[]>` | One GROUP BY verdict query; same `42P01 → []` tolerance. |
| `AnalysisRun` type + its three SELECTs (`getLatestRun`, `getActiveRun`, `createPendingRun`) | add `scope: Record<string, unknown> \| null` | Documents D7's universe snapshot on the TS side. Column already exists in prod (added by both stacks' existing migrations), so adding it to the SELECT lists is deploy-safe in any order. |

The web writes nothing to this table (unlike runs, there is no pending-row pattern); schema creation is Python-only, which is why the `42P01` guard, not an `ensure*Schema()`, is the right TS-side tolerance.

#### `scripts/run_weekly_analysis.py` (enrollment hook + universe hash)

- In `main()`: before `start_analysis_run`, compute `hashlib.sha256` of the CSV bytes + `len(ticker_df)`; after filtering is known, include the `universe` object in the `scope` dict (D7). (Filtered count is known inside `run_analysis`; simplest: pass `rows_total` in `main()`'s scope and let `run_analysis` merge `rows_after_filter` via a small `update_run_scope` — or hash+filter-count both computed in `run_analysis`; implementer's choice, both additive.)
- In `run_analysis` loop, immediately after `save_analysis_result` and **before** `result.pop('raw_data')` (line 175): extract from `result['raw_data']['market_data']` → `current_price` (USD), `stock_currency`, `trading_to_usd_rate`; derive `entry_price_native = usd / trading_to_usd_rate`; derive `fx_native_to_eur = trading_to_usd_rate / eur_to_usd_rate` where `eur_to_usd_rate = get_exchange_rate_to_usd('EUR')` (fetched once per run, cached; `None` → enroll with NULL FX per D3); call `client.enroll_verdict_outcome(...)` with the verdict + covariate snapshot. Failure of enrollment never fails the ticker.

#### `scripts/mark_verdict_outcomes.py` (new) + `.github/workflows/mark-outcomes.yml` (new)

Monthly cron (offset from the analysis cron). Job design:

1. `init_database()` (idempotent), `get_open_outcomes()`.
2. Group OPEN rows by ticker; window = min(`entry_analysis_date`) → today per ticker.
3. **Price source preference** (cheap-on-API mandate):
   a. `mosee_price_history` (when PLAN-cheaper-universe-data Phase 3 has landed) — **only if** it carries a dividend/split-adjusted close (`adj_close`) covering the full window. Raw unadjusted closes are NOT usable for return computation: a 2:1 split would fabricate a −50% "drawdown" and a false STOP_HIT. See Coordination below. Detection at runtime: table exists AND `adj_close` column exists AND no gaps > 7 trading days in the window.
   b. Fallback: batched `yf.download(chunk, start=min_entry, auto_adjust=True)` in ~50-ticker chunks **through the rate limiter**; tickers silently missing from a batch response fall back to single-ticker rate-limited fetches; still-empty → `mark_outcome_blocked(reason='no_price_data')`. Never fabricate.
4. FX: one daily-history fetch per distinct trading currency (`<CCY>USD=X` pairs, via the existing rate-limiter FX path extended to history) + `EURUSD=X`; build daily native→EUR cross series; 7-day ffill cap (D3).
5. Benchmark: one `ACWI` adjusted-history fetch + the already-fetched EURUSD series.
6. Per row: if entry FX is NULL, attempt `backfill_entry_fx` from the FX history at `entry_analysis_date` (this is a historical lookup, not fabrication); still unresolvable → blocked `missing_entry_fx`. Build EUR return series (D2), apply first-touch logic (D4) → `label_outcome` or `mark_outcome_progress`; any gap/failure → `mark_outcome_blocked` with a specific reason.
7. Summary print: rows marked / labeled by status / blocked by reason; **non-zero exit if blocked-rate > 20%** (silent-failure lesson from review finding I7).

**API cost estimate (monthly, steady state ~1,000-1,500 distinct OPEN tickers)**: ~21-30 batched price requests + fallback singles (expect < 50) + ~8-12 FX history pairs + 1 benchmark ≈ **35-90 requests/month**, versus ~6,200+ for an analysis run — negligible. Worst case (batching unavailable): ~1,050 single fetches, still bounded by the rate limiter. As with PLAN-cheaper-universe-data, batch-vs-throttle economics are measured, not promised.

### 4. Dependents

| Caller | File | Impact |
|---|---|---|
| Weekly/monthly analysis runner | `scripts/run_weekly_analysis.py` | Gains enrollment hook + universe hash in scope. Analysis loop behavior otherwise unchanged. |
| On-demand runner | `scripts/run_on_demand.py` | **Deliberately no enrollment** this pass: on-demand re-analyses are user-triggered peeks, not scheduled signal emissions; enrolling them would bias entry timing toward tickers Patrick clicks. Revisit later (OQ5). |
| Web run readers | `web/src/lib/db.ts` `getLatestRun`/`getActiveRun`/`createPendingRun` | `scope` added to type + SELECT/RETURNING lists (additive; column exists in prod). |
| Web outcome readers | new `getVerdictOutcomes`/`getOutcomeCohortSummary` | New; no existing pages consume them yet — types document the schema per the dual-stack rule. |
| `clear_all_data()` | `scripts/run_weekly_analysis.py:189-202` | Untouched — and by design (SET NULL FKs) it cannot delete outcome rows. `mosee_verdict_outcomes` is added to the "never DELETE" sacred-history set alongside `mosee_financial_history`. |
| PLAN-cheaper-universe-data Phase 3 | `plans/PLAN-cheaper-universe-data.md` | Coordination (below), no collision: this plan creates no price table. |

### 5. Coordination with PLAN-cheaper-universe-data Phase 3

Phase 3's `mosee_price_history` spec is `(ticker, date, close, currency, source, fetched_at)` — **unadjusted** closes, correct for its own purpose (current-price/52wk/average-price inputs) but unusable for total-return labeling (splits + dividends). Request to fold into Phase 3's design when it runs through `jimmy schema`: add a nullable `adj_close NUMERIC` column (additive, populated free from the same `yf.download` responses when `auto_adjust=False` + `Adj Close` column, or via a second adjusted download). Until that lands, this plan's marking job runs entirely on its own batched yfinance path (step 3b) — the preference in step 3a activates automatically once the column exists. Neither plan blocks the other.

### 6. Rollout Order (each step independently safe)

1. **`MOSEE/db_client.py`** — DDL in `init_database()` + the six client methods. Deploys with the repo; table materializes on the next run (or a one-off `python -c "from MOSEE.db_client import init_database; init_database()"`). Deployed web app is unaffected (it doesn't know the table exists).
2. **`scripts/run_weekly_analysis.py`** — enrollment hook + universe scope. Safe once (1) exists in the same commit (init runs first in `main()`).
3. **`scripts/mark_verdict_outcomes.py` + workflow** — can ship in the same PR; a marking run against zero rows is a no-op.
4. **`web/src/lib/db.ts`** — types + read helpers + `scope` additions. Safe before OR after (1) thanks to the `42P01` guard; no page consumes the helpers yet.

Reverse-order tolerance: old Python + new web → helpers return `[]`; new Python + old web → web simply doesn't read the new table. No breaking window in either direction.

### 7. Migration / Idempotency

- `CREATE TABLE IF NOT EXISTS` + `CREATE INDEX IF NOT EXISTS`, appended to `init_database()` — identical to the `mosee_financial_history` precedent. No `DO $$` blocks needed (no constraint rewrites), no ALTERs of existing tables, nothing destructive anywhere in this plan.
- Enrollment idempotence: `ON CONFLICT (ticker, entry_analysis_date) DO NOTHING` — re-running a crashed analysis on the same day cannot double-enroll.
- Labeling idempotence: `label_outcome` guarded `WHERE status='OPEN'`; marking re-runs cannot re-label or flip terminal rows.

### 8. Risk

| Risk | Assessment |
|---|---|
| Data loss | None — purely additive; no existing table touched except two JSONB keys inside `runs.scope` (merge semantics) and additive TS SELECT columns. |
| Analysis-loop breakage | Enrollment wrapped in the same never-crash try/except pattern as `save_analysis_result`; worst case is a missed enrollment, printed loudly. |
| Fabricated labels | The designed failure mode everywhere is OPEN + `mark_blocked_reason` — missing FX, missing prices, empty batches, ambiguous delistings all block, never guess. |
| Row-volume blowup | D1 bounds it: ~1,035 initial + O(verdict-change rate) ≈ 100-300/month. Years-scale total in the low tens of thousands — trivial for Postgres. |
| Rollback | Steps 2-4 revert by reverting code (table simply stops growing). The table itself is inert data; if ever abandoned, dropping it is a future explicit-Patrick-approval decision, not part of this plan. |

### 9. Verification Criteria (for the implementation pass)

1. **Dual-stack parity check (db-engineer gate)**: column list in the Python DDL == fields in `VerdictOutcome` type == columns referenced by both stacks' queries; NUMERIC fields all present in the TS conversion list; status/verdict unions match the CHECKs exactly (TS verdict union must exclude `INSUFFICIENT DATA`).
2. `init_database()` runs twice consecutively without error (idempotence).
3. Enrollment: debug run (`MOSEE_DEBUG=1`, 5 tickers) → 5 rows with correct native/EUR/USD entry prices (spot-check one GBp ticker: native in GBP major units; one JPY ticker: EUR price ≈ USD price × EURUSD⁻¹); re-run same day → 0 new rows; verdict-unchanged next-day run → 0 new rows; forced verdict change → exactly 1 new row; `INSUFFICIENT DATA` → 0 rows.
4. Marking: synthetic fixture rows (known entry dates against real tickers with known splits/dividends in-window) → PT_HIT/STOP_HIT/EXPIRED labels match hand-computed EUR total returns; a ticker with an in-window split shows NO spurious STOP_HIT; blocked-FX currency row stays OPEN with `missing_fx:<CCY>`.
5. `runs.scope.universe.sha256` present after a run and changes iff the CSV changes.
6. Request-count log from a full marking run ≤ 100 (steady state) recorded in STATUS.md.
7. Standard gates: `python -m pytest tests/`, `tsc`/Next build green; labeled rows immune to marking re-runs.

### 10. Open Questions for Patrick

1. **Stop barrier default −50%?** (LdP: choosing the stop is itself a policy decision.) Alternatives: −40% (tighter, more STOP labels sooner) or no stop (pure 2x-vs-expiry, loses the loss-containment signal). Column is per-row either way.
2. **Verdict-oscillation damper**: if a ticker flips HOLD↔WATCHLIST monthly, D1 enrolls a row per flip. Accept (it IS a signal change), or add a rule like "no re-enrollment within 90 days unless the verdict crosses the buy/sell midline"? Recommendation: accept for v1; measure churn after 3 months.
3. **EUR confirmed as the accounting currency for barriers?** (D3 — includes FX drift in the outcome, matching your real P&L. Native-currency barriers would isolate stock-picking from FX but misstate your lived return.) Recommendation: EUR.
4. **Benchmark `ACWI` acceptable?** (vs. e.g. an EUR-denominated UCITS ACWI ticker like IUSQ.DE — same index, EUR quote, slightly shorter yfinance history.) Recommendation: ACWI + EUR conversion.
5. **Should on-demand re-analyses ever enroll?** Excluded in v1 (selection-bias concern, Dependents table). Confirm.
6. **Phase 3 coordination**: approve adding `adj_close` to the future `mosee_price_history` spec (Section 5)?
7. **DELISTED/ACQUIRED resolution** stays manual-with-loud-review-list (D8) until a tombstone system (review recommendation #10) exists — acceptable?
