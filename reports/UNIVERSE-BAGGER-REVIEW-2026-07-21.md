# MOSEE Universe-Robustness & Multi-Bagger Review — 2026-07-21

> **ADDENDUM (same day, post-review)**: Patrick clarified his goal after reading this report — he wants **100% per 5 years** (14.87% CAGR, exactly the Doubler screen threshold): "stocks worth 50 cents to the euro," and he now embraces **hold until death** (accepting the committee's Irish-CGT math; no +100% exit rule will be encoded). The §"+100% question" below is therefore resolved in favor of the committee's position; the "expensive fast-grower track" (D-NEW) is **out of scope** — MOSEE stays a value-priced-doubler screen with a durability/holder track. Patrick also directed that quality assessment lean on **scuttlebutt/qualitative moat evidence** ("I don't think quality is in the numbers for most companies anymore"), confirmed by numeric durability — reflected in `plans/PLAN-bagger-methodology.md`.

**Patrick's ask (verbatim)**: "Review MOSEE — I want to make it more robust and to work with all stocks in the universe. I want to be able to find 2-10 baggers; my dream is like Warren to hold until death but I will happily leave my positions at any stage given I'm at least 100% gain."

**Process**: 6 parallel agents — quant-reviewer (universe edge cases), reviewer (pipeline scale), and the investment committee (Buffett, Munger, Fisher, Lopez de Prado), synthesized by Jimmy. Read-only session; no code changed. The A+→AVOID bug claim was independently verified by Jimmy before inclusion.

---

## Headline verdicts

| Question | Answer |
|---|---|
| Safe to run on all 7,048 tickers today? | **NO** (quant-reviewer). Safe-with-caveats only for the profitable, non-financial, supported-currency subset it already runs on. |
| Can the pipeline even reach the universe? | **NO** — blocked twice: config filters cap it at 1,035/7,048 tickers, and full coverage needs ~29h serial vs a 6h GitHub Actions hard cap. |
| Is the methodology pointed at 2-10 baggers? | **NO** — committee unanimous: it is a well-built Graham cheapness/loser-avoidance machine. "A Graham machine with a Fisher ornament" (Fisher). |
| Is the +100% exit rule compatible with the dream? | **NO — 4/4 committee members**: every 10-bagger is a 2-bagger first. LdP's model: ~70% EV haircut. Compromise that dominates: **sell half at +100%**, ride the rest. |

---

## Council synthesis

### Consensus

1. **The "quality" score is ~half cheapness in disguise.** `quality_score` = BALANCED composite ([mosee_intelligence.py:714](../MOSEE/mosee_intelligence.py)), where Graham + Lynch + Greenblatt components (~40-60%) are price-based. Price sits on both sides of the verdict (MoS gate AND quality gate). Found independently by Munger and Buffett.
2. **Price-circularity makes it a falling-knife magnet and a winner-ejector.** Price falls → P/E/PEG/earnings-yield improve → "quality" rises → fair P/E multiple rises (`create_earnings_range` quality_multiple) → MoS improves twice. In reverse: a compounder that doubles is mechanically downgraded toward REDUCE. Munger: "You built the exit machine before you built the entry machine."
3. **Missing/degenerate data scores as GOOD data — the most dangerous defect class** (Munger ranked it #1; quant-reviewer's #1 P0; Fisher confirmed the mechanism):
   - `_get_row_safe` fabricates 0-Series for missing balance-sheet rows ([fundamental_data.py:441-460](../MOSEE/data_retrieval/fundamental_data.py)) → banks/insurers (~15-20% of the universe) get confident verdicts from fabricated zeros; `'Net Interest Income'` (a bank's *revenue*) is in the interest-expense fallback list.
   - Scuttlebutt D/E inversion, mechanism confirmed: equity ≤ 0 → D/E = `inf` ([indicators.py:370](../MOSEE/fundamental_analysis/indicators.py)) → `_safe_float` substitutes default 0 ([scuttlebutt.py:234](../MOSEE/scoring/scuttlebutt.py)) → **negative-equity firms get full 35/35 low-debt points**.
   - Sign-flipped growth: deepening losses (slope<0, avg NI<0) → **positive** growth up to +15% ([fundamental_data.py:880-885](../MOSEE/data_retrieval/fundamental_data.py)).
   - Negative-equity *compounders* (AutoZone/Domino's archetype — exactly Patrick's hold-forever profile) read as junk: ROE forced 0, D/E inf, quality collapses.
4. **Multi-bagger profiles are structurally excluded.** Growth score caps at 20% CAGR ([growth_metrics.py:241](../MOSEE/fundamental_analysis/growth_metrics.py)); consistency metric (CV-based) punishes *accelerating* growth identically to decay; earnings-power gate blocks BUY above ~P/E 29 with no growth term in payback math; stacked growth caps (15% DCF / 6% perpetuity / 40-50x PE) + STRONG_BUY at 0.5× conservative; quality-adjusted book value gets the HIGHEST confidence weight for quality firms — anchoring asset-light compounders to their least meaningful metric. Base rates (LdP): ~2-3% of the universe 10x's per decade; those names are small, high-ROIC, long-runway, and look *expensive* on Graham metrics at purchase.
5. **The right tools are built and sitting on the shelf** (recurring theme):
   - `calculate_roe_history()` (ROE persistence = the moat-o-meter) — never called.
   - GARP/GROWTH presets in `get_style_weights()` — never used; BALANCED hardcoded.
   - `rate_limiter.download_stock_data` — zero callers; raw `yf.download` used instead.
   - Scuttlebutt — explicitly display-only ("Never feeds a verdict/score", [analysis_runner.py:464](../MOSEE/analysis_runner.py)).
6. **No ownership model.** Holdings and candidates walk the same buy-oriented ladder; the system would have said REDUCE on Motorola every week from 1965 (Fisher) and "trim Coca-Cola in 1995" (Buffett). REDUCE fires at mos_ratio > 1.5 on price alone.
7. **Zero validation evidence, and retrospective validation is impossible** (no universe graveyard/listing dates; as-restated fundamentals). Prospective-only. The schema is ~70% there: verdict rows are already keyed `(ticker, analysis_date)` with entry price, verdict, scores. Missing: an outcomes table.
8. **Universe coverage is blocked by configuration and infrastructure** (details in pipeline findings below).

### Disagreements

- **Should MOSEE rate expensive fast-growers at all?** Buffett/Fisher: yes — add a separate quality-gated compounder path ("wonderful at fair," mos ≤ 1.0 vs BASE). Quant-reviewer: this is a legitimate design *choice* needing an explicit council/Patrick decision, not a correctness bug. LdP: don't build tail-prediction *models* with zero labels — but a transparent rules-based screen is fine; let the outcomes table judge it.
- **Selling at +100%**: Munger/LdP near-absolute against. Buffett partially defends Patrick's instinct — for *cigar butts* (businesses failing a durability test), selling at fair value/+100% was his own Partnership practice. His resolution: **two sell disciplines** — cheap-mediocre sells at fair value; wonderful sells only on broken moat or price > optimistic bound. Fisher's operationalization: his three legitimate sell reasons (thesis wrong / business deteriorated / spectacularly better opportunity), encoded as deterioration gates, never price-alone.

---

## Engine robustness findings (quant-reviewer, verified paths)

Severity legend: P0 = wrong number that looks plausible · P1 = coverage/honesty degradation · P2 = drift.

| # | Sev | Where | Finding |
|---|---|---|---|
| E1 | P0 | `fundamental_data.py:441-460, 633-640` | Banks/insurers scored on fabricated zeros; NII used as interest expense; confident BUYs from garbage inputs |
| E2 | P0 | `analysis_runner.py:546`, `valuation_range.py:515` | `'industry_pe': 15` hardcoded for every stock on Earth — systematically mis-ranks whole sectors |
| E3 | P0 | `fundamental_data.py:880-885` | Sign-flipped growth for loss-makers (deepening losses → +15% "growth") |
| E4 | P1 | `market_data.py:158-166` | FX whitelist silently excludes ~525 tickers (7.4%): all of Saudi, Taiwan, Thailand, etc.; no skip ledger |
| E5 | P1 | `run_weekly_analysis.py:98-113, 301-308` | "Full market" = 1,035/7,048 tickers; small/micro caps structurally excluded before analysis runs |
| E6 | P1 | `fundamental_data.py:303-326, 401-419` | Currency-unverified history stitching (warehouse/EDGAR/Yahoo-TS merges) — USD old-years under EUR new-years, double-converted |
| E7 | P1 | `indicators.py:266-268, 370-372` | Negative-equity compounders misread as junk (ROE 0, D/E inf, quality collapse) |
| E8 | P1 | `valuation_range.py:256-273`, `mosee_intelligence.py:493-599` | Single-method valuations still emit directional verdicts (book-only biotech → "SELL, MoS inf%"); INSUFFICIENT DATA will be rare at scale |
| E9 | P1 | `mosee_intelligence.py:540-546` | Earnings-power gate excludes all fast growers above ~P/E 29 regardless of quality — by design, but undisclosed |
| E10 | P2 | `analysis_runner.py:23-38`, web taxonomy | Three inconsistent cap-size vocabularies; 52-wk high/low stored in raw pence vs USD price |
| E11 | P1 | `composite_score.py:678-687` | **Verified by Jimmy**: grade "A+" falls through recommendation mapping to "AVOID - Poor performance across most criteria". Display-level (verdict uses total_score only) but surfaces in `quality_breakdown` on the stock page |

Positives: NaN/None discipline in newer code is genuinely good (engine rarely crashes); range-order enforcement sound; recent FX/minor-unit fixes (7203.T, GBp) verified holding; all FIXED-REGISTRY protected fixes intact.

## Pipeline-scale findings (reviewer)

| # | Sev | Where | Finding |
|---|---|---|---|
| I1 | P0 | `run_weekly_analysis.py:98-113` | Full-market mode never lifts country/cap filters → 1,035 tickers; `extra_large` (758 rows) silently dropped by vocab mismatch |
| I2 | P0 | `.github/workflows/weekly-analysis.yml:42-43` | ~12-18s/ticker × 7,048 ≈ 29h vs 6h hosted-runner hard cap; `timeout-minutes: 1080` is fiction; no sharding (`MOSEE_SKIP`/`MOSEE_LIMIT` exist, unused by workflow) |
| I3 | P0 | `market_data.py:52-56` | First yfinance call bypasses rate limiter → mid-run IP block = zero-backoff death spiral burning all remaining tickers as "No data"; wrapped `download_stock_data` exists with zero callers |
| I4 | P1 | `run_weekly_analysis.py:141`, `db_client.py:580-605` | No resume: `current_index` stored but never read back; killed job restarts from 0 (per-ticker upsert persistence verified good) |
| I5 | P1 | `fundamental_data.py:401-421` | Extended-history chain re-fetches forever for tickers that can never reach 10yr (~6-12h/run at scale); needs "sources exhausted" memo (designed to not regress the protected depth-chain fix) |
| I6 | P1 | universe CSV + `rate_limiter.py:237-241` | Static universe, no delisting/tombstone handling; dead-ticker clusters falsely trigger silent-rate-limit backoff |
| I7 | P1 | `run_weekly_analysis.py:183-184` | Silent-failure blindness: 90% ticker failure still exits green; no failure counts/reasons stored |
| I8 | P2 | `run_weekly_analysis.py:179`, `db_client.py:508-512` | ~0.7-2GB retained results list; connection liveness check misses server-side drops (self-healing but lossy) |
| I9 | P2 | workflow labels | "Weekly" is actually monthly cron; 18h/20h timings inherited from fiction |

Target architecture (reviewer's sketch): Neon-coordinated ticker queue (or `last_analyzed_at` claims) + 5-6 matrix shards or self-re-dispatching ≤5h job chain + tombstones + exhaustion memos → rolling weekly coverage at ~6-8s/ticker steady state.

## Validation gap (Lopez de Prado)

- Add `mosee_verdict_outcomes`: triple-barrier per verdict — **+100% profit-take (Patrick's rule, kept as the labeling policy), an explicit stop (currently undefined — deciding it is itself valuable), 5y expiry**; label ALL verdict cohorts (AVOIDs are the free control group); dividend-adjusted, EUR-converted prices; monthly barrier-marking job.
- Snapshot/hash the universe CSV per run (point-in-time integrity).
- Honest numbers: ~250 independent BUY verdicts and 3-5 years before the first meaningful claim at the 2x barrier; 10x claims permanently anecdotal (base rate too low to power). Until then the dashboard's honest status is: **unvalidated**.
- Do NOT: backtest on the current universe file; tune style weights or the 50/50 confidence split before outcomes exist; build ML tail models on zero labels.

## The +100% question — direct answer to Patrick

Unanimous committee: the full-exit-at-+100% rule and the 10-bagger dream are mutually exclusive — every 10-bagger passes through +100% and keeps going. Quantified (LdP): on a realistic 100-pick distribution, exit-at-2x cuts portfolio EV ~70%; one forfeited 20-bagger pays for ~sixty −30% losers. Irish CGT at 33% makes each realized double compound at 67c/€ (Buffett, Munger independently). The synthesis the committee converged on:

1. **Two-tier sell discipline** (Buffett): businesses that FAIL a durability test (multi-year ROIC/ROE persistence) → your instinct is right, sell at fair value / +100%. Businesses that PASS → hold through overvaluation; sell only on broken moat or price > optimistic bound.
2. **Deterioration-based sell gates** (Fisher): encode his three sell reasons; for owned quality names demote valuation-only signals to "HOLD — don't add"; never REDUCE on price alone.
3. **If the itch is irresistible** (LdP): sell half at +100% — capital returned, remainder rides the tail free (preserves most of the EV).
4. **Let the data argue** (LdP): the outcomes table records what the rule would have cost on your actual picks.

---

## Recommended actions (prioritized)

### Phase 0 — Mechanical fixes, no methodology debate (jimmy fix, ~1 session)
1. A+→AVOID recommendation fallthrough (`composite_score.py:678`) — minutes. [E11]
2. Remove `'Net Interest Income'` from interest-expense fallbacks. [E1 partial]
3. Guard sign-flipped growth: weighted-avg NI ≤ 0 → growth None/0, never positive. [E3]
4. Route `get_stock_data` through `rate_limiter.download_stock_data` + N-consecutive-failures circuit breaker. [I3]
5. Doubler screen: default `quality_score >= 65` + buy-side verdict filter. [Munger]
6. Failure ledger: `failed_count` + top error reasons in the run row; loud summary / non-zero exit above threshold. [I7]
7. **Security D1 (pre-existing, still pending)**: rotate leaked freecurrencyapi key; revoke the two GitHub PATs.

### Phase 1 — Universe coverage infrastructure (jimmy plan → build)
8. Make full-market mode real: lift country/cap filters; unify the cap-size taxonomy (one vocabulary, CSV's scheme). [I1, E5, E10]
9. Sharded + resumable runs: ticker queue / `last_analyzed_at` claims, matrix shards or re-dispatch chain, read-back resume. [I2, I4]
10. Tombstone dead tickers; extended-history "sources exhausted" memo (registry-safe); extend FX whitelist (SAR/TWD/THB/MYR/PLN/QAR/IDR/CLP…) with explicit hyperinflation exclusions + skip ledger in DB. [I5, I6, E4]

### Phase 2 — Validation loop (jimmy schema — dual-stack)
11. `mosee_verdict_outcomes` table + monthly barrier-marking job + universe snapshot hash per run. Label all cohorts. [LdP]

### Phase 3 — Methodology overhaul (jimmy methodology — council consult effectively done; quant-reviewer gate + before/after verdict comparison MANDATORY; these flip verdicts)
12. **Missing-data-as-good-data cluster** (= open audit Phases D/E, council votes now cast): `_get_row_safe` → None-propagation into confidence/INSUFFICIENT DATA; scuttlebutt D/E floor-at-0 for equity ≤ 0; sector-gate financials (or reduced lens set + "sector not modeled" penalty); equity ≤ 0 → alternative quality read (ROIC/owner-earnings) for buyback firms; require ≥2 valuation methods for any directional verdict. [E1, E7, E8, Fisher #1]
13. **Split quality from cheapness**: quality = business economics only (ROIC persistence via un-shelved `calculate_roe_history` extended to ROIC, margin trend/stability, growth durability, dilution); cheapness = price terms, kept separate; kill the quality→fair-value circularity. [Munger, Buffett]
14. **Compounder track**: separate compounder screen (persistent ROIC ≥ 15%, sales CAGR ≥ 10%, stable/rising gross margins, reinvestment runway, cap ceiling, mos ≤ 1.0 vs BASE); uncap growth score above 20%; asymmetric consistency (penalize deceleration, not acceleration); per-share/dilution-adjusted growth; regression CAGR not endpoints. [Buffett, Fisher]
15. **Ownership-aware holder verdicts**: thesis-at-purchase snapshot; deterioration detector (multi-year slopes of scuttlebutt dimensions); Fisher's three sell reasons; price-alone can produce at most "HOLD — don't add" for quality holdings; two-tier sell discipline. [Fisher, Buffett, Munger]
16. **Honesty items**: unify discount rate (4% vs 10% split between `analysis_runner.py:252` and `valuation_range.py:707`) at 9-10% everywhere; per-industry base P/E from the CSV's industry column; scuttlebutt feeds the quality gate; institutional-ownership scoring inverted for discovery (reward low institutional + high insider); currency gates on warehouse/EDGAR merges. [Munger, E2, E6, Fisher]

### Explicit decision for Patrick (the one judgment call the agents can't make)
- **D-NEW**: Should MOSEE rate high-multiple fast growers (compounder track, Phase 3.14), or stay a cheap-compounder screen with that limitation documented? Committee majority says build the track; it changes what the tool fundamentally surfaces. Also: adopt sell-half-at-+100% + two-tier discipline as the encoded exit policy?

---

*Agents: quant-reviewer, reviewer, Buffett, Munger, Fisher, Lopez de Prado. Full agent outputs in session transcript. Nothing committed; no code changed.*
