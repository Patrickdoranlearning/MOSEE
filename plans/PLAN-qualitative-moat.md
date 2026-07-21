# PLAN: Qualitative Moat Lens (AI) — STUB / FOLLOW-UP
**Status**: Draft (STUB — split out of `PLAN-bagger-methodology.md` Rev 2 per Karen review; to be fully elaborated when its gates clear)
**Revision**: 1
**Date**: 2026-07-21
**Mode recommendation**: thorough (quant-reviewer + reviewer gates; no schema expected — db-engineer consulted if any DDL emerges)
**Original ask**: Patrick's steer during the bagger-methodology planning: "I do want MOSEE to include quality but I honestly don't think quality is in the numbers for most companies anymore. A moat can be seen by scuttlebutt?"

## GATED ON (do not start until ALL are true)
1. `PLAN-bagger-methodology.md` **Phase 2** shipped (price-free `business_quality` + durability machinery exist — the corroboration join targets them).
2. `PLAN-bagger-methodology.md` **Phase 3** shipped (durability classification + holder track exist — the lens's only meaningful verdict effects operate on them).
3. `PLAN-verdict-outcomes.md` outcomes table exists (the lens ships labeled UNVALIDATED; the outcomes table is the only path to ever validating or weighting it).
4. Patrick approves Gemini spend for ~≤50 tickers/month (question moved here from the parent plan's OQ6).

## Goal
An LLM-based qualitative moat assessment as a **separate, gate-only, explicitly-UNVALIDATED lens**: structured per-moat-type evidence read from 10-K filings, corroborated (or not) by the price-free quantitative quality machinery — never a source of BUYs, never a silent input to scores or valuations.

## Existing capability (context-scout findings, 2026-07-21 — re-verify at elaboration time)
- `MOSEE/ai_analysis/report_analyzer.py`: Gemini `gemini-2.5-flash` (`GEMINI_API_KEY`), JSON output, scores 8 dimensions including "Competitive Moat" (20% of `composite_ai_score`).
- `MOSEE/ai_analysis/edgar_fetcher.py` (edgartools): fetches 10-K Items 1/1A/7/7A, cached in `mosee_sec_filings` (table exists).
- RAG knowledge base: ChromaDB over Berkshire letters + investment-book principles.
- Storage: `mosee_ai_analyses` (JSONB `dimensions`, `competitive_advantages`, `composite_ai_score`, `model_used`) — likely no DDL needed.
- Trigger: per-ticker on-demand (authed web route) / CLI `scripts/run_ai_analysis.py --from-db --verdict`.
- **Gaps**: no structured per-moat-type taxonomy; no evidence citations to filing item + fiscal year; no numeric corroboration join; no batch integration; no spend controls.

## Task skeleton (former Phase 5 of the parent plan — to be elaborated into full phases)
| Task | Files | Agent | Notes |
|------|-------|-------|-------|
| M1 Structured moat schema in prompt + output: per-moat-type scores (network effects, switching costs, brand/intangibles, cost advantage, efficient scale, pricing power), each with evidence quotes **cited to filing item + fiscal year**, strength 0-100, model confidence; Fisher's 15 points as secondary checklist. Rides in existing `dimensions` JSONB — no DDL (db-engineer confirms) | `MOSEE/ai_analysis/prompts.py`, `report_analyzer.py`, `web/src/types/mosee.ts:365-385`, `AnnualReportAnalysis.tsx` | feature-builder | Anti-fabrication: verbatim quotes required; post-parse check that quoted strings appear in cached filing text — unverifiable quotes flagged `unverified` |
| M2 Numeric corroboration ("numbers confirm"): join moat claims against business_quality/durability outputs — a claimed moat with NO support in ROIC persistence or margin stability gets `corroboration: 'unconfirmed'`, influence zeroed; corroborated moats get `'confirmed'`. Deterministic post-processing, not model judgment | `MOSEE/ai_analysis/report_analyzer.py` (post-processing), read-side join | feature-builder | Munger/LdP constraint: numbers remain the confirmation layer |
| M3 Gate-only influence: the lens NEVER feeds `business_quality_score`, valuation, or MoS. ONLY effects: (a) confirmed moat may upgrade durability UNKNOWN → DURABLE-candidate (unlocking holder-track protection for held names); (b) may upgrade HOLD → WATCHLIST (attention flag); (c) may ADD a deterioration flag (10-K documents moat erosion) — accelerates sell-review, never manufactures a BUY. Disclosed as an explicitly-labeled gate: "AI moat lens (UNVALIDATED)" | `MOSEE/mosee_intelligence.py` (optional param, gates), `MOSEE/analysis_runner.py` (reads stored AI analysis when present — never fetches inline in the weekly loop) | feature-builder | Zero/small weight by design; weight revisited only when the outcomes table can test predictive value |
| M4 Batch scope + cost control: runs only for doubler-screen survivors + held tickers (≤ ~50/month) via `run_ai_analysis.py --from-db` extension; durable spend guard (max tickers per invocation, skip if analyzed < 90 days) | `scripts/run_ai_analysis.py`, optional workflow step | feature-builder | Never per-ticker weekly across 7k. `mosee_sec_filings` cache limits EDGAR refetch |

## Verification (skeleton)
- Prompt/schema round-trips on 3 known tickers (wide-moat AAPL-class, no-moat commodity, one financial — expect coherent "sector not modeled" behavior).
- Fabricated-quote check demonstrably catches a seeded fake.
- Gate-only proof: with the AI row removed, nothing changes except the three enumerated effects (disable test).
- Before/after on the parent plan's frozen sample with AI disabled vs enabled — only enumerated effects appear.
- quant-reviewer + reviewer APPROVED; db-engineer if any DDL emerges.

## Risks (carried from parent plan)
| Risk | Likelihood | Mitigation |
|------|------------|------------|
| Model fabricates evidence | Medium | Verbatim-quote verification against cached filing text; `unverified` flag |
| Lens silently gains influence over time | Medium | Gate-only enumerated effects + disable test in CI/verification; UNVALIDATED label until outcomes data |
| Gemini spend creep | Low-Med | ≤50 tickers/month scope, per-invocation caps, 90-day skip |
| Non-US / non-EDGAR tickers uncovered | High | Known limit — lens is US-10-K-only at first; disclosed, not worked around |

## Open Questions for Patrick
1. Gemini spend approval for ~≤50 tickers/month (moved from parent plan OQ6).
2. Should held non-US tickers (no 10-K) get a manual-notes moat input path, or stay lens-less until a filing source exists?
