# MOSEE Status

## RESUME POINT

- **Current state** *(2026-12-27, `f874ffb`)*: sign in and sign up with Google are live and Patrick has signed in with it (`d33973b`). The buy price is half the middle value, at most 1.5 times the cautious value (`af3aa0f`, `06856c5`). The PDF report is rebuilt (`f874ffb`). 21 property and casualty, diversified and reinsurance insurers get a value, never a BUY (`insurers-1`, `f987dd9`). No rating is saved unless every data source answered. A stock that has just split is held until its share count catches up. Re-Analyse accepts every ticker. Statements are read in the currency Yahoo tags on each figure, and a just-reported year with no profit line uses EPS x shares (research only). MOSEE installs as a phone app (PWA). 6,229 stocks have a saved rating. The universe is 8,392 stocks: 1,343 Nordic, UK, Irish and German companies were added on 27 December (`scripts/add_listings.py`) and are rated by the nightly refresh.
- **What's next**: after the nightly refresh has re-rated the stocks with the new buy price, count how many are BUY, STRONG BUY or ACCUMULATE (none were on 26 December), and see what still holds back the ones under 50c. The 6-year accounts rule is the main suspect for foreign companies. Any rule change goes through `jimmy methodology`.
- **Blockers / known state**: the app has not been tried on a real phone, Google sign-in in the installed app included. Password sign-ups never confirm the email. My Money is live but nobody has added a real stock on it yet, so Yahoo's prices from Vercel are not confirmed. `CRON_SECRET`, `GITHUB_REPO` and `GITHUB_DISPATCH_TOKEN` are still missing in Vercel, so nothing restarts a missed refresh and "Update now" on Picks cannot work live. 839 stocks had no fresh rating after the 26 December run (786 tried, 278 saved; failures not investigated). The leaked freecurrencyapi key (D1) is not confirmed as rotated.
- **Standing rules**: Never push without an explicit ask. Scripts read the live database on port 5432, never the website's 6543 pool with a session-wide setting. Schema changes land in Python and TypeScript together. Methodology changes need quant-reviewer and a before/after comparison. One analysis engine: never fork `run_single_analysis`. Do not delete the `job/steady-growth` lane (Patrick has not ruled on it).
- **Intentional leftovers**: stocks with no saved analysis cannot be run from the live site (`/api/preview` needs Python). Signed-in routes still return raw error text. The public update status still closes dead runs when read. `normal_earnings_method` and `earnings_audit` describe the uncapped figure when a worked-out year is capped (not shown on the site). Older items: confidence-scale unification, `numeric.py`, error-envelope sweep, dead code, web lint debt (20 errors).

---

## FROZEN Before/After Sample — PLAN-bagger-methodology (recorded 2026-07-21, before Phase 1; reused verbatim by ALL phases)

**Fixed members** (per plan): AAPL, MSFT (US mega compounders — direction controls), AZO (negative-equity buyback compounder, E7), JPM + **USB** (Banks-Regional pick, E1), 7203.T (JPY), AZN.L (GBp), SAP.DE (EUR).
**Criteria-selected** (adaptation documented): **PRME** (loss-maker biotech — INSUFFICIENT DATA baseline), **FLO** (nearest-mos-boundary + LOW-confidence 49.2), **URBN** (nearest-boundary straddler, quality 44.4/mos 1.881), **UA** (sparse/thin-data proxy — INSUFFICIENT DATA at conf 52.1).
**Adaptation note**: no DB credentials on this machine, so the plan's `mosee_stock_analyses` straddler query was replaced by empirical selection from a 17-ticker live candidate run (2026-07-21, engine at commit `d52936d`): NO candidate had quality within 2 of 65 (max 54.1) or mos within 0.05 of 0.70 (min 1.66) — itself evidence of the pre-overhaul score compression; nearest-boundary + LOW-confidence proxies chosen instead. Baseline JSON: scratchpad `before-frozen.json`, to be copied into `reports/before-after/` with the Phase 1 artifact.
**Baseline headline** (engine at `d52936d`): ALL eight fixed quality/bank members are verdict SELL (AAPL mos 6.60 q35.99/F, MSFT 3.21 q50.06/D, AZO 2.39 q27.08/F, JPM 2.31 q26.58/F conf 94.8 HIGH, USB 1.66 q22.46/F conf 95.0 HIGH); biotechs honestly INSUFFICIENT DATA.

---

## Session Handoffs

### 2027-01-01 — Quick answers, and what FAF is told (branch `job/quick-answers`, live)
- **From**: Patrick: "please review the faf chats and make it better, and make us be more able to answer these questions without using faf".
- **Where**: `MOSEE/newest_results.py`, saved as `all_metrics.newest_results` and `all_metrics.business_summary` (no database column); the sentences, `web/src/lib/quick-answers.ts`; the card, `QuickAnswersCard.tsx` and `WhatIfCalculator.tsx`; FAF's instructions, `CHAT_SYSTEM` in `faf-agent.ts` (no setup script needed).
- **Keep**: the page and FAF read the same sentences, so they cannot disagree. Never feed `newest_results` into a rating without `jimmy methodology`. Banks, insurers and property get no sum from a multiple of profit.
- **Fills in** as stocks are refreshed. Until then the card says the newest results are not collected yet. Hidden on a stock rated under old rules.
- **Limits**: nothing after the results date is in it (Huuuge's $120m buyback, Vistry's share sale). Yahoo's description can be out of date (Transcontinental still has packaging, which it sold).
- **Live**: Patrick, 2027-01-01: "get astra to check the fixes then put it live".
- **FAF's cost**: nearly all reading. Claude's limit on a fetched page does not cover PDFs, so only the instruction not to open full reports holds that down. Three test questions averaged 17c, so a saving is not proven.
- **Fixed since** (branch `job/income-chart-phone`, live 2027-01-01): yearly charts with many years made the page slide sideways on a phone. `YearChart.tsx` now labels about 10 years at most, and always the picked one.
- **Open question for Patrick**: a rating rests on the last full year even when the newest results show a heavy loss (Vistry). Whether that should hold a rating back is a methodology change.

### 2027-01-01 — Patrick's screen recording of 31 December (branch `job/video-31-dec`, live)
- **From**: `screen-20261231-102657-1798687421056.mp4` in the HortiTrack testing-video folder on Drive, and later: "look at the revolut stock price chart, it's very clean".
- **Where**: what a stock costs per 1 of value, `web/src/lib/buy-range.ts`; the charts, `PriceChart.tsx` and `web/src/components/YearChart.tsx`; NOV1-type codes, `listingsOfGermanCode` in `yahoo-search.ts`; the refresh order, `select_due_tickers`.
- **Keep**: every screen shows price against the **middle** value, as cents per 1 (`costPerOne`, `formatCost`). The stored `margin_of_safety` is still price against the cautious value. Green only at or under the buy price and never on a warned stock: the cheapest are mostly companies that collapsed.
- **Catching up**: 6,225 of 7,537 ratings were made before the 50c rule. The nightly run now takes those first, about 5 nights. Until then two sets of rules show side by side.
- **Asked for, not built**: figures per quarter (new data and a schema change), dividend calendar and payments received, adding holdings from a Revolut screenshot, portfolio value over time.
- **Live**: Patrick, 2027-01-01: "put it live when astra is done".
- **Not tried**: NOV1 in the CSV import and in FAF, which need a sign-in.
- **Known**: the German code ANT finds only an unrelated US company. The PDF report still says "Buy below". Lists show "Buy up to", not the range: their rows do not hold the limits. Old bookmarks with a `mos` filter now mean cents per 1 of middle value.

