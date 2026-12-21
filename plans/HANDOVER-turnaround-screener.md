Handover: MOSEE "Turnaround" Screener

Owner: Patrick
Date: 21 Dec 2026
For: coding agents working in the MOSEE repo
Live app: https://mosee.vercel.app (existing screener at /screener, stock pages at /stock/<TICKER>)

Read this whole file before writing code. Inspect the repo first. Anything marked VERIFY is an assumption about the codebase or a data source that you must confirm before building on it. Do not invent data. If a field can't be sourced, store null and show "no data" — never estimate.

1. Why this exists

MOSEE today is a long-term value tool: margin of safety, fair value, 5–10 year implied return. That stays.

Patrick also wants a second lens: "cheap + first sign of turning". This means finding companies that crashed on a specific piece of bad news, are now cash-rich and cheap, and are showing the first evidence of recovery before the market re-rates them.

Reference case — Surgical Science (SUS.ST):

Crashed ~58% in Nov 2025 on a customer contract cancellation.
Insiders bought after the crash.
Net cash was ~40% of market cap.
The next report showed a cash-flow turnaround.
July 2026: its biggest customer/partner (Intuitive Surgical) beat expectations, and Berenberg upgraded SUS to buy.
The stock re-rated in August 2026.

The goal: MOSEE should have flagged SUS months before the re-rate, and should flag the next one.

2. Deliverables (in priority order)
Fix model bugs that make the current verdicts untrustworthy (Section 3). Do this first. A screener on bad data is worse than none.
Expand the universe to European small/mid caps, especially the Nordics (Section 4).
Turnaround score (0–7) per stock, computed by the pipeline (Section 5).
New screen at /screener/turnaround (or a tab on /screener) plus a turnaround panel on each stock page (Section 6).
Weekly run + alert feeding the Monday report (Section 7).

Ship in phases (Section 9). Each phase must pass its acceptance tests (Section 8) before the next starts.

3. Phase 0 — Fix the existing model

Evidence is from /stock/LEG.DE as rendered on 21 Dec 2026 (analysis date 1 Oct 2026).

3.1 Currency display bug
The LEG.DE page shows $51.77 for a Xetra-listed stock that trades in EUR. Every price, market cap and fair value is labelled $.
Fix: store the listing currency per ticker (yfinance info["currency"], VERIFY) and render the correct symbol everywhere. If any cross-stock comparison needs a common currency, convert with a dated FX rate and label it.
Check the peer table on the same page: it mixes LEG.DE, JLL and 3003.T, all shown as $.
3.2 Property revaluation gains treated as earnings
LEG.DE shows P/E 2.4, margin of safety +265% and a STRONG BUY verdict. LEG is a heavily indebted German residential landlord. The low P/E almost certainly comes from non-cash property revaluation gains in net income.
The same page shows net cash/share −138.17, debt/equity 1.17 and a current ratio of 0.38.
Fix:
For industries matching REIT - *, Real Estate - * and Real Estate Services, value on FFO / operating cash flow or NAV/book, not net income. Or flag them INSUFFICIENT DATA for earnings-based methods.
Apply equivalent special handling for banks and insurers (book/ROE based). Net cash is not meaningful for them.
3.3 Hard balance-sheet gate
Add a decision gate: a stock with net debt > X× EBITDA (default 3×), or a current ratio < 1.0 outside financials/property, cannot be BUY or STRONG BUY. The maximum verdict is HOLD/WATCHLIST, with a visible reason.
Show the gate in the existing "Decision Gates" block, in the same style as the current gates.
3.4 Staleness
The screener says "Last analyzed October 1, 2026". All 982 rows are flagged stale.
Fix: price-dependent fields (price, market cap, drawdown, MoS, net cash % of market cap) refresh at least weekly. Fundamentals refresh when a new report is filed. VERIFY how the current pipeline is scheduled (cron, GitHub Action, Vercel cron?) and what limits it.
4. Universe expansion

The country filter currently has no Sweden, Norway or Finland (Denmark is present). SUS and Nelly Group could never appear.

Target universe: European listed companies, all caps but emphasise small/mid. Priority markets:

Nordics: Nasdaq Stockholm incl. First North (.ST), Oslo (.OL), Helsinki (.HE), Copenhagen (.CO)
Germany: Xetra/Frankfurt (.DE, .F), incl. SDAX and smaller
UK: LSE Main and AIM (.L)
Ireland: Euronext Dublin (.IR) — VERIFY the Yahoo suffix
Rest of Euronext etc. as capacity allows

Requirements:

Source the ticker lists from exchange member lists or index constituents. Store them in a versioned file or table, not hard-coded in components.
Store ISIN per security. Insider registers and RNS feeds key on ISIN or company name, not Yahoo tickers.
Expect thin or missing yfinance data for First North and AIM microcaps. Mark data quality honestly, using the existing Confidence/Data Quality fields.
5. Turnaround score — the 7 signals

Each signal is pass / partial / fail / no-data. Score = number of passes (0–7). Show partials separately ("4 of 7, +2 partial").

Store for each signal: the boolean result, the raw inputs, the source URL or dataset, and the as-of date. Every number shown in the UI must trace to a source.

