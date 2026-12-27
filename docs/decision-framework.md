# MOSEE Decision Framework

## Core Philosophy

MOSEE's decision framework is built on a fundamental truth:

> **Quality affects what fair value IS. Margin of Safety determines WHETHER to buy.**
> 
> No matter how good the company is, you must still demand a margin of safety.

## The Decision Matrix

```mermaid
quadrantChart
    title Investment Decision Matrix
    x-axis No Margin of Safety --> Has Margin of Safety
    y-axis Low Quality --> High Quality
    quadrant-1 STRONG BUY - Ideal
    quadrant-2 WATCHLIST - Wait for Price
    quadrant-3 AVOID - Poor Risk/Reward
    quadrant-4 BUY WITH CAUTION - Value Trap Risk
```

### Expanded Decision Matrix

|  | **Has MoS** | **No MoS** |
|---|-------------|------------|
| **High Quality (70+)** | **STRONG BUY** | **WATCHLIST** |
| | Buffett's ideal: wonderful company at wonderful price | Great company, but wait for better price |
| **Medium Quality (50-70)** | **BUY** | **HOLD** |
| | Good value, acceptable quality | Fair value, no action |
| **Low Quality (<50)** | **ACCUMULATE (Caution)** | **AVOID** |
| | Graham's "cigar butts" - risky | Poor quality AND expensive |

## Verdict Categories

### STRONG BUY
- Quality Score: 70+
- Margin of Safety: < 0.5 (price 50%+ below conservative value)
- **Action:** Full position, high conviction

### BUY
- Quality Score: 50+
- Margin of Safety: 0.5-0.7
- **Action:** Build position

### ACCUMULATE
- Quality Score: Any
- Margin of Safety: 0.7-1.0
- **Action:** Small position, add on weakness

### WATCHLIST
- Quality Score: 70+ (high quality)
- Margin of Safety: > 1.0 (no safety)
- **Action:** Monitor, set price alerts, wait for opportunity

### HOLD
- Not a buy, and no reason to sell: the company makes money and the price is up to 1.5 times the middle value
- **Action:** No action if owned, don't buy

### REDUCE
- Quality Score: 65+, price over 1.5 times the middle value (`SELL_OVER_MIDDLE`)
- Or any company that fails a debt or cash check outright, priced above its middle value
- Or any other company with losses, priced above its cautious value
- **Action:** Trim position if overweight

### SELL
- Quality Score: under 65, price over 1.5 times the middle value
- Or under 65 with losses, priced over 1.5 times its cautious value
- **Action:** Exit position

### AVOID
- Quality Score: < 50
- Margin of Safety: > 1.0
- **Action:** Do not invest

## The Decision Flow

```mermaid
flowchart TB
    START[Stock Analysis] --> QUALITY{Quality Score?}
    
    QUALITY -->|70+| HIGH_Q[High Quality]
    QUALITY -->|50-70| MED_Q[Medium Quality]
    QUALITY -->|<50| LOW_Q[Low Quality]
    
    HIGH_Q --> MOS_H{Has MoS?}
    MED_Q --> MOS_M{Has MoS?}
    LOW_Q --> MOS_L{Has MoS?}
    
    MOS_H -->|Yes - Deep| STRONG_BUY[STRONG BUY]
    MOS_H -->|Yes - Adequate| BUY1[BUY]
    MOS_H -->|No| WATCHLIST[WATCHLIST]
    
    MOS_M -->|Yes| BUY2[BUY]
    MOS_M -->|No| HOLD[HOLD]
    
    MOS_L -->|Yes| ACCUMULATE[ACCUMULATE - Caution]
    MOS_L -->|No| AVOID[AVOID]
    
    STRONG_BUY --> ACTION1[Full Position]
    BUY1 --> ACTION2[Build Position]
    BUY2 --> ACTION2
    WATCHLIST --> ACTION3[Set Price Alert]
    HOLD --> ACTION4[No Action]
    ACCUMULATE --> ACTION5[Small Position]
    AVOID --> ACTION6[Do Not Buy]
```