### 2026-12-27 — Missing market values (branch `job/market-value`, live)
- **From**: Patrick: "yes, fix the missing market values next", then "yes, put the market value fix live".
- **Cause**: `get_stock_data` priced the market value from the newest row, which Yahoo can list before it has the price. It now uses the last real close, as the runner does.
- **Known, not fixed**: nothing limits how old that last close may be, in the price or the market value (a suspended stock). A share count of zero or NaN, or a close of zero, would still give a wrong market value. None of the 889 has any of these.
- **Filling in**: stocks fill in as they are refreshed. Nothing to backfill.

### 2026-12-27 — Approval before anything that costs money, and private assessments (branch `job/ai-approval`)
- **From**: Patrick: "how do we stop people using our ai features without having an approved account?", then "yes do both, assessment fix first" and "put it live when astra is done".
- **Where**: the rule, `web/src/lib/access.ts` (`aiRefusal`); which buttons show, `use-access.ts`; the owner's page, `app/people/`; column `mosee_users.access_level` (`basic`, `approved`, `owner`).
- **Keep**: read from the database on every request, never from the sign-in cookie. Nothing on the website can make an owner: `UPDATE mosee_users SET access_level = 'owner' WHERE id = ...`. Add the column before the code goes live, or every AI feature refuses.
- **Assessments**: `NarrativeAssessment.tsx` loads them for signed-in people. Never put one in the stock's page, which anyone can open. The writer's email is not sent at all.
- **Also needs approval**, since Patrick's "yes, limit both to approved people and put it live": writing an assessment (it counts towards the stock's score for everybody) and "Update now" on Picks. Everyone signed in can still read assessments.
- **Left**: once scored, the public Capitulation card gives the verdict and conviction of an assessment, not its words.

### 2026-12-27 — Dividends, and the expected return (branch `job/dividends`, live)
- **From**: Patrick: "Can we please do better insights on dividends?", then "yes, put it live and use the new yield too".
- **Where**: the rules, `MOSEE/scoring/dividends.py`, saved as `all_metrics.dividends`; the words, `web/src/lib/dividends.ts`; the tab, `ShareholderReturnsTab.tsx`; the return, `return_dividend_yield` in `mosee_intelligence.py`. A page shows it once the stock has been refreshed.
- **Keep**: where a yield cannot be trusted the return counts zero, so it can only be too low. `dividend_yield` in `all_metrics` is still the old average, used only to split the return of older ratings.
- **Known limits**: a special paid on a usual payment day counts as ordinary if it is under 3 times the usual. A company whose payments vary a lot (ZIM) can have a big one called a one-off.

### 2026-12-27 — The card's debt sign leaves out customers' money (branch `job/card-own-cash`, live)
- **From**: Patrick: "yes, fix the prepaid cash gap in the card".
- **Where**: `_debt` in `MOSEE/scoring/deterioration.py`, `customers_money_by_year` in `fundamental_data.py`. Stocks need a refresh first: older saved ratings hold no yearly figure and keep the old sign.
- **Live**: Patrick, 2026-12-27: "yes, put the prepaid cash fix live".

### 2026-12-27 — CSV upload on My Money (branch `job/csv-upload`, `d1200a3`)
- **From**: Patrick: "we should be able to upload csv's", then "yes, put it live".
- **Where**: reading the file, `web/src/lib/broker-file.ts` (browser); finding the stock, `find-listing.ts`; replace or add, `mergePosition` in `holdings.ts`; saving, `importShares` in `wealth-tree-db.ts`; screens, `ImportShares.tsx` and `ImportReview.tsx`.
- **Keep**: today's price is never the price paid. Anything doubtful starts unticked with the reason. Saving is all or none.
- **Known**: no real broker file has been tried yet. Trades must go back to the first purchase. Excel files are refused with an explanation.
- **Next**: Patrick's own file. If a heading is not recognised, add it to `HEADINGS` with a test.

### 2026-12-27 — Is the business weaker than it was? (branch `job/getting-worse`, live)
- **From**: Patrick: "once it's live, build the check for businesses getting worse". Builds task 3.4 of `plans/PLAN-bagger-methodology.md`, without the ownership parts.
- **Where**: `MOSEE/scoring/deterioration.py`, saved as `all_metrics.deterioration`, shown by `OwnPastCard.tsx`. No database column. A page shows it once the stock has been refreshed.
- **Do not let it change a rating**: on past accounts it was not shown to predict a further fall (see `PROGRESS.md`).
- **Live**: Patrick, 2026-12-27: "yes, put the card live". Each stock shows it after its next refresh.

### 2026-12-27 — My Money and the sign-in limit (branch `job/my-money`, `3a07a81`)
- **From**: Patrick: "I need to be able to get my info into the app - So my stock, my savings my income", then "just my own money for now" and "yes, put it live".
- **Where**: page, `web/src/app/wealth-tree/money/`; values, `web/src/lib/holdings.ts`; live prices, `quotes.ts`; repeating entries, `lockRegular`, `changeRegular`, `stopRegular` and `deleteEntry` in `wealth-tree-db.ts`; sign-in limit, `login-limit.ts`.
- **Database**: the live change was run as MOSEE's own login on port 5432. A table made as the Supabase admin cannot be read by the website.
- **Keep**: no price or rate means no value, never 0 or 1. Ending a repeat detaches its past entries, so deleting one takes no others with it.
- **Known**: a deleted newest automatic payment comes back on the next visit (it did before this too). Ending it on My Money works.
- **Next**: done the same day, see the CSV upload above.

### 2026-12-27 — REDUCE and SELL need a reason to leave (branch `job/sell-rules`)
- **From**: Patrick: "put the limit live and fix the other two jumps". He saw the before and after, then: "yes to all, then put it live" (1.5 times the middle value, missing earnings not a reason to sell, a failed debt or cash check above the middle value is REDUCE).
- **Where**: `SELL_OVER_MIDDLE` in `MOSEE/constants.py`, the "Not a buy" branch of `_determine_verdict`, `tests/test_sell_rules.py`.