#	Signal	Pass rule (defaults, make configurable)	Partial	Likely data source
1	Crash on specific bad news	Price ≤ 50% of its 12-month high, and the high is within the last 12 months	Down 35–50%	yfinance daily history (automatable). The "specific news, not survival-threatening" part needs news; see 5.1
2	Insider buying after the fall	≥1 open-market purchase by CEO, CFO or a board member after the drawdown low or crash date, within the last 90 days. Exclude option exercises, allotments and scrip/DRIP	Purchases after the crash but older than 90 days, or only small amounts	Regulator registers, see 5.2
3	Net cash ≥ 30% of market cap	(cash + short-term investments − total borrowings) / market cap ≥ 0.30, with total borrowings small. Use the latest balance sheet. State whether leases are included	15–30%	yfinance balance sheet (VERIFY field names). Not meaningful for banks/insurers/property: mark N/A
4	First post-crash report shows a turn	In the first quarterly report after the crash date, at least one of: operating cash flow improves y/y; operating margin improves q/q or y/y; revenue growth turns positive	Improvement on 1 metric but another worsens	yfinance quarterly statements (VERIFY coverage for Nordic/AIM). Fallback: company report parsing
5	Analyst upgrade after neglect	A rating upgrade (e.g. hold→buy) dated after the crash, ideally the first one	Target-price raise without a rating change	yfinance upgrades_downgrades (VERIFY; coverage is mostly US). Otherwise news, see 5.1
6	Good news from the biggest customer/partner	The mapped key customer/partner reported results above expectations, or a positive update, after the crash	—	Manual mapping table key_customer (company → customer ticker), then check the customer's earnings surprise. Start manual; see 5.3
7	Action on the cash	Buyback announced or active, special dividend, or takeover approach/stake building after the crash	Share count falling y/y with no announced programme	Share count from yfinance; announcements via news, see 5.1
5.1 News-dependent signals (1-context, 5, 6, 7)
Do not try to fully automate judgement on "is the bad news survival-threatening".
Recommended: the weekly pipeline pulls regulatory announcements and headlines per shortlisted ticker. Then it runs an LLM classification step that writes structured fields (crash_cause, survival_threat: bool, upgrade_found, buyback_announced, …), each with a source URL.
Only run this on stocks that already pass signal 1 or 3, to keep cost down.
Candidate feeds (VERIFY each for terms of use and access method):
Nordics: Nasdaq Nordic company announcements; Cision/MFN press releases; Oslo Børs Newsweb
UK: RNS via the LSE or Investegate
Germany: EQS / DGAP ad-hoc announcements
5.2 Insider data (signal 2) — the hard part

yfinance insider data is weak or absent for European stocks. Use the regulators:

Sweden: Finansinspektionen insider register (insynsregistret), https://www.fi.se. VERIFY whether it offers a search/export that can be fetched politely.
Germany: BaFin directors' dealings database (Art. 19 MAR notifications).
UK: PDMR / director-dealing RNS announcements.
Norway / Finland / Denmark: their respective FSA or exchange announcement systems.

Rules:

Parse the transaction type and count only open-market purchases.
Store the insider name, role, date, shares, price and value in local currency.
Respect robots.txt and rate limits. Cache results. If a source can't be accessed legitimately, mark signal 2 as no-data for that market and say so in the UI. Do not scrape around blocks.
5.3 Key customer mapping (signal 6)
Create a small editable table: ticker, key_partner_ticker, relationship, share_of_revenue (if disclosed), source_url.
Seed row: SUS.ST → ISRG (Intuitive Surgical).
Patrick or the weekly AI pass adds rows over time. Don't auto-generate the mapping from guesses.
6. UI
6.1 Turnaround screen
New route /screener/turnaround, or a tab on /screener. Match the existing screener's look and filters.
Columns: Ticker, Name, Exchange, Currency, Score (x/7 + partials), Drawdown %, Net cash % of market cap, Latest insider buy (date + value), Latest op. cash flow trend, Last updated.
Filters: min score, country/exchange, cap size, "insider buy in last 90 days", "net cash ≥ 30%".
Default sort: score descending, then net cash %.
Each row links to the stock page.
6.2 Stock page panel
Add a "Turnaround signals" section near the top of /stock/<TICKER>.
Show 7 rows with a ✓ / ~ / ✗ / no-data icon, the key number, the as-of date and a source link.
Keep the existing long-term verdict separate. The two lenses can disagree, and that's useful.
6.3 Accessibility
Patrick often listens to results while driving. Make sure the weekly summary (Section 7) reads well as plain text: short bullets, numbers first, no tables required to understand it.
7. Weekly run and alert
Schedule: weekly, completing by Monday 06:30 Europe/Dublin.
Steps:
Refresh prices and market caps for the universe.
Recompute signals 1 and 3 for everything.
For stocks passing 1 or 3: refresh fundamentals, insider data and the news classification.
Recompute scores.
Write the results plus a diff vs last week: new entrants, score changes and new insider buys.
Output: JSON at a stable endpoint (e.g. /api/turnaround/latest, VERIFY the routing conventions in the repo). The external Monday AI report will read this first, so include source URLs and as-of dates in the JSON.
Watchlist: support a manual watchlist (seed: SUS.ST). Always include watchlist names in the diff, even if their score is low.
8. Acceptance tests

