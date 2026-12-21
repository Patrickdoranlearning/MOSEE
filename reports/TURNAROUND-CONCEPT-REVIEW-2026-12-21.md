# Turnaround concept: two independent reviews, 21 Dec 2026

Subject: `plans/HANDOVER-turnaround-screener.md`. Neither reviewer saw the other's answer. The text below is theirs, unedited.
What was decided from it: `plans/DRAFT-one-set-of-definitions.md`.

## Checked afterwards by Claude

- Confirmed in code: "conservative" is an average, can be raised, and drops cash-burning valuations; missing liabilities and missing capital spending become zero; no property rule exists (438 property companies); the book and earnings methods use the latest year.
- Overstated by Astra: `profile.py` replacing INSUFFICIENT DATA with BUY. It feeds only the local report and history files. The website and the saved verdict do not use it.
- Reviewers disagree on "cautious value": Fable wants the lowest method, Astra a weighted average with no upward floor.

---

# Reviewer 1: Fable

# Review: Turnaround screener handover

**Verdict: build changed.** The 0–7 score mostly measures "fallen, and people are noticing", not margin of safety. Fold its three useful ideas into the existing Quality Capitulation (QC) screen and fix the valuation first.

Tags: **C** = checked (code read or link opened), **J** = judgement.

## Findings, ranked by importance to the owner

### 1. Today's margin-of-safety figure cannot be trusted yet (Q6)
- **Property is not gated (C).** The capped list covers only banks, insurers and six financial industries (`MOSEE/analysis_runner.py:30-53`). No "REIT" or "Real Estate" string exists anywhere in `MOSEE/`, and mortgage REITs are still an open question (`plans/PLAN-bagger-methodology.md:173`). About 438 universe rows mention property.
- **One-off gains are counted twice (C).** Latest-year EPS feeds the P/E method (`analysis_runner.py:332`). Latest-year ROE (`:421`) feeds the book method, which pays up to 4× book (`MOSEE/valuation_range.py:586-590`) and carries the heaviest weight (`:150-151`).
- **"Conservative" value is an average, not the lowest method (C).** The docstring says lowest (`valuation_range.py:139`); the code averages (`:165-167`). A floor can also raise it (`:225-226`).
- **No debt or liquidity gate in the verdict (C).** `_determine_verdict` takes no leverage input (`MOSEE/mosee_intelligence.py:499-511`). The handover's 3.3 is right; reuse QC's survival gates rather than write new ones.
- **Every industry gets a fair P/E of 15 (C)** (`analysis_runner.py:646`).
- **The handover's 3.1 misdiagnoses currency.** Figures are converted to dollars (C, `analysis_runner.py:230-252`), so "$" is the correct label. Relabelling them "€" would create a real bug (J).
- **3.4 is out of date (C).** The daily rolling 28-day refresh exists (`.github/workflows/market-refresh.yml`). The remaining gap is that a margin-of-safety figure can be about four weeks old (J).

### 2. A high 7-signal score is not a great margin of safety (Q1)