## Margin of Safety Thresholds

| MoS Ratio | Interpretation | Required Quality |
|-----------|----------------|------------------|
| < 0.5 | Exceptional value | Any |
| 0.5-0.7 | Good value | 50+ |
| 0.7-1.0 | Fair value with some buffer | 60+ |
| 1.0-1.2 | Full value, no safety | Watchlist only |
| > 1.2 | Above the cautious value | Hold. A sale depends on the middle value, losses or a failed debt or cash check |

## The Google Example

Let's apply this to a company like Google:

```
GOOGLE (GOOGL) Analysis
========================

Quality Assessment:
- ROE: 25% → Excellent
- ROIC: 22% → Excellent  
- Moat: Strong (network effects, data)
- Growth: 15%+ revenue CAGR
- Quality Score: 85/100 (Grade: A)

Valuation Range:
- Conservative: $140
- Base: $175
- Optimistic: $210

Current Price: $175

Margin of Safety Check:
- MoS Ratio: $175 / $140 = 1.25
- Buy Below: lower of $175 × 0.5 = $87.50 and $140 × 1.5 = $210, so $87.50
- At or below the buy price: NO

VERDICT: HOLD
- Excellent business (Quality: A)
- But NO margin of safety: 125% of the cautious value
- Wait for $87.50 or less to buy

ACTION ITEMS:
1. No action needed if already owned
2. Set price alert at $87.50
3. Monitor quarterly for any quality deterioration
```

## Multi-Lens Perspective

Before reaching a final verdict, MOSEE considers how different investment philosophers would view the stock:

```
MULTI-LENS ANALYSIS: GOOGL @ $175
==================================

Graham (Value/Safety):
  Score: 45/100 (D)
  Verdict: EXPENSIVE
  "P/E of 28 exceeds Graham's 15x limit. No margin of safety."

Buffett (Quality):
  Score: 88/100 (A)
  Verdict: WONDERFUL BUSINESS
  "ROE 25%, ROIC 22%, strong moat. This is a quality company."

Lynch (GARP):
  Score: 75/100 (B)
  Verdict: FAIRLY PRICED
  "PEG of 1.1 is reasonable for this growth rate."

Fisher (Growth):
  Score: 82/100 (A)
  Verdict: EXCELLENT GROWTH
  "18% sales CAGR with expanding margins. Fisher would approve."

SYNTHESIS:
High quality company that Graham would avoid on price,
but Buffett, Lynch, and Fisher would appreciate on quality.
Verdict: WATCHLIST until price provides margin of safety.
```

## Action Items by Verdict

### STRONG BUY Actions
- [ ] Consider initiating full position
- [ ] Review position sizing relative to portfolio
- [ ] Set trailing stop if desired

### BUY Actions
- [ ] Consider building position in tranches
- [ ] Review entry points for additional buys
- [ ] Monitor for continued value

### WATCHLIST Actions
- [ ] Add to watchlist
- [ ] Set price alert at buy-below price
- [ ] Monitor quarterly results
- [ ] Reassess if price drops significantly

### HOLD Actions
- [ ] No action needed if owned
- [ ] Do not add at current prices
- [ ] Review at next earnings

### AVOID Actions
- [ ] Do not invest
- [ ] Remove from consideration
- [ ] Reallocate research time elsewhere

## Summary

1. **Quality determines the ceiling** - Higher quality = higher fair value
2. **MoS determines the entry** - Must buy below conservative value
3. **Never compromise on MoS** - Even for the best companies
4. **Multi-lens view** - Consider all perspectives before deciding
5. **Actionable output** - Clear verdicts with specific actions

---

## Quality Capitulation (price–fundamentals divergence screen)