### 2026-12-27 — Google sign-in and sign-up (branch `job/google-sign-in`)
- **From**: Patrick: "you set up sign in or sign up with google".
- **Where**: `web/src/auth.ts` (signIn and jwt callbacks), `web/src/lib/google-rules.ts` (who is refused), `web/src/lib/invite.ts` (one invite check for email and Google), `web/src/components/GoogleButton.tsx`.
- **Live**: Patrick signed in with Google on 2026-12-27. It linked to an existing account: still 4 accounts, 1 link. Not tried yet: a new person signing up with Google on the live site, and the installed phone app.
- **Settings**: `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in Vercel (production) and `web/.env.local`. A new web address must also be added to the client's redirect URIs at Google.
- **Keep**: the invite code waits in a 10-minute cookie during the trip to Google and is deleted once an account opens. A refused attempt keeps it, so the person can pick another Google account.
- **Known, not changed**: MOSEE never confirms the email on a password sign-up. Somebody with the invite code could register another person's email and keep access after the owner links Google. Advice to Patrick was to leave it; he has not ruled.

### 2026-12-27 — Limit against the cautious value (branch `job/cautious-limit`)
- **From**: Patrick: "put it live and add the cautious value limit". He did not name a number; 1.5 times was chosen from the comparison in `PROGRESS.md`.
- **Where**: `MAX_BUY_OVER_CAUTIOUS` in `MOSEE/constants.py`; `buy_price_basis` in the saved rating says which limit set the price.
- **Known**: saved ratings keep their old buy price until the nightly refresh re-rates them.

### 2026-12-27 — FAF as a chat bot on every page (branch `job/faf-bot`, live as `09e3ff6`)
- **From**: Patrick: "Faf should be a chat bot like we have in hortitrack also. just copy its ui that would be great".
- **Where**: `web/src/components/faf/` (window, chat, orb, recent chats), copied in look from HortiTrack's Herbie (`HerbieLauncher.tsx`, `HerbieChat.tsx`, `HerbieOrb.tsx`). Server: `web/src/lib/faf-chat.ts` and `app/api/faf-chat/`. This replaces the chat box under the report.
- **How**: a chat is about a stock with a report, a stock without one, or nothing in particular. The page chooses each new chat's id, so one question sent twice is one chat. FAF asks for MOSEE's figures with the `mosee_stock` tool, and the server answers when the page next checks.
- **Table**: `mosee_faf_chats` gains `ticker`, `title` (the first question) and `question_ids` (the questions passed on, so a repeat is not paid for twice), `report_id` may be empty, and `closed` goes. The live table was changed on 2026-12-27, around the push. It held no chats.
- **Keep**: FAF gets no access to My Money or saved picks. It never says buy, sell, hold or which way it leans. A full report stays a separate button, because it costs about $1 and a chat costs cents.
- **Live**: Patrick, 2026-12-27: "yes put it live". Checked signed out on the live site, and the chat's own queries were tried on the live table and undone. Nobody has yet had a signed-in chat on the live site.

### 2026-12-27 — Talking to FAF, and FAF in the PDF (branch `job/faf-chat`, live as `cccbb7c`)
- **From**: Patrick: "it needs to be more like a chat. or do the report then we can chat to faf about it", then "fafs report should go on the pdf report if it has been made".
- **Where**: `web/src/lib/faf-chat.ts` (running it), `CHAT_SYSTEM` in `faf-agent.ts` (its instructions), `faf-reply.ts` (reading its answers), `app/stock/[ticker]/FafChat.tsx`, `app/api/faf/[ticker]/chat/`. PDF: `scuttlebutt` in `web/src/lib/report/build.ts`. Table `mosee_faf_chats`.
- **How**: one chat for each person and report, in its own Claude session. The words are kept by Claude and not in the database. The same stored FAF is used with other instructions (`agent_with_overrides`), so a change to `CHAT_SYSTEM` needs no setup script.
- **Limits**: `FAF_CHAT_CENTS` (default 100, one chat) and `FAF_MONTHLY_CHATS` (default 20, everyone together). A chat at its limit ends, and the next question starts a new one. 0 switches chats off.
- **Keep**: chat answers are not quote-checked like the report. Code only checks that FAF saw each page it links to, and the page says so. The chat is private to the person. The PDF has FAF's section for signed-in people only.

### 2026-12-27 — FAF, the scuttlebutt researcher (branch `job/faf`)
- **From**: Patrick: "lets have a scuttlebutt button - We will call our AI - FAF", then "lets use sonnet. lets put it live. please make a button for faf and inside a stock as well". Details in `PROGRESS.md`.
- **Where**: who FAF is, `web/src/lib/faf-agent.ts`; running it, `faf.ts`; checking its quotes, `faf-report.ts`; the button and card on a stock, `app/stock/[ticker]/FafPanel.tsx`; its own page, `app/faf/`; table `mosee_faf_reports`.
- **Settings** (Vercel production and `web/.env.local`): `ANTHROPIC_API_KEY`, `FAF_AGENT_ID`, `FAF_ENVIRONMENT_ID`. Without all three FAF is hidden. Claude usage is billed to Patrick's Claude Console account.
- **Limits**: `FAF_MAX_CENTS` (default 300, one report) and `FAF_MONTHLY_REPORTS` (default 10, everyone together; failed ones count). A value that makes no sense stops FAF.
- **Keep**: FAF never feeds a rating. It has web search and web fetch only, because it reads pages written by strangers. After editing `faf-agent.ts`, run `node scripts/setup-faf.mjs` from `web/`, or the live FAF keeps the old instructions.
- **Known**: MOSEE cannot read PDF files, so a quote from one is kept and marked unchecked.

### 2026-12-27 — Customers' prepaid money is not the company's cash (`own-cash-1`, branch `job/prepaid-cash`)
- **From**: Patrick approved using Yahoo's figure where there is one, and otherwise showing "may be customers' money" and blocking a buy until checked.
- **Where**: `customers_money` in `fundamental_data.py`, `survival_checks` in `quality_capitulation.py`, the note under Net Cash/Share from `customersMoneyNote` in `web/src/lib/report/facts.ts`. Rule, gates and counts in `plans/PLAN-prepaid-cash.md`.
- **Keep**: it may only turn a pass into "unknown". A fail could push a stock to REDUCE.
- **Known gaps**: Yahoo's figure can be only part of the money (Delta), and money held for others inside payables is missed (Airbnb). The Magic Formula and the capitulation screen still count all the cash.
- **Saved ratings** keep their old checks until the nightly refresh re-rates them.

### 2026-12-27 — 50c buy price (branch `job/fifty-cent-buy`)
- **From**: Patrick: "yes, build the 50c buy price and earnings check". Details and counts in `PROGRESS.md`.
- **Where**: `BUY_PRICE_FRACTION`, `DEEP_DISCOUNT_FRACTION` and `MIN_BUY_QUALITY` in `MOSEE/constants.py`, used by `_determine_verdict` and `generate_mosee_intelligence`. The site tells old and new ratings apart with `usesHalfValue` (`web/src/types/mosee.ts`).
- **Known**: stocks keep their old buy price until the nightly refresh re-rates them.
- **Next**: longer accounts for foreign companies. The 6-year rule is what holds back most good companies under 50c, Jet2 and Kia among them.

### 2026-12-27 — My picks and the sign-in fix (branch `job/my-picks`)
- **From**: Patrick: "There is no button to add to favourites or to my pick". One list was built, not two.
- **Live table**: `mosee_user_picks` was created on 2026-12-27 with the website's own login (`mosee_app`), before the push. Released without Astra's check of the final version, on Patrick's word.
- **Where**: `web/src/lib/use-my-picks.ts` (one shared copy), `components/PickButton.tsx`, `app/picks/MyPicks.tsx`, `/api/my-picks`.
- **Keep**: in the store, `wanted` (taps) sits on top of `confirmed` (the server's list) until a save is answered; `tests/my-picks.test.mjs` pins the timing cases. Nothing under `web/src/app/api/auth/` may use an address next-auth needs (`tests/auth-routes.test.mjs`).
- **Warning**: the Supabase tool in Claude Code is connected to a different project, not MOSEE. Do not create MOSEE tables through it.

### 2026-12-27 — Engine tests on GitHub (branch `job/engine-checks`)
- **From**: Patrick: "track down the failing engine tests before tonight's refresh".
- **Cause**: GitHub installs the newest yfinance (1.9.0), the Mac has 1.2.0. The new one asks again in pieces after a failed statement request.
- **Where**: `_ask_for_statements_once` in `MOSEE/sources.py`. Two of its tests skip on 1.2.0, so run them on Python 3.11 with the newest yfinance.
- **Next**: fix the package versions so GitHub, Vercel and the Mac match. Not started; Patrick has not ruled on it.

### 2026-12-27 — Debt check, and why nothing is close to a buy (branch `job/debt-check`)
- **From**: Patrick: "the home page shows closest to a buy but they are all very far from buys". The list itself was replaced the same day by "Best 5-year return".
- **Done**: net cash passes the debt check. See PROGRESS.
- **Finding 1, not changed**: 571 of the 668 good companies with a value have under 6 years of accounts, so they can never be more than WATCHLIST. Nearly all are outside the US, where Yahoo gives 4 years. Closest on price among them: Jet2 (15%), Yalla (19%), 0151.HK (20%), Kia (23%), Betsson (28%), Toyo Tire (28%).
- **Finding 2, not changed**: the buy price is the lowest credible cautious value less 30% to 50%. For the middle good company that is 24c per euro of middle value; Patrick's own target is 50c.
- **Next**: finding 2 is settled by the 50c buy price above. Finding 1 is open.

### 2026-12-27 — "Best 5-year return" replaces "Closest to a buy" (branch `job/best-returns`)
- **From**: Patrick: "we are focusing a little bit too much on a small dip before buying". The old list ranked by how far the price had to fall (67% or more) and none of its 34 stocks reached his 20% a year.
- **Where**: `web/src/lib/best-returns.ts` (which stocks, what order), `web/src/components/BestReturns.tsx`. It reads the list Home already loads, so `getNearPicks` and its query are gone.
- **Keep**: proven and unproven stocks stay in separate groups. The highest returns are mostly thin data. The top group needs grade C or better (Patrick). REDUCE and SELL stocks are left out of both. The checks are `returnDoubts`, the same as the return filter.
- **Known**: "survival not proven" covers both a failed check and a missing figure; the list does not carry which. Returns above 40% a year are still blanked by the engine.

### 2026-12-27 — One set of filters (branch `job/filters`)
- **From**: Patrick: "we need to improve the filters for mosee". Agreed list built; details in `PROGRESS.md`.
- **Where**: meaning, counts and address in `web/src/lib/stock-filters.ts`; order in `stock-sort.ts`; page state in `use-stock-view.ts`; screen in `components/FilterBar.tsx`. Add a filter there, never on one page.
- **Keep**: `meetsMinimumReturn` and `meetsDoubler` give the same answers as before (`returnDoubts` holds the reasons). A new Yahoo industry needs a line in `sectors.ts`; a test fails if one is missing.
- **Known**: 6 of the 13 "Good and cheap" stocks are rated REDUCE. The MOSEE score uses the middle value, the rating the cautious one.

### 2026-12-27 — Missing Nordic, UK, Irish and German companies
- **From**: Patrick: "add the missing companies", for the weekly crashed-stock screen (it kept finding companies MOSEE did not hold).
- **Added**: 1,343 (UK 425, Sweden 384, Germany 146, Norway 142, Finland 115, Denmark 59, Ireland 13, rest offshore-registered with a home listing here). 7,049 old rows unchanged.
- **Rules**: `scripts/add_listings.py`. One ordinary share per company, EUR 20m market value or more, screened for funds, shells and copies of foreign shares. The screen is Yahoo's own details plus a short hand-checked list (`NOT_COMPANIES`), so an odd one may still slip through. German preference shares stay in when they are the listed line (STO3.DE), as VOW3.DE and HEN3.DE already do. Re-run it now and then to pick up new listings; it only adds.
- **Known gaps**: 112 listings where Yahoo holds no company details (nearly all investment trusts, but also Greencoat Renewables). First North and AIM companies often have thin figures and will come out as INSUFFICIENT DATA. No Icelandic exchange: Yahoo often has no krona rate for the day, and none of the 4 Icelandic stocks already held has ever been rated. Three renamed companies keep a dead old ticker beside the new one (PHNX.L, OSSR.CO, CGCBV.HE); the old ones have never had a rating. TBC Bank (TBCG.L) reports in Georgian lari, which the engine does not convert.
- **Next**: the crash shortlist that feeds the Monday research task.

### 2026-12-27 — New MOSEE score
- **From**: Patrick: "0 is the most overvalued stock. 1 is priced correctly. 2 is worth 2e but selling for 1e. 10 worth 10e selling for 1e", and MOSEE must stay margin of safety x earnings to equity.
- **Formula**: sqrt((middle value / price) x (earnings_equity x 15)). Price is in both halves, so the square root makes half the price exactly double the score. 15 is the engine's own starting multiple.
- **Where**: `web/src/types/mosee.ts` only. The engine still tests the old-scale score on the cautious value (limit 0.05, shown as 0.87); `plainMoseeText` converts its stored notes on display.
- **Finding**: the rating uses the cautious value and then wants the price 30% below it, so a stock needs a cautious value of about 1.43 times its price. That is part of why nothing is rated BUY. Not changed.
- **Next**: missing Nordic, UK and German small companies, then the crash shortlist that feeds the Monday research task.

### 2026-12-27 — Insurers valued, share splits held, every ticker accepted
- **Insurers** (`f987dd9`, `plans/PLAN-insurer-valuation.md`, `reports/INSURER-VALUATION-BEFORE-AFTER-2026-12-27.md`): value = book x ten-year return on equity. 21 of 168 qualify; the rest say why not. Always WATCHLIST, no buy price, left out of every list. Berkshire $241 / $375 / $461. The others update as the refresh reaches them.
- **Split guard** (`plans/MINI-split-guard.md`, `MOSEE/splits.py`): Yahoo re-bases the price on the morning of a split, the share count days later. Such a stock is skipped, keeps its last rating, and is retried every night for 30 days. Known limits are in the plan.
- **Tickers**: one rule (`web/src/lib/ticker.ts`, `TICKER_PATTERN`) accepts or refuses, never alters. `M&M.NS` had also been asked for as "M" (Macy's) at the backup source, FMP.
- **Read-only incident, cause and end**: the script was this session's lookup script, which used `SET default_transaction_read_only` on port 6543. One connection was still stuck hours after the first reset; it was reset too and three checks found none.
- **Open**: insurers' quality grade uses factory measures (Berkshire F). Compare share counts with the last analysis before a split, which would settle ADRs and share classes. Astra's guess, not confirmed: the Re-Analyse error may run off a phone screen.

### 2026-12-27 — Wrong currencies and missing profits (`a11cc09`, `bda60fd`)
- **From**: Patrick's screenshot of HCLTECH.NS, 22 Dec: rupee accounts read as dollars, +3604% margin of safety.
- **Currency**: Yahoo's company-level currency is sometimes wrong, so the tag on each figure decides. Unverified or conflicting currency means the stock is skipped, not saved. 20 wrong or mixed stocks re-run.
- **Missing profit**: Yahoo often has a new year's EPS before its profit. Profit = EPS x average shares, only if the same sum matches last year within 5% (97% of 13,988 past years do). It caps the rating at WATCHLIST, can lower normal earnings but never raise them, and is never stored as reported. quant-reviewer APPROVED, Astra PASS.
- **Known limit**: EPS cannot show a one-off gain that hides a fall in profit. The stock is still capped and labelled.
- **Stored history**: 174 of 207 mislabelled rows corrected, each checked against Yahoo's own tag and figures. 33 rows (mostly the oldest year) were left, because Yahoo no longer shows enough to prove them; the engine ignores them. Originals: `~/mosee-lanes/history-currency-backup-2026-12-27.json`.
- **Re-run**: all 73 stocks with such a year saved on `eps-profit-1`; 61 now use a worked-out profit, 0 are BUY-side, 20 buy prices moved by more than 5% (CPG.L SELL $2.05 to REDUCE $6.12).
- **Partial saves**: DOX, AVON.L, EARN, PLG and TRX were saved while this Mac's internet was dropping, so a source is missing. Their ratings did not change. Re-run them on a steady connection, or let the refresh replace them.
- **Fixed afterwards**: a rating is no longer saved when a source could not be reached (`MOSEE/sources.py`). Dropped connections are retried twice; if one still fails, the old rating stays and the stock is still due. Astra reviewed it four times: 15 faults fixed. It found no route left to a rating from partial data. Known and left: repeated "slow down" answers from Yahoo can outlast the live 120 s limit; nothing is saved and the run row clears itself in 3 minutes.
- **Found (2), fixed the same day**: Re-Analyse refused 285 stocks. See the handoff above.
### 2026-12-27 — MOSEE as a phone app, and production fixes (`8d5f075`, `df41dc8`, live)
- **What it is**: an installable web app (PWA). On a phone: browser menu or Share button, then "Add to Home Screen". No app store. Plan and measurements: `plans/completed/MINI-mobile-app.md`.
- **One stock list**: `getStockList()` in `db.ts` replaced four list queries. Pages render 50 rows; `/api/stocks` sends the rest once, by column, and `use-stock-list.ts` shares it between pages and search. Filters and sorting stay locked until the full list is in, because results from part of it mislead. Figures are never rounded on the way.
- **Phone layout**: below 1280px the menu is a tab bar (`SiteNav.tsx`); below 768px tables become rows (`StockRowCard.tsx`).
- **Offline**: `public/sw.js` only shows a "No connection" page. Do not make it store prices, ratings or Wealth Tree pages.
- **Read-only incident**: at 02:25 UTC the live site could not save. A script on this Mac had read the database through the website's pool (port 6543) with a session-wide read-only setting, which stayed on the shared connection. It was reset at about 02:29. `pg.ts` now repeats a refused write in a read-write transaction. **Scripts must use port 5432, or set read-only per transaction.**
- **Failure behaviour changed**: with a database configured, a list page that cannot load its data throws (`page-error.ts`). A failed rebuild keeps the last good page, and a failed build keeps the last good deployment.
- **Open**: `CRON_SECRET`, `GITHUB_REPO` and `GITHUB_DISPATCH_TOKEN` are still missing in Vercel, so "Update now" on Picks cannot work live. Sign-in has no limit on password attempts. Not yet tried on a real phone.
### 2026-12-27 — Search by name, "Closest to a buy", fresh list pages (branch `job/search-and-picks`)
- **From**: Patrick's screen recording of the live site, 27 Dec 01:56.
- **Search**: the universe file had no names, so every analysis stored the ticker as the company name. `scripts/add_company_names.py` filled a `name` column (6,216 of 7,049; the rest have no Yahoo quote). `web/src/lib/company-names.ts` fills it on read, so stored rows were not touched. One search (`web/src/lib/search.ts`) serves all five boxes and forgives small typos.
- **Home** *(replaced the same day by "Best 5-year return")*: `getNearPicks` lists good companies that fail on price alone. It must keep excluding unknown or negative earnings, short history and unproven survival: the cheapest-looking stocks are mostly bad data.
- **Stale pages**: list pages rebuild on a visit after 5 minutes (was 1 hour), and `market-refresh.yml` opens them after each run.
- **Price chart**: labelled in the trading currency. It showed reais, yen and pence prices as "$".
- **Wrong numbers, fixed**: BOSCHLTD.NS (split on the day it was analysed) re-run, now REDUCE.
- **Open, Patrick to decide**: which "better graphs" he wants.
### 2026-12-22 — Re-Analyse works on the live site
- **How**: the website's `/api/analyze/[ticker]` checks the user is signed in, then calls a second Vercel project, `mosee-analysis` (repo root, `api/analyze.py`, packages in `api/requirements.txt`), with a shared key. That project runs the same `scripts/run_on_demand.py` engine and saves to Supabase. It deploys from `main` on push, so it always runs the committed engine.
- **Settings**: `ANALYSIS_SERVICE_KEY` in both projects, `ANALYSIS_SERVICE_URL` in `mosee`, `POSTGRES_URL` in `mosee-analysis`. **If the database password changes, change it in both projects.**
- **Limits**: one run per stock and three at once, held in `mosee_analysis_runs` (`claim_on_demand_run`). A run killed part-way is marked failed by the next claim (`b1816a6`). A failed save now reports an error instead of "Updated!".
- **Measured**: 9-18 s a stock, 306 MB of a 500 MB limit. The nightly refresh stays on GitHub.
- **Not covered**: stocks with no saved analysis still show "not available" on the live site, because `/api/preview` needs Python too.

### 2026-12-22 (morning) — Missing-interest rule and backup-refresh fix
- **Shipped**: Change 2 of `plans/PLAN-steady-growth-and-inferred-interest.md` (stamp `interest-cover-1`). quant-reviewer APPROVED. On 60 frozen stocks no verdict changed; AAPL, CPRT, ALGN and EPAM go from survival unknown to pass.
- **On hold**: Change 1 (steady growers), complete and approved on `job/steady-growth` (`ef26913`). It released 1 of 40 stocks (MEDP, REDUCE), so the advice is to hold it; Patrick has not ruled on that yet. Do not delete that lane.
- **Backup refresh**: `getLatestRun` now ignores debug runs; the 5-stock test of 21 Dec would have made the website's midday check skip a missed day. **It still cannot start anything** until Patrick sets `CRON_SECRET`, `GITHUB_REPO` and `GITHUB_DISPATCH_TOKEN` in Vercel and redeploys (live route returned 503 on 2026-12-22).
- **First nightly refresh** started 07:38 UTC, 6 hours late, on `trust-phase6`. JPM shows "Not valued" live. Early pace is about 1,100 stocks a night, so 6-7 nights for the universe. The next run uses `interest-cover-1`.
- **Old ratings labelled**: a rating whose run has no methodology stamp, or a `bagger` one, shows as "Old rules, awaiting refresh" with its advice removed, on every page, in search and in the PDF. It is done on read (`IS_OLD_RULES` in `web/src/lib/db.ts`, `hideOldRating` in `web/src/types/mosee.ts`); stored rows are untouched. The label clears by itself as stocks refresh. `METHODOLOGY_VERSION` moved to `MOSEE/constants.py`, and single-stock runs now write it.
- **Next**: check the finished run; then make every page show the same number.

### 2026-12-22 — Trust the number: live (`235cf17`, pushed, Vercel READY)
- **Shipped**: `plans/PLAN-trust-the-number.md` phases 1-6 plus every quant condition. quant-reviewer APPROVED each gated phase and the final result. 339 Python tests, tsc, next build, web tests and eslint pass. Methodology stamp is `trust-phase6`.
- **What it does**: missing figures stay unknown; banks, insurers and property are not valued; one 10% rate; cautious value is the lowest credible method; normal earnings over 10 years (fallback mean 5); one-off gains and discontinued profits removed; survival checks (pass/fail/unknown) before any BUY.
- **Before/after**: `reports/TRUST-THE-NUMBER-BEFORE-AFTER-2026-12-21.md`. All 20 live BUY-side verdicts lose BUY. Most blocks are missing data (non-US history, Japanese capex), not bad results.
- **Rows in the database are still from the old engine** until the 01:23 UTC refresh rewrites them. Until then the Doubler and minimum-return filters are empty (they fail closed without `return_screen`). After the refresh, check: JPM shows "Not valued", the screener loads, and the refresh run finished without errors.
- **Decided by Patrick 2026-12-22**: (1) YES, allow BUY when a normal-earnings refusal is only steady growth, valued on the lower of latest and five-year mean (council + quant-reviewer before build); (2) YES, Apple-style missing interest line passes if EBIT >= 25% of total debt; (3) Toyota stays research only; (4) YES, price up a deeper non-US history source (European/Japanese).
- **Live data is stale**: last full run 2026-10-01 (old engine). market-refresh.yml is active; first scheduled run 2026-12-22 01:23 UTC; rolling, so ~5 nights to cover the 7,049-stock universe on `trust-phase6`. Live GOOGL multi-class share check still owed. Frozen inputs in `~/mosee-lanes/frozen-2026-12-21/`; build lane `~/mosee-lanes/trust-the-number` can be removed once the refresh checks pass.

### 2026-12-21 (evening) — Database moved from Neon to Supabase
- **Where**: Supabase project `MOSEE` (`keukcglulxmrlygcawxy`, eu-west-1, Pro, 8 GB disk). Neon Free was capped at 0.5 GB, too small for the daily refresh. All 17 tables copied; every row checksum matched. Neon is untouched, as a backup; do not write to it.
- **Connection**: login `mosee_app` through the shared pooler `aws-1-eu-west-1.pooler.supabase.com` (6543 website, 5432 Python). It owns the tables. The public API roles have no access; row security is on for all tables with no policies. Never create tables as `postgres`: that would expose them to the public API.
- **Web**: `@vercel/postgres` (Neon-only) replaced by `pg` behind `web/src/lib/pg.ts`. `middleware.ts` became `proxy.ts` because `pg` cannot run on the Edge runtime; do not rename it back.
- **Refresh**: `MOSEE_DB_LIMIT_MB` now defaults to 6000. The GitHub secret `POSTGRES_URL` must hold the Supabase address (port 5432) before the 01:23 UTC run. This replaces the "upgrade Neon" to-do below.

### 2026-12-21 — Automatic daily refresh of all 7,049 stocks, prices now stored
- **Why it stopped**: GitHub disabled `weekly-analysis.yml` after 60 quiet days (last run 2026-10-01). The Vercel backup cron never worked: `CRON_SECRET`, `GITHUB_REPO`, `GITHUB_DISPATCH_TOKEN` are unset.
- **Built**: `market-refresh.yml` (new filename, so GitHub treats it as a new, enabled workflow) runs daily; each run does the stocks that are due, longest-waiting first, for up to 5h, then stops. Every stock every 28 days (`MOSEE_REFRESH_DAYS`). First full pass is about 5 days at ~10s a stock. Replaces PLAN-universe-coverage's chained-jobs design.
- **Stored now**: `mosee_price_history` (15 years of daily closes and volume; the data was already being downloaded and thrown away) and `mosee_ticker_status` (refresh ledger; failed symbols retried after 1, 7, 28, then 90 days). 17 currencies added, so ~450 skipped stocks are analysed. TRY/ARS/RUB: data stored, no verdict.
- **Bug fixed in the uncommitted August work**: `get_stock_data` adjusted for splits a second time (Yahoo's Close is already split-adjusted), so NVDA's Jan 2023 close read 1.43, not 14.31. That skewed drawdowns, the sparkline and Market MoS for every stock with a split in its window; the drawdown readings quoted in the 2026-08-31 entry need re-checking for such stocks. 52-week high/low are now in USD on every path (were pence/fils beside a USD price).
- **Database limit**: Neon Free is 0.5 GB. A full first pass needs ~0.65 GB on top of what is there, then ~0.2 GB per 28 days. Runs stop at 90% of `MOSEE_DB_LIMIT_MB` (repo variable, default 512) because a full database would also break the website's own writes.
- **Still to do (Patrick)**: upgrade Neon and set `MOSEE_DB_LIMIT_MB`; add the three Vercel env vars.

### 2026-12-21 — Website live at https://mosee.vercel.app (branch `job/go-live`, since merged into main)
- Deployed with the Vercel CLI from the worktree `~/mosee-lanes/go-live` (3 commits on top of `ede00aa`). **Merge `job/go-live` into main before the next push to main**: Vercel auto-deploys main, and main without it fails again (/picks was 31.6 MB vs the 19 MB limit).
- Changed: narrow list queries + "Show more" on picks/screener; invite-only signup (`SIGNUP_INVITE_CODE`, D3 done, Google cannot create accounts); knowledge base needs sign-in; login redirect limited to same-site paths; Python-backed routes return a clear 503 on Vercel; Next 16.5.3 + `npm audit` at 0.
- Vercel production env gained `NEXTAUTH_SECRET` and `SIGNUP_INVITE_CODE`. Only the production domain is public; other deployments stay behind Vercel login.
- Not live: the uncommitted Quality Capitulation work (its `mosee_qc_assessments` table does not exist in the live DB yet).
- Open: GitHub disabled `weekly-analysis.yml` for inactivity (last run 2026-10-01, data stale); D1 credentials still unrotated; `CRON_SECRET`/`GITHUB_DISPATCH_TOKEN` unset, so the site's Deep Dive button cannot start a run.

### 2026-08-31 (later) — QC narrative layer built (the reserved 10 points), replacing planned Phase 4
- Patrick asked what Phase 4 contained; the honest answer was that the planned AI version is **10-K only, therefore US-only** (`edgar_fetcher.py:181`), so it would have unlocked `qc_total` for INTC and no European name — while automating the one judgement that is the actual edge. Built the **manual path** instead: no model spend, works everywhere, keeps the judgement with the owner.
- **New**: `MOSEE/qc_assessment.py` (validation + scoring + staleness), table `mosee_qc_assessments` **dual-stack** (`db_client.py` save/get/history + `db.ts` `getQCAssessment` + `types/mosee.ts`), authed route `web/src/app/api/qc-assessment/[ticker]/route.ts` (session gate per FIXED-REGISTRY), `NarrativeAssessment.tsx` form on the Capitulation tab, `scripts/record_qc_assessment.py` CLI, and `tests/test_qc_assessment.py`.
- **How it scores**: three written answers (stages 3, 4, 7) + verdict + conviction. TEMPORARY 10/7.5/5 by conviction; UNCERTAIN 4/3/2; **PERMANENT = 0 and excludes the candidate**. Answers under 40 chars are refused — that validation is what stops a 100-point score being typed rather than earned.
- **Two staleness rules**, both returning `qc_total` to NULL: **time** (12 months) and **situation** (drawdown drift > 15 points). A thesis written at -55% is not a thesis about the same company at -80%.
- Assessments live on their own table keyed by ticker+date, so they **survive re-analysis** and keep their history; `qc_mechanical` is never touched by the narrative leg (test-pinned).
- Verified end-to-end: no assessment -> 63.8/90 `qc_total=None`; one-word answers -> refused; real assessment -> 73.8/100 with mechanical unchanged; 2-year-old -> stale; drawdown moved 20%->60% -> refused; PERMANENT -> excluded.
- Checks: **155 tests green** (133 -> 155), compileall OK, tsc OK, next build OK (route registered), eslint unchanged at 30 errors/11 warnings. Dual-stack parity verified across all four files. Still **nothing committed**.

### 2026-08-31 — Quality Capitulation screen built (Phases 0-3 + 5); NOT committed
- **Phase 0 council consult ran** (Buffett, Munger, Fisher, Lopez de Prado, Actuary, Data Engineer in parallel) and **materially reshaped the design** before code: leg weights moved from the plan's 25/25/15/15/10 to **quality 25 / valuation 18 / capitulation 12 / resilience 15 / balance sheet 20**; solvency became a **multiplier** rather than an additive leg; the drawdown band became a **plateau** (rising to 50%, flat to 70%, zero by 85%) instead of monotonic; M1 now restores operating leverage only and **never normalises gross margin** (Buffett's Kodak test); M2 became a **pre-decline median** instead of a peak-picker, with a revenue-continuity void.
- **Two pre-existing production bugs found and fixed.** (1) `yf.download` has defaulted `auto_adjust=True` since yfinance 0.2.51, so every historical close was **dividend-back-adjusted** — measured: KO's Jan-2015 close read 29.39 instead of 42.14, a **30% understatement** that silently corrupted any drawdown-from-a-high, worst for high-yielding names. Now `auto_adjust=False` + a split-only re-adjustment. (2) `convert_dataframe_to_usd` multiplied **every** row by the FX rate including **share counts**; harmless to trend consumers (ratios cancel) but wrong for anything computing `price x shares`. Non-monetary rows are now exempt.
- **DEPTH MEASURED, not assumed** (three council members flagged the plan's premise as possibly folklore): INTC 19-20 years via SEC EDGAR; **DGE.L / TEP.PA / RI.PA / EDEN.PA / SAP.DE / AZN.L / 7203.T all return exactly 4 years of EBIT**. Yahoo Timeseries runs and still returns 5. G4 is CONFIRMED. **Without an FMP key the screen is in practice US-only** — European names are honestly refused, not scored.
- **Live reads**: INTC excluded (probable structural decline — revenue below window start, gross margin durably eroded, 3y FCF **-34.9bn**); TEP.PA -82% drawdown over 14.9y but 4y EBIT -> refused; DGE.L -58% -> refused; KO scored 26.9/90 Reject, flagged PEAK EARNINGS (1.9x normal) and DIVIDEND TRAP.
- **quant-reviewer BLOCKED then satisfied**: caught that the share-count FX fix and `capitulation.py`'s un-conversion contradicted each other — and that the FX-invariance test passed only because its fixture encoded the old buggy behaviour. Fixed + pinned with a hand-computed JPY regression test. Also applied: coverage floor (>=60 of 90 assessable before a band), freshness points gated on an actual drawdown (KO 29.1 -> 26.9), dividend-trap flag on negative FCF, defensive year sort, current EV now uses the latest balance sheet.
- **Verdict-neutral by construction**: QC runs after `generate_mosee_intelligence` returns. `mosee_intelligence.py`, `composite_score.py`, `business_quality.py`, `confidence.py`, `valuation_range.py` have zero diff. Declared side effect: `Market MoS`/`Market MOSEE` move (window 5.7y->15y + the adjustment fix); no DB column, no verdict, no web surface reads them.
- Checks: **133 tests green** (55 -> 133), compileall OK, tsc OK, next build OK, eslint unchanged at its pre-existing 30 errors/11 warnings.
- **Phase 4 (AI narrative layer) NOT built** — gated on `PLAN-qualitative-moat.md` + model spend, and the EDGAR path is 10-K-only so it would unlock `qc_total` for INTC and no European name. Left out deliberately.
- **Nothing committed.** Registry entries not yet added (Pillar 2 needs Patrick's approval). Open decisions for Patrick: OQ1 (the 90/100 split — implemented as recommended), the 3-of-3 structural-decline rule that currently rejects INTC, and whether to accept the outcomes UNIQUE-constraint swap (safe + idempotent, table currently empty).

*(Wrap-up Pillar 4 appends detailed session summaries here, newest on top. The RESUME POINT block above is rewritten each session — it is the 5-bullet TL;DR the next session reads first.)*

### 2026-07-22 (later) — Methodology Phase 2 shipped: quality/cheapness split
- **The circularity is dead**: `business_quality.py` (8 price-free dimensions, weights sum 1.0) now drives is_quality/quality_multiple/quality_adj/range-width/confidence-bonus; composite retained as a separate labeled score. Severance proof pinned (±30% price perturbation → delta exactly 0). Growth fixes landed in-phase (regression CAGR, asymmetric consistency, per-share growth).
- **Frozen-12 before/after** (`reports/before-after/PHASE-2-bagger-2026-07-22.md`): compounder quality up 15-28pts (MSFT 50→79, AAPL 36→59, AZO 29→55); MSFT/AZN.L SELL→REDUCE via the ≥65 quality band (intended); banks stayed WATCHLIST; PRME/UA stayed INSUFFICIENT DATA after the quant's blocker fix.
- **Quant gate caught a real defect**: the quality bonus made INSUFFICIENT DATA structurally unreachable for single-method tickers (empty-input quality floor 38.65 guaranteed Gate-1 passage). Fixed: bonus requires ≥ MIN_VALUATION_METHODS (one definition, hoisted to valuation_range.py). **Supersedes Phase 1's "single-method → HOLD" prediction — ALL single-method tickers now read INSUFFICIENT DATA (strictly more honest).**
- **⚠️ MIXED-SEMANTICS WINDOW OPEN (Karen R3 — phase NOT CLOSED)**: DB `quality_score`/`quality_grade` are semantically mixed (old composite rows + new business-quality rows) until a **full universe re-run on a DB-connected machine**. Until then `getIndustryPeers`, the StockDashboard A+/A filter, and the doubler screen's quality≥65 are NOT trusted for cross-ticker comparison. CLOSE requires the re-run (or a dated waiver) recorded here.
- Also this session: trailing-NaN close fix (`cbecc12`) — European tickers no longer silently vanish when Yahoo appends a placeholder row. Registry +5 (Phase 2 invariants). 55 tests green.

### 2026-07-22 — Paranoid execution: methodology Phase 1 + universe Phase 1 shipped (`ef7ae7f`, `31fa08e`)
- **Methodology Phase 1 (missing-data honesty)**, full paranoid pipeline: analysis venv built (`.venv-analysis`, gitignored — no pandas env existed here); BEFORE snapshot on 17 live candidates → frozen 12-ticker sample (recorded above); builder (8 tasks) → 34 unit tests → AFTER snapshot → artifact `reports/before-after/PHASE-1-bagger-2026-07-21.md` (JPM/USB SELL→WATCHLIST exactly as predicted, conf 95→83; AZO quality 27.1→29.0 honest read; 5 controls clean; zero unexplained flips) → quant APPROVED WITH CONDITIONS (caught a +50% book-leg inflation from missing equity — fixed, test-pinned) → validator VALIDATED. Registry +7.
- **Universe Phase 1 (full-market semantics + pin)**: builder crashed twice (watchdog + API error) → Jimmy finished directly per escalation rules → reviewer APPROVED WITH COMMENTS (3 hardening items applied: constant-copy returns, shared `apply_universe_filters`, rowcount-honest migration). Bare `MOSEE_FULL=1` → all 7,049; cron/default dispatches pinned to exactly 1,035 (verified on all 4 dispatch routes; test-pinned vs the real CSV). Cap taxonomy unified (CSV scheme canonical; `migrate_cap_sizes.py` dry-run/apply for legacy DB rows). Registry +4.
- Suite: 39 tests green, compile + tsc green. Baseline meta-finding recorded: in 17 live candidates nothing scored within 2pts of quality 65 or near 0.70 MoS (score compression, per committee diagnosis); every quality compounder was verdict SELL pre-Phase-2 (the winner-ejector, live).
- Commits: `ef7ae7f` (methodology P1), `31fa08e` (universe P1), + docs. Not pushed.

### 2026-07-21 — Bagger program: 6-agent review → Phase 0 fixes + validation schema + 2 Ready plans (`aab7eb8`, `d52936d`)
- Patrick's ask: make MOSEE robust across the whole universe and find 2-10 baggers; clarified mid-session to **100%/5yr doubles at 50c/€, hold until death** (Irish CGT), quality via scuttlebutt — saved to memory (`patrick-investment-goal`).
- Review: 6 parallel agents (investment committee Buffett/Munger/Fisher/LdP + quant-reviewer + pipeline reviewer) → `reports/UNIVERSE-BAGGER-REVIEW-2026-07-21.md`. Headlines: quality score ~half cheapness (price-circularity = falling-knife magnet + winner-ejector); missing-data-as-good-data cluster (bank fabricated zeros, scuttlebutt D/E 35/35 inversion, sign-flipped loss-maker growth); universe blocked twice (1,035/7,049 by config; 29h vs 6h Actions cap); committee 4/4 against a +100% sell rule; A+→AVOID display bug (Jimmy-verified).
- Shipped `aab7eb8` (Phase 0 engine batch, gates: verifier GREEN + quant APPROVED w/ one condition Jimmy applied) and `d52936d` (verdict-outcomes validation schema dual-stack + marking job + cron, db-engineer PARITY PASS; LdP's prospective loop — the honest status until ~2029 is "unvalidated").
- Plans (all Karen-gated, 2 cycles each, both APPROVED at rev 2): `PLAN-universe-coverage.md` **Ready** (Karen caught a production landmine: cron already runs MOSEE_FULL=1 — now pinned to 1,035 until Stage D), `PLAN-bagger-methodology.md` **Ready** (Karen caught the composite-range discount-rate transmission + outcomes-cohort pollution → methodology version stamps), `PLAN-qualitative-moat.md` stub (gated), `PLAN-verdict-outcomes.md` Implemented.
- FIXED-REGISTRY: +8 entries (all Patrick-approved) + scuttlebutt amendment approved (may feed business quality, failure-tolerance survives). ROADMAP: bagger program rows added; D1 security escalated (still blocked on Patrick).
- Commit-only (no push, Patrick's choice). Concurrent session's `PLAN-cheaper-universe-data.md` (Ready) + quant pre-commit report committed alongside in the docs commit.

### 2026-06-12 — Fuzzy search, interpreter fix, DB migration, history depth (`c6ce554`, `209c1f6`)
- Fuzzy search: `enableFuzzyQuery` on the Yahoo endpoint — "evenplay" → EVPL.L (verified; zero results without it).
- "Could not find stock data" root-caused: preview/ai-analysis/knowledge-base spawned bare `python` (dev shell's .venv lacks yfinance). New `web/src/lib/python.ts` `moseePython()` (MOSEE_PYTHON → venv311 → python) used by all 4 spawn routes.
- "Analysis complete but not loading" root-caused: DB missing `implied_annual_return` column — migration ships in `db_client.init_database()` but never ran (weekly run broken). Applied idempotent init; EVPL.L analysis saved (verdict REDUCE / C / HIGH). Reminder: on-demand path still writes NULL implied_annual_return (plan task 2.1).
- History depth (Patrick: "4 years is not good enough"): scout found the extended-history fetch is a depth no-op AND its success gating skipped SEC EDGAR (20yr US). Fixed: depth-driven source chain (stack sources while <10yr), 2 retries on timeouts, never-cache-failures, confidence depth = max of three statements (+ per-statement detail keys; `cash_flow_years` string key preserved — see FIXED-REGISTRY), FMP currency-stitch guard. Verified live: KO 5yr→20yr; EVPL.L clean at 5yr with honest log. Verifier GREEN; quant APPROVED (2 conditions closed).
- Decisions: FMP Starter approved (~$25/mo) for non-US depth — Patrick to sign up; key goes in `web/.env.local` (`FMP_API_KEY=`) + GitHub secret `FMP_API_KEY` (workflow wiring added, uncommitted). FIXED-REGISTRY +3 entries (depth chain, currency guard, confidence depth). Commits approved; not pushed.

### 2026-06-12 — Ticker name search + keyless FX shipped (`05f2c1c`, `249579e`)
- Patrick's asks: "search everplay → not found" and "build currency exchange without an API". Pipeline: context-scout → 2 parallel feature-builders (both died on ECONNRESET mid-task; completion builder found and fixed a NameError landmine the dropped FX builder left — undefined helpers called in `get_exchange_rate_to_usd`) → verifier GREEN → quant-reviewer APPROVED (2 conditions closed: None guards in convert helpers; ZAc cents divisor live-validated vs NPN/AGL/SOL.JO).
- Search: `/api/ticker-search` (keyless Yahoo search endpoint, server-side fetch, Vercel-safe) + debounced "Market search" section in CommandPalette; "everplay" resolves to EVPL.L and flows into the existing suffix-safe analyze path.
- FX: yfinance `{CCY}USD=X` is now the only FX source — rate-limited, 6h TTL, None-on-failure end-to-end (on-demand path previously crashed on None). `run_mosee.py` (leaked key) and legacy `convert_currency` deleted; forex-python dropped from requirements/setup.
- FIXED-REGISTRY: +1 entry (FX never-fabricate contract), Patrick-approved. Lint debt 29 → 30 (one accepted set-state-in-effect, noted on ROADMAP). Commits approved by Patrick; not pushed.
- Decisions this session: D2 = revert conservative leg to `min()` now, range-position verdict model later (plan task 3.8, winner = price below credible floor); D3 = invite code.

### 2026-06-12 — Wealth education layer shipped (`0267b6f`)
- Full Jimmy pipeline on Patrick's ask "plan, execute and test the entire wealth section… applying education from core books and the investing gurus": context-scout → planner → Karen (APPROVED) → 3 build phases → verifier (tsc/eslint/build all green, 48/48 pages) → tester (10/11 criteria full live pass; #6 substance-pass — 307 vs 401 is pre-existing middleware) → reviewer (approved, 4 P2s → 3 fixed, 1 accepted) → validator (VALIDATED).
- Shipped: `wealth-education.ts` typed registry (8 books, 48 teachings, 11 topics, quote/paraphrase honesty flags + integrity assertion); TeachingCard (UTC-deterministic, hydration-safe) on all 8 tool pages; Learn Library (8 book pages, `generateStaticParams`, KB bridge link); "What the Gurus Say" on cure pages; Skills page + sidebar + DELETE endpoint; debt-payoff calculator tab (surfaces 400); net-worth auto-snapshot with confirm; cure_scores 5/6/7 → `number | null` with "Not tracked" UI and null-excluded averages.
- Zero schema changes (query-only against existing `wt_*` tables — dual-stack rule untouched); cures 1–4 byte-identical (regression-verified).
- FIXED-REGISTRY: 4 new entries (honest cure scores, UTC dayOfYear, cure-5 clamp, Total Repaid from schedule), all Patrick-approved.
- Not pushed. Overnight session's STATUS/ROADMAP edits + report/plan deliberately left uncommitted (STATUS names exact credential-leak locations — don't bake into history before D1 rotation).

### 2026-06-12 — Overnight 9-agent deep dive (plan & review session, no code changed)
- Ran full audit (quant-reviewer, reviewer, drift-detector) + investment committee (Buffett, Munger, Fisher, Lopez de Prado) + data-source research + UX review in parallel; synthesized to `reports/DEEP-DIVE-2026-06-12.md`.
- Wrote `plans/PLAN-world-class-mosee.md` — Karen BLOCKED rev 1 (evidence-clock contradiction, missing 0.4→0.5 dependency), revisions applied, **APPROVED rev 2, Status: Ready**.
- Headline findings: leaked credentials (public repo), silently-broken monthly run on main, contested conservative-leg methodology change in WIP (BLOCKED), FX bug on non-USD Market MoS, Doubler screen lacks quality/verdict gates (value-trap magnet), zero validation evidence — prospective logging loop prescribed, Finnhub/EDGAR-Form-4/FMP data phasing, weekly-diff-digest UX direction.
- ROADMAP: added P0 remediation row. Nothing committed (Patrick asleep; plan requires his D1–D4 decisions first).

### 2026-06-11 — Jimmy agent system installed + deep-dive work landed
- Built the Jimmy coordinator system (modeled on HortiTrack's): 11 dev agents in `.claude/agents/`, command reference in `.claude/jimmy-commands.md`, state files (this file, PROGRESS.md, ROADMAP.md, plans/, FIXED-REGISTRY.md). Council unchanged — Jimmy bridges to it for methodology judgment.
- First `jimmy wrap up` run verified and landed the pre-existing deep-dive work (`4fe67fd`): compileall ✓, tsc ✓, next build ✓, dual-stack parity ✓, cron/auth gating ✓, dispatch↔workflow input wiring ✓.
- **Pillar 1 catch**: bare `lib/` in .gitignore was silently untracking `web/src/lib/deep-dive.ts`, `auth-db.ts`, `wealth-tree-db.ts` — GitHub copy of the repo couldn't build. Fixed (`d5f7d4a`), registered in FIXED-REGISTRY.
- Registry: 1 entry added (root-anchored /lib/). Commits: `d5f7d4a`, `4fe67fd`, + Jimmy system commit. Pushed to main on Patrick's instruction.
