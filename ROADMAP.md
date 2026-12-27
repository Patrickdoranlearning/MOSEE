# MOSEE Roadmap

Managed via `jimmy roadmap` commands (`show` / `add` / `plan` / `sync` / `release` / `status`). Items link to plans in `plans/` and optionally to GitHub Issues.

**Status values**: `planned` · `in-progress` · `done` · `blocked` | **Priority**: P0 (critical) → P3 (nice-to-have)

## Current Milestone — (set via `jimmy roadmap add`)

| Item | Status | Plan | Issues | Priority |
|------|--------|------|--------|----------|
| **Bagger program — Phase 0 mechanical fixes** (A+ bug, NII, growth sign-flip, F7 limiter, circuit breaker, Doubler quality floor, failure ledger, on-demand warehouse) | done (2026-07-21 — verifier GREEN, quant APPROVED w/ condition applied) | `reports/UNIVERSE-BAGGER-REVIEW-2026-07-21.md` §Phase 0 | — | P0 |
| **Bagger program — universe coverage** (full-market mode, cap taxonomy, sharded+resumable runs, tombstones, FX whitelist) | in-progress — daily rolling refresh built 2026-12-21, universe now 8,392 (replaces the plan's chained jobs); needs the Neon upgrade and Vercel env vars | `plans/PLAN-universe-coverage.md` | — | P0 |
| **Bagger program — prospective validation** (`mosee_verdict_outcomes` triple-barrier +100%/5yr, marking job, universe snapshots) | done (2026-07-21 — implemented dual-stack, db-engineer PARITY PASS; first cohort enrolls next analysis run) | `plans/PLAN-verdict-outcomes.md` | — | P1 |
| **Bagger program — methodology overhaul** (missing-data honesty, quality/cheapness split, durability + holder track) | planned — **Ready** (Karen cycle 2; Phases 2/3/4.1 gated on Patrick OQ5/OQ2/OQ3) | `plans/PLAN-bagger-methodology.md` | — | P0 |
| **FAF, the scuttlebutt button** (AI research with checked quotes, never feeds a rating) | done (2026-12-27) | `STATUS.md` handoff 2026-12-27 | — | P1 |
| **Bagger program — qualitative moat lens** (AI-read filings vs moat taxonomy, gate-only, UNVALIDATED until outcomes data) | planned — stub, gated on methodology Phases 2-3 + outcomes table + Gemini spend | `plans/PLAN-qualitative-moat.md` | — | P2 |
| **Quality Capitulation screen** (price–fundamentals divergence: normalised earning power, drawdown, earnings recovery gap, 90-pt mechanical score + reserved narrative leg) | planned — **Ready** (Karen cycles 1-2 + EV-sum confirmation pass; Phase 0 council consult and OQ1 gate Phase 2, OQ4 gates European coverage) | `plans/PLAN-quality-capitulation.md` | — | P1 |
| Cheaper universe data acquisition (F7, EDGAR bulk, price warehouse) | ready — Phase 1a folded into Phase 0 fix batch | `plans/PLAN-cheaper-universe-data.md` | — | P1 |
| **SECURITY D1: rotate leaked freecurrencyapi key + revoke 2 GitHub PATs** | **blocked on Patrick** (accounts access) | — | — | **P0** |
| Land in-flight cron + deep-dive work | done (2026-06-11, `4fe67fd`) | — | — | P1 |
| Configure Vercel env vars for deep-dive (GITHUB_REPO, GITHUB_DISPATCH_TOKEN, CRON_SECRET) | planned | — | — | P1 |
| Re-Analyse on the live site (Vercel project `mosee-analysis`) | done (2026-12-22, `596f4e1`, `b1816a6`) | — | — | P1 |
| MOSEE as a phone app (PWA), and production fixes | done (2026-12-27, `8d5f075`, `df41dc8`) | `plans/completed/MINI-mobile-app.md` | — | P1 |
| Limit password attempts on sign-in | done (2026-12-27, `3a07a81`) | `plans/completed/MINI-my-money.md` | — | P1 |
| My Money: stocks, savings, income and spending on one page | done (2026-12-27, `3a07a81`) | `plans/completed/MINI-my-money.md` | — | P1 |
| Upload shares as a CSV from any broker | done (2026-12-27, `d1200a3`) | `plans/completed/MINI-csv-upload.md` | — | P1 |
| Run a first analysis from the live site for stocks with no saved rating | planned | — | — | P2 |
| Find out why the full refresh rates no stock BUY | planned | — | — | P1 |
| World-class MOSEE remediation (deep-dive findings: security P0s, methodology, data, validation, UX) | planned — **blocked on Patrick decisions D1–D4** | `plans/PLAN-world-class-mosee.md` | — | P0 |
| Wealth education layer (books/gurus registry, Skills page, honest cure scores, debt-payoff UI) | done (2026-06-12, `0267b6f`) | `plans/completed/PLAN-wealth-education.md` | — | P1 |

## Backlog

| Item | Priority | Notes |
|------|----------|-------|
| Python test suite (`tests/`) | P1 | Verifier currently falls back to compileall — pytest coverage for scoring/valuation would harden the quant gate |
| Clear web lint debt (30 errors) | P2 | 10× SortHeader-in-render in StockLookup.tsx + login/signup/search components + 1 accepted set-state-in-effect in CommandPalette.tsx:81 (consistent with file's 2 pre-existing) — build unaffected |
