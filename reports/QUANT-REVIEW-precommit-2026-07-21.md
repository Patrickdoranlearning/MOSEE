# Quant-Reviewer Pre-Commit Verdict — 2026-07-21

Reviewed by the quant-reviewer gate (spawned from the planning session for
`plans/PLAN-cheaper-universe-data.md`) against the working-tree diff as of
mid-session (5 files: `fundamental_data.py`, `rate_limiter.py`,
`composite_score.py`, `market_data.py`, `run_weekly_analysis.py`).
The tree has since grown (`run_on_demand.py`, `screen_stocks.py`, `ROADMAP.md`) —
those later changes are NOT covered by this verdict.

## Verdict: APPROVED (all reviewed changes) — no blockers

### Key findings

1. **`composite_score.py` A+ → STRONG BUY is a BUG FIX, not a methodology change.**
   The old `if grade == "A"` chain had no A+ branch, so grade-A+ (score ≥ 90)
   companies fell through every elif to the final else: **"AVOID - Poor
   performance across most criteria."** It completes the protected
   FIXED-REGISTRY fix "One quality-grade scale, not three."
   - Verdict column and web display are unaffected (web keys off `verdict`,
     and `.recommendation` is not rendered anywhere in web/src today).
   - Already-stored A+ rows carry the wrong "AVOID…" string inside
     `quality_breakdown` JSON and self-correct on next re-analysis.
   - Suggested commit-message line: *"A+ grades previously fell through to the
     'AVOID' recommendation string; stored A+ rows self-correct on next
     analysis run; verdict column and web display unaffected."*

2. **`fundamental_data.py` bank interest-expense fix: honest degradation
   verified.** Bank with no true interest-expense row → zero Series →
   `calculate_interest_coverage` guard returns None → Buffett coverage points
   skipped, no crash, no fabrication.

3. **`fundamental_data.py` loss-maker growth guard: 0.0-vs-None choice
   verified as correct.** Unguarded numeric comparisons exist in
   `valuation_range.py:706/716/735` and `indicators.py`; None would raise
   TypeError. Deepening losses no longer sign-flip into fake +15% growth;
   positive-FCF loss-makers now get a flat DCF instead of an inflated one —
   strictly lower, never optimistic.

### Minor follow-ups (non-blocking, cosmetic)

- `rate_limiter.py:151-153`: comment "every call precedes exactly one network
  round-trip" is not exact for `get_financial_statements` — one wait covers up
  to 3 statement fetches and its internal retries don't re-wait, so the fetch
  counter **undercounts** there. Observability-only; fix comment or move the
  count if exactness ever matters.
- `analysis_runner.py:524-526`: stale comment — `interest_expense_latest` is
  0 (not None) when absent via `_get_row_safe`'s zero-Series default; behavior
  correct either way.

### Context from the planning session (for whoever commits)

- Plan `plans/PLAN-cheaper-universe-data.md` is **Ready (Karen-approved)**,
  Revision 2, with all 4 open questions answered 2026-07-21:
  staleness = 90-day window (Phase 1b unblocked); budget = $0 now, one-time
  ~$149 FMP Ultimate seed pre-approved for a few weeks out (Phase 4);
  FMP_API_KEY status unconfirmed (check repo secrets before the seed).
- FMP pricing correction is recorded in the plan: Starter is US-only
  post-restructure; international needs Ultimate ~$149/mo.