| Signal | What it measures | Published evidence |
|---|---|---|
| 1. Price halved | Sentiment, not value | Nothing I could open and verify |
| 2. Insider buying | Informed opinion; weak protection | [US 1975–95](https://ideas.repec.org/a/oup/rfinst/v14y2001i1p79-111.html): purchases predict returns, mainly in small firms. [UK](https://ideas.repec.org/p/tiu/tiutil/12ebc2dc-8f53-4136-b360-62795ba257a1.html): larger reactions than the US. Neither abstract gives a size. For Sweden I found only a [30-trade student thesis](https://gupea.ub.gu.se/server/api/core/bitstreams/3b86c135-923b-4df1-a620-202a2a96fe4e/content), which is not usable. Nothing on "after a fall" in European small caps. |
| 3. Net cash ≥30% of price | The only real protection signal, and partial: 70% of the price still rests on the business | The evidence is for the much stricter net-net rule. [London 1980–2005](https://quantpedia.com/strategies/net-current-asset-value-effect): 31.2% a year against 20.5%, weaker after size adjustment, worst drawdown −77%. Nothing found for the 30% rule. |
| 4. One better quarter | Timing | [European study](https://ideas.repec.org/a/pal/assmgt/v19y2018i7d10.1057_s41260-018-0098-3.html): the F-score "significantly improves" all value strategies tested (no figures in the abstract). That is nine annual tests; "one of three metrics improved" is far weaker (J). |
| 5. Analyst upgrade | Timing; arrives after the move | No source with figures opened |
| 6. Customer good news | Timing | [Cohen & Frazzini](https://www.aqr.com/Insights/Research/Journal-Article/Economic-Links-and-Predictable-Returns): supplier returns are predictable from customer news; no figure in the abstract |
| 7. Buyback | Mild value signal | [48-month excess return](https://knowledge.insead.edu/economics-finance/fact-and-fantasy-about-buybacks-international-evidence): about 14% in Europe against 24% in the US, earned mainly by small value stocks that had fallen sharply. European announcements are often routine authorisations. |

Missing entirely: any estimate of what the business is worth, a survival gate, and a business-quality check.

### 3. The flat count is not sound (Q2)
- **It mixes one protection signal with six timing signals (J).** 4/7 can be reached with no cash and no value: Dürr-style, fallen with insiders, upgrade and buyback, on net debt.
- **Signals overlap (J).** 5, 6 and 7 tend to follow 4, and 1 is the entry condition for all of them.
- **Late signals defeat the purpose (J).** In the handover's own SUS story, signals 5 and 6 arrived in July, one month before the re-rate.
- **No-data counts as a fail.** Swedish names would outscore German and UK names purely on data access (J).

**Replacement: gates first, then rank.**
1. **Survival gate.** Reuse QC's interest-cover, leverage and cash-runway exclusions (`MOSEE/scoring/quality_capitulation.py:284-326`).
2. **Value gate.** Price at or below 50% of conservative value on normalised earnings, with net cash shown as a percentage of price.
3. **Business gate.** Price-free business quality at or above the existing 65 floor.
4. **Rank** survivors by discount.
5. **Evidence tags, shown but never summed:** insider cluster buying, a falling share count, an operating turn. Missing data shows as "unknown".
6. **Drop signals 5 and 6.**

### 4. One reference case (Q3): serious
- **It breaks a rule already adopted.** The approved QC plan says any parameter chosen because it makes the exemplars score higher "is overfitting and is rejected on sight" (C, `plans/PLAN-quality-capitulation.md`, Non-Goals). Requiring the engine to flag SUS.ST does exactly that.
- **Nobody knows how many losers the rules would have picked.** That is the gap.
- **Honest test:** freeze the rules first. Take every universe stock that fell 50% or more in a past window, including delisted ones. Count how many pass, then measure 1-, 3- and 5-year outcomes against all such fallers. Keep SUS as a smoke test only.
- **Limits:** FI's register starts on 3 July 2016 ([C](https://fi.se/en/our-registers/fis-marknadsregister/pdmr-transactions-register/)). yfinance lacks delisted names (J). Otherwise rely on the existing prospective outcomes ledger (`STATUS.md:5`).

### 5. Multi-baggers: evidence and the tension with margin of safety
- **The arithmetic:** 2× in five years is 14.87% a year, 5× is about 38%, and 10× is about 58%.
- **How often:** only 5% of S&P 500 stocks rose five-fold or more in any five-year period, 1984–2013 ([C](https://www.bailliegifford.com/en/global/existing-investors/insights/ic-article/sm-articles-2025-back-to-blue-sky-and-base-rates-10-years-on-bg-10056160)). 57.4% of non-US stocks did worse than Treasury bills over 1990–2020 ([C](https://rpc.cfainstitute.org/research/financial-analysts-journal/2023/long-term-shareholder-returns-evidence-from-64000-global-stocks)). I found no reliable five-year figure for 2× or 10×.
- **Where they come from:** a study of 464 US ten-baggers over 2009–2024 (fifteen years, not five) found an average starting market cap of $348m and a forecast P/E of about 11. Revenue grew 11% a year and EPS 20%. The winners were small, cheap, highly profitable and reinvesting ([abstract](https://ideas.repec.org/p/akf/cafewp/33.html), [summary](https://www.stockopedia.com/content/multibaggers-what-a-new-us-study-confirms-about-our-uk-findings-1036614); a working paper, read via those two pages). Returns fell when assets grew faster than profits. The Baillie Gifford winners showed rapid sales growth and rising profitability.
- **Which signals help:** cheapness, small size and survival help. Signals 4, 5 and 6 catch a bounce. Signal 7 pulls the other way: handing cash back signals no reinvestment runway (J).
- **How to handle the tension (J):** a deep discount gives roughly the first 2×; multiples beyond that come from profitable reinvestment. Gate on the floor and rank on the engine: return on capital, reinvestment rate, small size. Label each name "2× from re-rating" or "compounder at a discount".

### 6. Overlap (Q4): extend QC, do not build a third engine
- **Reuse (C):** the drawdown band (`quality_capitulation.py:97-100`), survival gates, normalised earnings, and the TEMPORARY/UNCERTAIN/PERMANENT narrative slot (`MOSEE/qc_assessment.py:85-88`), which already is the handover's "survival-threatening?" step.
- **Blocker for SUS-type names (C):** QC needs six or more statement years (`web/src/app/screener/ScreenerClient.tsx:25`). Young small caps will mostly come back "unknown" (J).
- **Doubler:** leave it untouched (protected, `ScreenerClient.tsx:11-13`).

### 7. Fit (Q5): partial
A re-rate is a one-off 2×. With 33% tax on selling, it suits him only if the business is worth owning afterwards (J). Put the business gate before the turnaround tags; a cash-rich weak business becomes a forced sale.

## Data sources

| Source | Usable by a weekly job? | What I found |
|---|---|---|
| Sweden FI | Yes | "May be freely processed and re-used without special permission"; "State the source, FI and date" ([open data](https://fi.se/en/about-fi/about-fi.se/open-data/)). There is an Export button on the [search page](https://marknadssok.fi.se/publiceringsklient/en-GB/Search/Search?SearchFunctionType=Insyn). FI may limit searches or suspend heavy users. |
| UK Investegate | No | [Terms 10.2](https://www.investegate.co.uk/terms-of-use) bar any "robot, spider, scraper", systematic extraction, and use with AI tools |
| UK LSE site | No | "Not permitted to use any programmatic, scripted or other mechanical means" ([disclaimer](https://www.londonstockexchange.com/disclaimer)). RNS needs a licence; I could not read the fee document. |
| Germany BaFin | Unverified | Every BaFin page I tried returned an error |

## Spot-check of the handover's figures
- **Nelly:** all figures match the [Placera article](https://placera.se/analys/nelly-upplagt-for-revansch-2026-12-20). Three caveats: Rite's purchases averaged 40.1 kr, above the 30.50 price; net cash excludes leases; the page's live widget showed 34.48.
- **SUS buyback:** [matches](https://www.placera.se/pressmeddelanden/surgical-science-sweden-surgical-science-s-board-of-directors-resolves-to-start-a-share-buyback-program-and-adopts-a-new-dividend-policy-20261214): 350m SEK, announced 14 Dec, 675m cash, no debt. The 3.9bn market cap is not on that page.
- **SUS history:** the Affärsvärlden link is behind a login. The Berenberg and Intuitive dates, the 58% fall, the insider buying and the 40% net cash are all unverified.

## Smallest first version, in order
1. Fix the valuation: gate property, use normalised earnings instead of latest-year, add the survival gate, and make "conservative" the lowest method.
2. Add SUS.ST and NELLY.ST, plus a First North and AIM list with ISINs.
3. Add a net-cash-percentage-of-price column and the gates-then-rank preset on the QC screen.
4. Add the Swedish insider tag from FI's export.
5. Run the base-rate replay before adding anything else.

---

# Reviewer 2: Astra 6.3, first pass

# DONE · Independent concept review

**JUDGEMENT — Build changed.** Patrick wants to buy a durable business for 50c on the euro. The proposal finds businesses attracting renewed attention after a fall. Even seven passes cannot establish that the shares are cheap.

My assumption is that protecting capital takes priority over catching the earliest recovery.

## 1. The existing margin of safety needs fixing first

**CHECKED — The same label describes two different numbers.** The engine calculates price divided by conservative value. Lower is better. The snapshot converts this to upside, while the detailed panel displays the original ratio.

`MOSEE/valuation_range.py:289–293`, `web/src/app/stock/[ticker]/SnapshotSection.tsx:58–61,84–87`, `page.tsx:315–318`, `web/src/types/mosee.ts:497–502`.

**JUDGEMENT —** LEG’s reported +265% upside implies approximately 27c paid per euro of estimated value, or a 73% discount. Show **27c per euro**, **73% discount** and **265% potential upside** separately. The arithmetic is straightforward. The valuation underneath is questionable.

### LEG.DE — where the estimate can go wrong

**CHECKED —** LEG is classified Real Estate Services, reporting and trading in euros (`data/ticker_data_enhanced.csv:2364`). Banks and insurers receive the WATCHLIST restriction. Property escapes it (`MOSEE/analysis_runner.py:30–53,647–650`, `MOSEE/mosee_intelligence.py:625–648`).

**CHECKED —** The runner converts statements and prices to dollars, extracts earnings per share, sometimes replaces exceptional earnings, and calculates returns on equity, owner earnings and free cash flow (`analysis_runner.py:199–257,327–350,419–457,642–654`).

Owner earnings start with net income. Property gains can therefore influence earnings, owner earnings and the return used to value book assets. The earnings method starts from a generic industry multiple of 15 (`MOSEE/data_retrieval/fundamental_data.py:1229–1259`, `analysis_runner.py:646`, `MOSEE/valuation_range.py:517–535,584–609,714–752`).

**CHECKED —** Conservative value is a weighted average of positive methods, despite documentation saying lowest. An unusually low result can be raised automatically. Negative cash-flow valuations disappear (`valuation_range.py:137–179,219–226,714–752`).

The resulting ratio passes through `mosee_intelligence.py:889–894,1050–1058`, `MOSEE/db_client.py:906–919,1001–1017` and `web/src/lib/db.ts:662–707`.

**CHECKED — Two additional serious defects.** Missing total liabilities become zero, potentially making book equity equal total assets. Missing capital expenditure becomes zero, potentially overstating both cash-flow valuations (`fundamental_data.py:441–471,521–537,795–813,1243–1259`, `MOSEE/fundamental_analysis/valuation.py:210–214`).

**JUDGEMENT —** Suppress affected valuations. Exclude landlords and REITs pending recurring rental earnings, independently checked asset values, debt maturities and refinancing analysis. Distinguish property agents from landlords. LEG’s actual gains remain unverified.

### Non-dollar example — CCH.L

**CHECKED —** CCH reports euros and trades in sterling (`ticker_data_enhanced.csv:1417`). Pence are divided by 100 where applicable. Separate reporting and trading exchange rates convert both sides to dollars. Share counts are restored after conversion (`MOSEE/data_retrieval/market_data.py:104–126,278–298`, `analysis_runner.py:230–257`).

Missing reporting currency can silently become trading currency or inferred currency. Warehouse history discards currency metadata when read (`market_data.py:324–364`, `db_client.py:1211–1238`).

Monthly prices remain local but the chart prints dollars (`analysis_runner.py:921–942`, `SnapshotSection.tsx:358,424–427`).

**JUDGEMENT —** Dollar valuations are legitimate. Simply changing `$` to `€` would introduce errors. Retain dated exchange rates, verify currencies and convert back consistently.

## 2. What the seven signals actually tell Patrick

**JUDGEMENT —** Against `plans/HANDOVER-turnaround-screener.md:75–86`:

| Signal | What it establishes |
|---|---|
| 1. Crash | Timing. Yesterday’s high could have been absurd. |
| 2. Insider purchase | Confidence. Directors can be wrong. |
| 3. Net cash | Partial loss protection, subject to liabilities and cash consumption. |
| 4. Improving report | Recovery evidence. One quarter can mislead. |
| 5. Upgrade | Sentiment, often late. |
| 6. Customer beat | Indirect encouragement. The lost contract may remain lost. |
| 7. Cash action | Capital allocation or speculation. Buybacks can destroy value. |

**JUDGEMENT —** A falling price improves both drawdown and cash percentage. Improving results can prompt upgrades and buybacks. Missing European coverage penalises companies. Four passes could contain neither cash protection nor improving operations. No count measures intrinsic value.

## 3. Extend the existing screens

**CHECKED —** Quality Capitulation already assesses normal earnings over at least six years, survival, deterioration, dilution and human judgement of permanent damage (`MOSEE/fundamental_analysis/normalized_earnings.py:22–36,65–72`, `MOSEE/scoring/quality_capitulation.py:294–334,601–645,736–805`, `MOSEE/qc_assessment.py:18–43`).

**CHECKED —** Web Doubler requires 14.87% implied return, confidence and price/value ≤1. Its stale flag is informational. It omits the command-line quality and verdict safeguards (`web/src/app/screener/ScreenerClient.tsx:10–25,55–75,475`, `scripts/screen_stocks.py:38–50,195–210`). Return assumes convergence to base value plus dividends (`mosee_intelligence.py:1091–1104`).

**JUDGEMENT — Exact replacement, in order.** These are proposed screening thresholds, unvalidated.

1. Require verified inputs, latest published accounts, price ≤7 days old, six years’ history and two usable valuation methods.
2. Exclude unsupported sectors, permanent deterioration and unknown essential debt data. Reuse Capitulation’s interest cover ≥1.5×, current leverage ≤5×, normal leverage ≤3.5× and six quarters’ cash runway when burning cash. Investigate current ratios below one individually.
3. Require business quality ≥65 and the existing Doubler verdict whitelist. Keep temporary loss-makers separately in Capitulation.
4. Require price ≤50% of corrected conservative value, cross-checked against normal cash generation. Rank cheapest first. Show 14.87% return as a separate hurdle.
5. Display recovery clues individually, dated, with unknowns explicit. No compulsory crash.

**CHECKED —** Reanalyse old quality scores first. Their meanings differ (`STATUS.md:66`). Preserve existing verdict separation and quality safeguards (`plans/PLAN-quality-capitulation.md:20–25`, `.claude/FIXED-REGISTRY.md:210–214`).

## 4. What Monday’s report can actually know

**CHECKED —**

- **1:** Price test available. Annual high is calculated. Stored daily closes cannot reconstruct intraday highs or explain crashes (`analysis_runner.py:914–919`, `db_client.py:1263–1275`).
- **3:** Partial. Cash excludes investments when plain cash is available. Long-term debt can substitute for total debt, missing debt becomes zero in Lynch metrics (`fundamental_data.py:499–505,542–557`, `analysis_runner.py:467–475`).
- **4:** Unavailable reliably. Statements are annual and storage collapses dates to years (`fundamental_data.py:179–202,281–295`).
- **7:** Annual share trends and repurchases available. Issued shares take precedence over outstanding shares. Announcements need another source (`analysis_runner.py:761–803`).

**CHECKED —** Daily jobs revisit successful stocks after 28 days. Storage capacity is also unresolved (`.github/workflows/market-refresh.yml:77–88`, `STATUS.md:24–30`).

**JUDGEMENT —** Monday could miss weeks of changes. Refresh all quotes weekly, check new filings, recompute dependent figures and expose missing coverage.

## 5. Honest validation and ownership

**JUDGEMENT —** Requiring SUS success is serious hindsight bias. Freeze rules before testing unseen historical universes, including failures and delistings. Use publication dates, original accounts and subsequent tradable prices. Compare against Doubler and Capitulation. Count five-year losses, doubles, severe falls and dilution. Record prospective selections separately.

After recovery, hold while earning power and reinvestment remain sound. A business requiring sale after recovery fails Patrick’s ownership test (`plans/PLAN-bagger-methodology.md:6,16`).

**JUDGEMENT — Smallest release:** Fix valuation defects → refresh and reconcile data → add the 50c preset → record outcomes → add recovery evidence only if useful. Defer wider coverage and automated news.

## NOT DONE · WHY NOT

**CHECKED —** No network or database access used. Actual LEG accounts, live deployment, historical SUS signals and loser counts remain unverified. No files changed.

## VERIFY

```sh
grep -nE 'mosUpside|total_liabilities_series =|function meetsDoubler|DEFAULT_MIN_QUALITY|MOSEE_REFRESH_DAYS:' 'web/src/app/stock/[ticker]/SnapshotSection.tsx' MOSEE/data_retrieval/fundamental_data.py web/src/app/screener/ScreenerClient.tsx scripts/screen_stocks.py .github/workflows/market-refresh.yml
```

---

# Reviewer 2: Astra 6.3, second pass (10-baggers and inconsistencies)

# DONE · Revised independent review

**JUDGEMENT —** Assume Patrick wants exceptional upside without sacrificing today’s protection. Keep one safety test and introduce a separate five-year opportunity assessment. The previous decision against a high-growth screen deserves reopening (`plans/PLAN-bagger-methodology.md:14–16`).

## A. Where potential ten-baggers disappear

**CHECKED —** Fivefold requires 37.97% annually. Tenfold requires 58.49%. Buying at half intrinsic value reduces the underlying annual business growth needed for tenfold to 37.97%, assuming full price recovery and unchanged valuation multiples.

| CHECKED — Current restriction | JUDGEMENT — Exact change |
|---|---|
| `MOSEE/mosee_intelligence.py:1096–1116,1165–1170` returns null above 40% and assumes convergence to today’s base value. | Defeats discovery. Preserve uncapped results, flag above 40% for verification, calculate year-five value separately. |
| `data_retrieval/fundamental_data.py:950–986`, `valuation_range.py:403,510,642,756` constrain earnings growth to 15%, some projections to 5%, perpetual growth to 6%, valuations to 50× earnings. | Sensible long-term protection. Retain conservative limits. Allow evidenced, uncapped growth for years one to five in upside scenarios only. |
| `scoring/business_quality.py:64–72,282–295` gives growth 15% weight, saturating its growth component at 15%. `growth_metrics.py:370–373` saturates at 20%. | Keep quality weights. Rank growth separately using uncapped per-share sales and cash-flow growth, reinvestment returns and dilution. |
| `mosee_intelligence.py:671–690,911–913` blocks BUY for weak earnings, MOSEE below 0.05 or payback above 50 years. | Keep BUY protection. Allow separate research candidates. The supposed universal P/E 29 ceiling is incorrect. At 50c, the MOSEE gate permits 40× average earnings. |
| `confidence.py:130–150,183–202` penalises missing and shallow history, **not small size itself**. Graham penalises revenue below $500m (`indicators.py:77,114–119`). | Keep evidence penalties. Remove size as a discovery disadvantage. |
| `scripts/run_weekly_analysis.py:217–248` favours larger companies on tied refresh dates. | Rotate equally across size bands within each due-date group. |
| `normalized_earnings.py:68,489–517` requires six years, sometimes more. Capitulation requires 30–85% drawdown (`ScreenerClient.tsx:22–25,67–75`). | Preserve those safeguards for recovery analysis. Admit three-year businesses to separate research without compulsory crashes. |

### Revised five steps

**JUDGEMENT —** ① Verify accounts, currencies and fresh prices. ② Apply previous survival gates. ③ Require quality ≥65 and price ≤50% of independently supported conservative value for purchase candidates. ④ Model downside, base and upside over five years using diluted shares, cash generation and justified exit multiples. ⑤ Display 2×, 5× and 10× scenarios alongside their required growth. Keep incomplete cases research-only.

## B. Inconsistencies ranked by purchase risk

**CHECKED** locations and effects below. **JUDGEMENT** recommendations in the final column. Python paths are relative to `MOSEE/`.

| Rank | CHECKED — disagreement and consequence | JUDGEMENT — keep |
|---|---|---|
| 1 | `profile.py:374–378,466–482` can replace INSUFFICIENT DATA with BUY. `valuation_range.py:305–319` has another verdict ladder. | One authoritative engine verdict. |
| 2 | `fundamental_data.py:500–506,521–546`, `analysis_runner.py:474`, `business_quality.py:222–228` allow missing liabilities/debt to become zero or partial debt. Cash definitions vary. False safety. | Verified total obligations, liquid cash and investments, unknown otherwise. |
| 3 | `valuation_range.py:137–167,219–226` promises lowest conservative estimate, averages it and potentially raises it. | Weighted conservative estimate without upward floor, independently stress-tested. |
| 4 | `valuation.py:26,78,131,145`, `valuation_range.py:715–750`, `ValuationMethodsCard.tsx:579–639` mix 4% earnings valuations with 10% cash-flow ranges and different PAD/book methods. | One 10% base rate and matching calculations throughout. |
| 5 | `SnapshotSection.tsx:58–61`, `types/mosee.ts:497–502` show upside versus price/value. `stock/[ticker]/page.tsx:381–403` describes multiplication instead of division (`mosee_intelligence.py:912`). | Cents per euro and engine MOSEE formula. |
| 6 | `market_data.py:96–126,324–364`, `analysis_runner.py:148,790–803,921–942`, `SnapshotSection.tsx:424–427` mix last/valid closes, issued/outstanding shares and local/USD labels. | Same dated close, outstanding shares, verified currency. |
| 7 | `mosee_intelligence.py:752–759,864–869`, `ScreenerClient.tsx:55–64`, `scripts/screen_stocks.py:38–50,195–210` disagree on discount, quality, verdict and freshness. | Shared purchase eligibility. |
| 8 | `confidence.py:333–342` versus `valuation_range.py:250–287` use different evidence and HIGH thresholds, 80/70. `STATUS.md:66` records mixed quality definitions. | Separate data and valuation confidence. Recompute price-free quality. |
| 9 | `analysis_runner.py:56–77,1027` mixes supplied and calculated sizes. `constants.py:34`, `analysis_runner.py:914–933`, `stock/[ticker]/page.tsx:244–245` use 15-year, annual and five-year windows. | Current six-band USD classification. Explicitly label each legitimate window. |

**NOT DONE · WHY NOT —** No live validation or historical winner counts. Offline, read-only review.

**VERIFY**
```sh
grep -nE 'IMPLIED_RETURN_CEILING|payback_max|MAX_GROWTH|intelligence.verdict !=' MOSEE/{mosee_intelligence,valuation_range,profile}.py
```