Use these as fixtures. Figures were verified from the linked sources on 21 Dec 2026. Re-verify before asserting exact values in tests.

8.1 Bug fixes
[ ] /stock/LEG.DE shows prices in €, not $.
[ ] LEG.DE is not BUY/STRONG BUY while net cash/share is negative ~−138 and the current ratio is ~0.38. A visible gate explains why.
[ ] Property/REIT/bank stocks no longer get P/E-based valuations from revaluation-inflated earnings.
8.2 Historical replay (most important)

Build a way to run the signal engine as of a past date using only data available then (point-in-time). Then:

[ ] SUS.ST as of ~end Feb 2026 (after the Q4 2025 report, published around 19–20 Feb 2026): should score high on signals 1, 3 and 4, and on 2 if insider data is available.
[ ] SUS.ST as of ~end July 2026: should add signals 5 (Berenberg upgrade to buy, 24 July 2026) and 6 (Intuitive results beat, 17 July 2026), using the seeded key-customer row. Source: https://www.affarsvarlden.se/aktie/surgical-science-sweden
[ ] If the engine would not have flagged SUS before August 2026, treat that as a failing test and report which signal missed and why.
8.3 Current-state sanity checks (as of mid-Dec 2026)
[ ] Nelly Group (NELLY.ST) appears in the universe and scores roughly 4 of 7:
Signal 1 — peak 134 kr in Jan 2026, ~30.50 kr in Dec.
Signal 2 — main owner Rite bought 15.1m SEK; the chair bought 0.35m SEK.
Signal 4 — Q3 sales +10%, EBIT margin 13.5%.
Signal 7 — 30m SEK buyback.
Signal 3 is partial (net cash ~189m vs ~894m SEK market cap ≈ 21%).
Source: https://placera.se/analys/nelly-upplagt-for-revansch-2026-12-20
[ ] AB Dynamics (ABDP.L):
Signal 2 passes: director buys including £15.6k at 782p in Nov 2026.
Signal 7 passes: Science Group 9% stake on 23 Nov 2026.
Signal 3 fails: net cash £24.5m vs ~£212m market cap ≈ 12%.
Source: https://www.ii.co.uk/analysis-commentary/stockwatch-two-small-cap-shares-id-consider-buying-ii541056
[ ] Dürr (DUE.DE):
Signal 2 passes: CEO and CFO bought ~€261k on 17 Dec 2026; four board members bought ~€340k in December.
Signal 3 fails (net debt).
Signal 1 fails or is partial (~16% one-day drop on 8 Dec; about a third down YTD).
Sources: https://aktiencheck.de/artikel/duerr-aktie-insiderkauf-weyrauch-dambeck, https://aktiencheck.de/artikel/duerr-news-aktuell
[ ] SUS.ST (Dec 2026):
Signal 7 passes: buyback of up to 350m SEK announced 14 Dec 2026.
Signal 3 is now partial or failing: cash 675m SEK, no debt, against a market cap of roughly 3.9bn SEK.
Source: https://www.placera.se/pressmeddelanden/surgical-science-sweden-surgical-science-s-board-of-directors-resolves-to-start-a-share-buyback-program-and-adopts-a-new-dividend-policy-20261214
9. Phases
Phase	Scope	Done when
0	Bug fixes (Section 3)	8.1 passes; existing pages still render
1	Universe expansion + signals 1, 3, 4, 7 (share-count part) from yfinance + basic turnaround screen	Nordic tickers live; screen shows scores with sources and dates
2	Insider data (signal 2), starting with Sweden, then UK RNS, then BaFin	NELLY/ABDP/DUE insider fixtures pass
3	News classification (signals 1-context, 5, 6, 7) + key-customer table	SUS July 2026 replay passes signals 5 and 6
4	Point-in-time replay harness + weekly JSON endpoint + diff	8.2 passes; Monday JSON is available by 06:30 Dublin
10. Guardrails
No fabricated numbers. Missing means null/no-data. That applies to the pipeline and to any LLM step: LLM outputs must cite a URL from the fetched content or be discarded.
Point-in-time correctness in replays. No look-ahead from restated financials or later announcements.
Respect data source terms, robots.txt and rate limits. Prefer official exports and APIs.
Keep the long-term MOSEE verdict and the turnaround score separate. Don't merge them into one number.
The UI keeps the existing disclaimer: not financial advice; verify before trading.
Before starting each phase, post a short plan in the PR description listing the files you'll touch and the data sources you've verified. Open questions go to Patrick, not into guesses.
11. Open questions for Patrick
Market-cap floor? (Suggested: €20m, to avoid illiquid shells.)
Count leases as debt in signal 3? (Suggested: exclude IFRS 16 leases but show them.)
Should the turnaround screen trigger a push or email alert when a stock reaches ≥5/7, or is the Monday report enough?
Is there a budget cap for LLM news classification calls per week?
