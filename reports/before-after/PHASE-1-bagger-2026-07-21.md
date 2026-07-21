# Before/After — PLAN-bagger-methodology Phase 1 (missing-data honesty)

**Date**: 2026-07-21 · **Engine before**: commit `d52936d` · **Engine after**: Phase 1 working tree (tasks 1.1–1.8)
**Sample**: the FROZEN 12 recorded in STATUS.md · **Raw data**: `PHASE-1-bagger-2026-07-21-BEFORE.json` / `-AFTER.json` (same-day live runs, no DB)

## Result table

| Ticker | Verdict before → after | Quality b→a | MoS b→a | Confidence b→a | Flip? |
|---|---|---|---|---|---|
| AAPL (control) | SELL → SELL | 36.0 → 36.0 | 6.603 → 6.603 | 80.9 → 80.9 | no |
| MSFT (control) | SELL → SELL | 50.1 → 50.1 | 3.213 → 3.213 | 90.8 → 90.8 | no |
| AZO (neg-equity) | SELL → SELL | 27.1 → **29.0** | 2.392 → 2.392 | 73.4 → 73.4 | no |
| JPM (bank) | **SELL → WATCHLIST** | 26.6 → 26.6 | 2.313 → 2.313 | 94.8 → **82.8** | **YES** |
| USB (bank) | **SELL → WATCHLIST** | 22.5 → 22.5 | 1.662 → 1.662 | 95.0 → **83.0** | **YES** |
| 7203.T (control) | SELL → SELL | 46.6 → 46.6 | 1.688 → 1.688 | 93.8 → 93.8 | no |
| AZN.L (control) | SELL → SELL | 51.4 → 51.4 | 2.136 → 2.136 | 83.7 → 83.7 | no |
| SAP.DE (control) | SELL → SELL | 54.1 → 54.1 | 1.971 → 1.971 | 87.9 → 87.9 | no |
| PRME (biotech, 1-method) | INSUFF. DATA → INSUFF. DATA | 7.1 → 7.1 | 20.451 → 20.451 | 63.2 → 63.2 | no |
| FLO (straddler, LOW conf) | SELL → SELL | 23.2 → 23.2 | 2.045 → 2.045 | 49.2 → 49.2 | no |
| URBN (straddler) | SELL → SELL | 44.4 → 44.4 | 1.881 → 1.881 | 99.8 → 99.8 | no |
| UA (sparse, 1-method) | INSUFF. DATA → INSUFF. DATA | 4.5 → 4.5 | 9.852 → 9.852 | 52.1 → 52.1 | no |

## Flip attribution (every flip explained — jimmy.md rule)

1. **JPM SELL → WATCHLIST** — task 1.6 sector gate (Gate 0b): `Banks - *` industries capped at WATCHLIST with rationale "Sector not modeled". Confidence 94.8 → 82.8 is task 1.2's missing-critical-row penalty finally counting the fabricated balance-sheet zeros (E1). **Predicted exactly** (plan exit criteria).
2. **USB SELL → WATCHLIST** — same mechanism, same prediction. Confidence 95.0 → 83.0.

## Predicted-vs-actual scorecard

| Prediction (plan line ~108) | Actual | Status |
|---|---|---|
| JPM + Banks-Regional → WATCHLIST "sector not modeled" | Both flipped, conf down ~12pts | ✅ exact |
| AZO quality UP via honest ROIC/buyback read, verdict direction uncertain | Quality 27.1→29.0, verdict unchanged SELL | ✅ (delta flagged for quant per plan) |
| Book-only single-method → SELL/"MoS inf" becomes HOLD/WATCHLIST | **Not exercised in sample**: both single-method members (PRME, UA) were already INSUFFICIENT DATA before the change, so the 1.7 cap had nothing directional to cap. Covered instead by unit test `tests/test_verdict_gates.py` (single-method SELL→HOLD, BUY-side→WATCHLIST) | ⚠️ demonstrated by unit test, not by live sample — quant-reviewer to accept or demand a live single-method directional fixture |
| Loss-maker biotech → INSUFFICIENT DATA or WATCHLIST, never BUY-side | INSUFFICIENT DATA (unchanged) | ✅ |
| AAPL/MSFT/7203.T/AZN.L/SAP.DE — NO change (any movement = defect) | All five identical **net of live-price/FX drift** between the two runs (raw price/valuation deltas ≤ cents, quality ≤ 1e-4 float noise, all price-drift-attributable; plus expected additive `verdict_rationale` disclosure keys). Verified field-by-field by quant-reviewer | ✅ |

## Notes for quant-reviewer
- Two builder deviations documented in the build handoff: (a) 1.2's confidence deduction does NOT rewire verdict Gate 1 (which reads *valuation* confidence) — INSUFFICIENT-DATA routing comes via method-coverage (1.7) and valuation-confidence degradation; (b) income-statement criticals (revenue/NI/ebit) coalesce to zero-Series (downward-degrading) rather than None-propagating — missingness still recorded and confidence-penalized; balance-sheet criticals get full None-propagation.
- 34 new unit tests green (`tests/`, run on `.venv-analysis`; includes the 6 added at the quant gate — book-leg no-inflation + non-finite guards).
- JPM/USB *quality* scores unchanged by design — quality decontamination is Phase 2; Phase 1 only stops the confident-verdict fabrication.
