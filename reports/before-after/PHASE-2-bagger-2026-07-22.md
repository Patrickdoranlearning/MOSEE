# Before/After — PLAN-bagger-methodology Phase 2 (quality/cheapness split)

**Date**: 2026-07-22 · **Engine before**: commit `cbecc12` · **Engine after**: Phase 2 working tree (tasks 2.1–2.6)
**Sample**: the FROZEN 12 (STATUS.md) · **Raw data**: `PHASE-2-bagger-2026-07-22-BEFORE.json` / `-AFTER.json` (same-day live runs, no DB)
**Semantics note**: `quality_score` BEFORE = BALANCED composite (price-contaminated); AFTER = price-free business quality. The delta *is* the phase.

## Result table

| Ticker | Verdict before → after | Quality b→a | MoS b→a | Conf b→a | Flip? |
|---|---|---|---|---|---|
| AAPL | SELL → SELL | 36.0 → **58.5** | 6.626 → 5.438 | 80.9 → 80.9 | no |
| MSFT | **SELL → REDUCE** | 50.1 → **78.6** | 3.177 → 2.959 | 90.8 → 90.8 | **YES** |
| AZO | SELL → SELL | 29.0 → **55.4** | 2.407 → 2.028 | 73.4 → 73.4 | no |
| JPM | WATCHLIST → WATCHLIST | 26.5 → 31.2 | 2.357 → 2.308 | 82.8 → 82.8 | no |
| USB | WATCHLIST → WATCHLIST | 21.7 → 39.1 | 1.681 → 1.613 | 83.0 → 83.0 | no |
| 7203.T | SELL → SELL | 46.6 → 51.2 | 1.714 → 1.521 | 93.8 → 93.8 | no |
| AZN.L | **SELL → REDUCE** | 46.2 → **68.3** | 2.159 → 2.070 | 76.2 → 83.7 | **YES** |
| SAP.DE | SELL → SELL | 49.7 → 64.5 | 1.908 → 1.924 | 80.4 → 87.9 | no |
| PRME | INSUFF. DATA → INSUFF. DATA | 7.1 → 23.1 | 20.921 → 18.532 | 63.2 → 63.2 | no (post-condition) |
| FLO | SELL → SELL | 23.2 → 47.2 | 2.047 → 1.756 | 49.2 → 49.2 | no |
| URBN | SELL → SELL | 44.4 → 61.6 | 1.853 → 1.703 | 99.8 → 99.8 | no |
| UA | INSUFF. DATA → INSUFF. DATA | 4.5 → 33.6 | 9.963 → 8.033 | 52.1 → 52.1 | no (post-condition) |

## Flip attribution (categories per plan: (a) price-quality decontamination, (b) persistence data, (c) growth-measurement change)

1. **MSFT SELL → REDUCE** — (a)+(b): business quality 78.6 (persistence-backed) crosses the ≥65 `is_quality` band, softening the price-only bearish verdict one notch. The intended "stop treating great businesses as junk" behavior.
2. **AZN.L SELL → REDUCE** — same mechanism, quality 68.3 ≥ 65.
3. **PRME/UA (RESOLVED at the quant gate)** — the initial build produced INSUFF. DATA → HOLD for both: the business-quality bonus in `_calculate_confidence` lifted single-method valuation confidence past SPECULATIVE (the empty-input quality floor of 38.65 alone guaranteed passage — INSUFFICIENT DATA was structurally unreachable for single-method tickers). **Quant ruled this a BLOCKER and mandated option (ii)**: the quality bonus now applies only with ≥ MIN_VALUATION_METHODS (hoisted to ONE definition in valuation_range.py). Post-condition re-run: PRME/UA restored to INSUFFICIENT DATA; all ten other tickers byte-identical (verified, quality scores to the decimal). Regression pins: `test_single_method_high_quality_stays_speculative`, `test_two_method_ticker_can_exceed_speculative`.
   **Supersession note**: ALL single-method tickers now read INSUFFICIENT DATA — this deliberately supersedes Phase 1's "book-only single-method → HOLD/WATCHLIST" prediction (Phase 1.7's cap stays as belt-and-braces but is unreachable at n=1). Strictly more honest.

## Non-flip movements (attribution)
- All compounder quality rises (AAPL +22.5, MSFT +28.5, AZO +26.4, SAP.DE +14.8, AZN.L +22.1, URBN +17.2, FLO +24.0) — (a)+(b): price terms removed, persistence added. Directionally exactly the plan's prediction.
- MoS ratios drift down for quality names (AAPL 6.63→5.44 etc.) — higher quality → higher quality_multiple/quality_adj → higher fair value → lower MoS ratio. Expected transmission, formulas unchanged.
- JPM/USB remain WATCHLIST — sector gate (Phase 1) correctly outranks the quality improvement.
- AZN.L/SAP.DE confidence b→a (76.2→83.7 / 80.4→87.9): the BEFORE for these two was a re-run after the trailing-NaN fix (`cbecc12`) at a different hour — extended-history fetch variation, not a Phase 2 effect (AFTER values match the 2026-07-21 baseline exactly).

## Predicted-vs-actual scorecard

| Prediction (plan) | Actual | Status |
|---|---|---|
| AAPL/MSFT business quality HIGH (persistence-backed), verdicts likely unchanged or softer | 58.5 / 78.6; MSFT softened one notch via the quality band | ✅ |
| AZO quality UP further | 29.0 → 55.4 | ✅ |
| Cheap junk loses its price-inflated halo (BUY-side→ACCUMULATE/HOLD) | No BUY-side names exist in the frozen 12 (all were SELL/WATCHLIST pre-phase) — not exercisable on this sample; covered by the decontamination fixture test (business quality 83.5 vs composite 32) | ⚠️ sample-limited, disclosed |
| Large flip count acceptable if attributed; unattributable flips block | 4 flips, all mechanically attributed; 2 flagged as attributable-but-possibly-wrong for quant ruling | ⚠️ pending quant |

## Circularity severance (the plan's hard exit criterion)
`tests/test_business_quality.py::test_price_perturbation_moves_business_quality_by_exactly_zero` — ±30% and extreme perturbation of ALL price-derived fields → business quality delta EXACTLY 0. **The falling-knife/winner-ejector feedback loop is severed** (pre-phase, the composite moved with price).

## Gate record
- **Quant-reviewer: APPROVED WITH CONDITIONS** — all applied: (1) Gate-1 quality-bonus guard (the blocker, see flip 3 above); (2) regression pins; (3) post-fix frozen-12 re-run verified (only PRME/UA moved). Plus minor findings: `has_data` honesty on Margin Power/Capital Stewardship (fixed), missing-D/E wording "debt data unavailable" (fixed), `MIN_VALUATION_METHODS` hoisted to one definition (done). Circularity severance CONFIRMED by code-read of the full input surface, all 24 ranges ordered, growth asymmetry verified correct.
- 55 tests green (16 new this phase); compileall + tsc clean.
- Mixed-semantics window (Karen R3): DB `quality_score` is semantically mixed until a full re-run — cross-ticker surfaces untrusted; **phase not CLOSED until the full universe re-run (or dated waiver) is recorded in STATUS.md**. The re-run needs a DB-connected machine.