A **screen**, not a verdict. It never enters `_determine_verdict`, never moves a
verdict, score, valuation range or confidence level, and has never been validated
against a realised outcome. It produces candidates for investigation.

### What it looks for
Businesses whose share price has fallen much further than their **through-cycle
earning power**. "Profitable" here does not mean profitable this year: a company
earning €200m against €2bn of normal earning power at a €12bn market cap is
trading at 6× normal earnings, not the 60× its trailing P/E reports. Currently
loss-making companies are deliberately in scope — the Doubler preset cannot see
them at all, because `implied_annual_return` is built on projected earnings.

### The score is out of 90, not 100
| Leg | Points |
|---|---|
| Business quality (price-free, scored over evidenced dimensions only) | 25 |
| Valuation on normalised earning power | 18 |
| Price capitulation | 12 |
| Fundamental resilience (incl. the Earnings Recovery Gap) | 15 |
| Balance-sheet safety | 20 |
| *Temporary vs permanent impairment* | *10 — reserved, never scored by machine* |

The reserved ten points are the judgement the whole strategy consists of.
Fabricating them from margin slopes would manufacture exactly the thing the edge
is made of, so `qc_total` stays NULL until **a person answers it** — which means
the "above 80 warrants serious investigation" band is unreachable without the
investigation having happened.

#### Earning the last ten points
Three questions, answered in writing, on the stock page's **Capitulation** tab or
via `python scripts/record_qc_assessment.py TICKER`:

1. *The shares collapsed because…* (name it in one sentence, or you are not ready)
2. *Is that problem temporary or permanent — and what is your evidence?*
3. *How do I lose 50% permanently from here?*

Plus a judgement (**Temporary / Can't tell yet / Permanent**) and a conviction
(High / Medium / Low). Points: temporary 10 / 7.5 / 5 by conviction; uncertain
4 / 3 / 2 — "I don't know yet" is honest and should not pay like a reasoned case;
**permanent scores zero and rejects the candidate**, because concluding the
earning power is gone outranks any mechanical leg.

Answers under 40 characters are refused. The validation is not bureaucracy: it is
the mechanism that stops a 100-point score being typed rather than earned.

**Assessments expire.** After 12 months, or sooner if the drawdown moves more than
15 points, `qc_total` returns to NULL until it is rewritten — a thesis formed at
−55% is not a thesis about the same company at −80%, and a judgement written two
years ago about a situation that has since moved is a memory, not evidence.
Assessments are stored per ticker with their full history, so they survive
re-analysis: this week's run never erases last month's thinking.

### Three properties worth knowing
- **Solvency multiplies, it does not add.** The additive total is multiplied by a
  `survival_factor` in [0,1] that falls to zero on any hard exclusion. Business
  quality cannot outvote a balance sheet: if the company recapitalises, the
  quality accrues to whoever bought the rescue paper.
- **The screen sorts on `qc_low`**, the conservative end of the normalisation
  interval — the right ranking for an owner who never sells is by the branch you
  cannot exit from.
- **Deeper is not better.** The drawdown band is a plateau (rising to 50%, flat to
  70%, decaying to zero by 85%). Past roughly 75%, a market containing analysts,
  creditors and a board has spent months failing to find a buyer, and the prior
  that they collectively know something shifts hard.

### What it refuses
`insufficient_data` is a deliberate answer, not a low score. The screen refuses
when the debt row is missing (leverage unknown is not leverage safe), when fewer
than 6 years of EBIT are available, when a recent slump dominates the window
(`years >= 2 × depressed_years + 3`), when the estimators disagree by more than
60%, or when less than 60 of the 90 points are assessable.

**Practical limit:** without an FMP key, non-US companies get roughly 4–5 years of
statement history (measured, not assumed: SEC EDGAR's 20-year depth is US-only).
Most European names are therefore refused rather than scored. That is the honest
outcome, not a bug — but it means the screen is, in practice, largely US-only
today.
