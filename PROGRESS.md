# MOSEE Progress Ledger

Sequential record of shipped work. Wrap-up Pillar 4 appends an entry whenever commits land in a session.

**Convention**: `## YYYY-MM-DD — Title`, newest on top, 5-10 bullets max per entry (commit SHAs + what shipped + plan link). Full detail lives in commit messages and plan files.

---

## 2027-01-01 — Quick answers on the stock page, and a better-informed FAF (live)

- **Why**: a review of the owner's 12 FAF chats (23 questions, $3.04). Most first questions were about the same few things: why it has fallen, what has changed since the accounts, what it does, whether it is really cheap, and "what if it earns X".
- **Quick answers**: a card on the Summary tab answers those from saved figures, for nothing. The newest results and the description come from company information Yahoo already sent and MOSEE threw away, so no extra request. It covers companies that report half-yearly.
- **Checked against FAF**: on Want Want, Nike, StealthGas and Vistry the card gives the same sales and profit changes FAF had looked up.
- **A wrong label**: "P/E" was the price over an average year's profit. FAF told the owner MOSEE's 68 for Fast Retailing looked wrong against Yahoo's 43. Both are right: 43 is on last year's profit. The label now says so, and the card shows all three.
- **FAF**: now gets the card's facts, five years of sales and profit, the share count and the Graham, Buffett, Lynch and Fisher tests. Before, it said it could see no sign of those tests. It no longer looks up what it has been told (it did in all 12 chats), and keeps to 120 words (it averaged about 165).
- **Asked again**: three of the same questions, 50 cents together, no look-ups, 103 to 121 words.
- **Ratings**: unchanged. The new figures are read after the rating is final.
- **Astra**: 9 faults at first, then 8 on the second look (2 left from the first), then 2 small ones in those fixes, then a pass. 7 of the 8 were fixed. The other, two share counts that disagree, happens on none of the 6,648 live ratings that have both. Among those fixed: a bank would have got a value from a multiple of its profit, and a company that broke even was called a loss-maker.
- **Where the $3.04 went**: $1.93 on reading pages for the first time, $0.50 on 50 searches, $0.32 on writing, $0.28 on re-reading the chat. One chat that opened whole annual reports cost $1.01.
- **Checked**: 1,107 Python and 202 web tests, build, and the card on four real stocks (one a bank) and one older rating at 1280 and 390 pixels, run through the real engine into a throwaway database.

## 2027-01-01 — Clearer stock pages, from Patrick's recording of 31 December (live)

- **Search**: NOV1 and other German broker codes find the company, in every search box and in the CSV import (always for a person to check there).
- **One measure**: "margin of safety 283%" is now "you pay 69.1c for each 1 of value", the same on every screen, with a buy range and how far the price must fall.
- **Two sets of rules**: 6,225 of 7,537 ratings are from before the 50c rule. The nightly refresh now takes those first.
- **Charts**: a price chart to slide along (1M to Max), and one clean bar chart for income, cash flow, balance sheet, dividends, buybacks and shares. Tap a year for its amounts.
- **Wrong figures fixed**: shares shown in dollars, years shown in dollars, method values outside their own range, and 0.0% dividends and buybacks on about 2,650 ratings saved without a market value (now N/A).
- No rating rule, score or valuation changed.
- **Checked**: 181 web and 1,088 Python tests, build, phone-width screens. Astra: 25 points at first, the real ones fixed and rechecked. Left: a value of $0.496 saved as $0.50 reads up to 1% cheap.

## 2026-12-27 — Picks no longer asks for progress non-stop (live)

- **What**: during a market update, every open Picks page asked for the progress again the moment each answer came back. Measured on a throwaway copy: 3,091 requests in 16 seconds. It now asks every 5 seconds, as intended. Found by Astra. `DeepDiveButton.tsx`.

## 2026-12-27 — Missing market values (live)

- **What**: 889 of 6,229 latest ratings had no market value, 732 of them from the 23 December refresh. Yahoo had listed the newest day without its price, and the market value was shares times that blank. All 889 had a share count and an older price. It now uses the last real close.
- **Why it matters**: without it there is no MOSEE score, payback time or earnings yield, and a loss-maker is not recognised as one.
- **Measured** with the real rating function on all 889, under today's rules: 56 ratings change. 17 go from HOLD to SELL or REDUCE, 5 from REDUCE to SELL, 1 from INSUFFICIENT DATA to SELL and 33 from HOLD to WATCHLIST. None becomes a buy. Quality scores and values do not move.
- **Checked by full replay** on frozen live data with the newest price blanked: 35 of 36 matched. The other (FGR.PA) had a newer price. With no blank, old and new code gave identical results.
- **Reviews**: quant-reviewer approved with conditions, all met. Astra: pass, no faults. No methodology version change.

## 2026-12-27 — Approval before anything that costs money, and private assessments (live)

- **Why**: anyone with the shared invite code could open an account and use up the month's FAF reports and chats.
- **Approval**: a new account can read MOSEE and keep its own picks and money. FAF reports, FAF chat, AI report analysis and Re-Analyse need Patrick's approval, given or taken away on the owner's page `/people`. It is read from the database on each request, so a removal works at once, and a check that fails refuses.
- **Added after**: writing an assessment and "Update now" on Picks need approval too. Astra looked at this and at the earlier fixes: 5 faults, 4 fixed (it has not seen those).
- **Assessments**: the written answers, and the email of whoever wrote them, went to every visitor. They now load for signed-in people only and the email is never sent. None had been saved, so nothing had been seen.
- **Checked**: 156 web and 1,081 Python tests, build, over 50 requests by five kinds of visitor against a throwaway database, and the screens in Chrome at phone and computer width.
- **Astra**: no way round the check and no missed AI route. 8 points, 5 fixed (it has not seen those fixes). Left: the public score's note still gives the verdict and conviction of an assessment, reading an unfinished FAF report moves it on within its own spending limit, and `access.test.mjs` reads the code instead of running it.

## 2026-12-27 — What the dividend pays, and the expected return counts it (live)

- **Why**: the yield shown was an average of past years (2,381 of 3,700 payers more than 10% off their latest year) and the growth was capped at +10% and -5%.
- **What**: a dividend section on the stock page and in the PDF: yield over 12 months, cover from profit and from cash, 5 and 10 year growth, its usual yield, and the yield on a price paid 10 years ago. It uses the payments per share that already came with each price download. One-off payments are left out of the yield. `ebdb852`.
- **Expected return** (`045f02b`): counts that yield instead of the old average, and nothing where the company has stopped paying or the accounts do not back up the payments. No rating, value or buy price changes.
- **Before and after**, every stock that could cross a line plus a random sample, 539 in all: 24 rise over 20% a year, 15 fall under it. For the Doubler's 14.87%, 25 and 25. None of the movers over 20% is rated a buy. One stock comes back under the 40% limit: MINERA.SN. An estimate from saved ratings: a fresh run moves the price part too (Mercedes 19.4%, not 21.2%).
- **Reviews**: quant-reviewer approved with two conditions, both met. Astra, three rounds, 27 faults. It has not seen the fixes for the last five.
- **Checked**: 1,081 Python tests, 154 web tests, build, and the rules run over 379 real payment records.

## 2026-12-27 — FAF as a chat bot on every page

- **Live**: `09e3ff6`.
- **What**: FAF's orb is at the top of every page and opens a chat beside it (over the whole screen on a phone), with recent chats, stop, copy and suggestions. The look is Herbie's from HortiTrack.
- **New for FAF**: chats about stocks without a report and about nothing in particular, and it can look up any company MOSEE has analysed.
- **Real chats** (throwaway database): four chats, seven questions, 22 cents together. The first answer to "should I buy it" leaned one way, so the instructions now forbid that. Asked again three ways, it did not lean.
- **Checked**: 154 web and 1065 Python tests, 22 server cases with a pretend Claude and a throwaway Postgres (two people, both limits, lost answers), 36 browser checks from 320 to 1440 pixels, and the table change rehearsed on an old table with a chat in it.
- **Astra**: looked twice. First 9 faults, 8 fixed, then 6 more, 4 fixed (its third look was not asked for). Among them: a question sent twice was paid for twice, and a late reply could show in the wrong chat. Left as it is: when a newer report arrives before the first question, FAF uses the newer one. Also left: a repeat of a question Claude refused is reported as sent until the next check, and a failed question joined to a long new one can be over the limit, which the page says.

## 2026-12-27 — The card's debt sign leaves out customers' money (live)

- **What**: the debt sign on the "weaker than it was" card counted money customers paid in advance as the company's own cash. Now an "OK" that depends on that money reads "Not known", and the card gives the years to repay without it. As in the rating's own check, it never makes the sign "worse".
- **Like with like**: each year's own balance sheet is used, on one basis (Yahoo's figure, or the most it could be). An earlier year with no figure keeps all its cash, the hardest comparison. A light debt in either recent year keeps the "OK", because "worse" takes two heavy years.
- **Saved**: `financial_statements.balance_sheet.customers_money`, one figure a year. No database column, no rating change.
- **Measured** on 4,898 stocks with a debt sign (1,330 more are not checked): 60 go from OK to not known, none to worse, and no headline changes. Of the 60, 33 would be worse without the money, 18 have no profit now to cover what is left, and 9 had none in their usual years. The card shows a second figure on 2,315 stocks. Jet2 stays OK: 0.2 years to repay without customers' money.
- **Limit**: without a reported figure the ceiling can hold other things, such as rebates owed, so "may be customers' money" is a maybe.
- **Reviews**: the first build changed 96, of which 40 came from gaps in the yearly figures. quant-reviewer blocked it for that. Astra found the same and two rounding faults. Second look: quant-reviewer approved with one condition, Astra found 2 small points. All fixed; neither has seen those last fixes.
- **Checked**: 1010 Python and 116 web tests, build.

## 2026-12-27 — Talk to FAF, and FAF in the PDF (live)

- **Live** (`cccbb7c`): table `mosee_faf_chats` added first, then the code. Checked signed out: the chat and report addresses ask for sign-in, the button shows, the PDF opens. Not checked signed in on the live site.
- **Chat** under FAF's report: ask anything about it. FAF answers from the report, looks up what is not there, links each fact and never says buy or sell. A link to a page FAF never saw is shown as "source not found" and cannot be tapped
- **PDF**: the report's section has every point, its source as a link, its quote, what FAF could not find and who to ring. Signed-in people only, as on the site
- **Real chat on Jet2** (throwaway database): two answers in 10 and 6 seconds, for 4 cents together. FAF disagreed with "2 billion in net cash, so surely it is safe?"
- **Checked**: 145 web tests (with the CSV upload), 17 cases against a pretend Claude and a throwaway Postgres (two people, two tabs, both limits, refused, lost and missing answers, a stopped chat), 14 browser checks at 390px and 1280px, the PDF read page by page
- **Astra**: 8 faults, then 7 smaller ones on the second look, all fixed (Astra has not seen the last fixes). Among them: FAF was told net cash still held customers' money after `own-cash-1` took it out, the PDF printed "⅓" as "13", a second person signing in on the same screen could still see the first one's chat, a monthly limit of 0 did not stop open chats, and two pages leaving the same finished chat started two new ones
- **Cost of reports so far**: $1.01 (Innoviva, live), and $0.50 and $1.14 in tests on Jet2. Patrick will ask FAF only before buying. About two thirds of the Innoviva cost was reading long pages

## 2026-12-27 — Upload a CSV from any broker

- **What**: My Money reads a broker's CSV, holdings or trades, by its column headings. The person sees every stock before it is saved, and can replace or add to what is there.
- **Finding the stock**: by ISIN, else by ticker and currency, else by name. The unsure ones start unticked, and so do splits, prices far off and more sold than bought.
- **Saving**: all or none, once only when sent twice, refused if a stock changed meanwhile. No database change.
- **Reviews**: Astra, four rounds, 24 points. It has not seen the last two small fixes.
- **Checked**: 141 web tests, build, route and browser tests on a throwaway database. Samples follow published layouts of Trading 212, DEGIRO, Interactive Brokers and Revolut, not real files. `d1200a3`.

## 2026-12-27 — Is the business weaker than it was? (live)

- **What**: a card on every stock page comparing the last two years of accounts with the company's own earlier years. Three signs: sales, profitability (operating margin, return on capital and gross margin, counted once because one cause moves all three) and debt. Both recent years must be worse, and two signs make "Weaker than its own past". What cannot be tested is "not known", never a pass.
- **A description, not a forecast**: it does not change any rating, and the past test below gives no reason to let it. The price plays no part.
- **Today**, on the saved accounts of 6,228 stocks: 496 weaker, 1,158 one sign, 2,403 no signs, 841 cannot tell, 1,330 not checked (banks, insurers, property, asset managers, lenders, exchanges).
- **Tested on the past** (each case sees only the years up to then; 171 weaker cases from 123 companies, 3,101 with no signs from 960). Three years on, average profit was under its usual level in 68% against 22%, with a loss year in 47% against 14%. **Much of that gap is the starting point**: weaker companies began at a median of -0.26 times their usual profit, the others at 1.48 times.
- **Compared like with like, it was not shown to predict a further fall**, but the groups are small and mixed:
  - Profit starting at 0 to half its usual level (35 weaker, 103 no signs): a loss year 23% against 42%, average profit under half of usual 34% against 38%.
  - Starting at 0.5 to 0.8 (21 weaker, 156 no signs): a loss year 14% against 19%, average profit under half of usual 38% against 19%.
  - 111 of the 171 weaker cases started at a loss. No company with no signs did, so they have nothing to be compared with.
- **Corrects** the first version of this entry, which gave the raw gap as if the check had predicted it.
- **Limits**: 124 of the 171 weaker cases are from 2020 to 2022. Only companies still listed are in the data, so failures are missing. Share prices afterwards were not tested. For 3,930 of the 4,057 stocks with a result, at least one sign has only two earlier years to compare with, and the card says so. Cyclical businesses (oil, steel, chemicals, semiconductors) are flagged most. A company still 10% under its usual sales counts as worse even while it recovers.
- **Counted once**: new debt that also lowers the return on capital is one sign, unless operating profit fell 10% too.
- **Reviews**: first version, Astra 6 faults and quant-reviewer 5 conditions. Second, Astra 5 smaller faults and quant-reviewer 6 conditions. All dealt with, then quant-reviewer APPROVED.
- **Checked**: 963 Python and 104 web tests, build.

## 2026-12-27 — My Money page and a limit on password tries

- **What**: one page (`/wealth-tree/money`) for stocks, savings balances, regular income and regular spending. Stocks are priced from Yahoo, else MOSEE's last stored close, and converted to the person's currency.
- **Sign-in**: 10 wrong passwords for one email, or 50 tries from one address, then a 15 minute wait. Google sign-in is not affected.
- **Fixed on the way**: delete did nothing on investments, debts and goals; the Debts page never showed debts; amounts always showed dollars; savings balances were added up as deposits; repeating entries could be made twice; changing or deleting a repeating entry could change or remove past payments.
- **Database**: new `mosee_login_attempts`, `wt_investments.currency`, `repeat_day` on income and expenses, two unique indexes. Additive.
- **Reviews**: Astra, several rounds, no faults left in the final edits.
- **Checked**: 895 Python and 116 web tests, build, route and browser tests on a throwaway database. Live: pages, signed-out access and the sign-in limit. `3a07a81`, plan in `plans/completed/MINI-my-money.md`.

## 2026-12-27 — Customers' prepaid money is not the company's cash (`own-cash-1`)

- **What**: a debt or cash check that passes only because of money customers paid in advance now reads "not known", which blocks a buy. It can never fail a stock or make it REDUCE. Net Cash/Share takes out the figure Yahoo reports, or says the cash may be customers' money.
- **Why**: Jet2's net cash of about 2.0bn (GBP) is less than the 2.1bn its customers have paid in advance.
- **Before/after**: 242 of 1,325 stocks stop passing the debt and cash checks. No buy is lost and no check newly fails.
- **Also**: on every stock page and in the PDF, a check nobody could settle reads NOT KNOWN, no longer FAILED.
- **Reviews**: council (Actuary, Data Engineer), quant-reviewer passed with one condition, met, and Astra. Details in `plans/PLAN-prepaid-cash.md`.
- **Checked**: 895 Python and 104 web tests, build.

## 2026-12-27 — REDUCE and SELL need a reason to leave (`half-value-3`)

- **What**: a stock is REDUCE or SELL only for one of three reasons. (1) Its price is over 1.5 times the middle value (`SELL_OVER_MIDDLE`): REDUCE at quality 65 or more, SELL below. (2) It loses money: rated on the cautious value as before. (3) It fails a debt or cash check outright and costs more than the middle value: REDUCE. Everything else that is not a buy is WATCHLIST or HOLD. A missing earnings figure still blocks a buy but is no reason to sell.
- **Why**: one cent over the buy price could turn a buy into REDUCE or SELL (scores 60 to 64), and so could a tiny price rise that failed the earnings check. Patrick sells only when the business gets worse or the price is far above its value. He approved the 1.5 and reasons 2 and 3.
- **Before/after** (3,418 saved ratings): 1,338 change. SELL 2,487 to 1,550, REDUCE 745 to 408, HOLD 135 to 1,408, WATCHLIST 50 to 51. BUY is unchanged (Innoviva). Of the 1,958 still REDUCE or SELL, 1,478 are far above their value, 415 lose money and 65 fail a debt or cash check.
- **Outside that count**: 138 of the 149 companies rated REDUCE or SELL while burning cash also leave, because they have no recorded average loss. They have no value to compare. They become HOLD, or INSUFFICIENT DATA if the latest year was not profitable.
- **Home**: the proven list is unchanged. CHTR and POST enter the unproven one, GASS and BUR.PA drop off.
- **Cannot do yet**: MOSEE rates each stock as it is today. It does not compare with its earlier ratings, so it cannot say "this business has got worse".
- **Reviews**: first round, quant-reviewer approved with 5 conditions and Astra found 4 faults, all dealt with. Second round, Astra found no fault in the ratings and 5 small points. 4 are fixed. Left: a share priced under a cent can go from a buy to REDUCE in one cent, because that cent is a several-fold rise.
- **Also**: the stock report reads the payback sentence, so it now accepts a decimal.
- **Checked**: 878 Python and 89 web tests, build. A price sweep over 196 kinds of company finds no step from a buy to a sell.

## 2026-12-27 — New downloadable report (branch `job/better-report`)

- **What**: the PDF is rebuilt (`web/src/lib/report/`). 4 to 7 pages, was 15 to 17 half-empty ones. Page 1 is the decision: rating and reason, price against value, buy price, expected return, checks, good points and concerns.
- **New in it**: expected return with a 3, 5 and 10 year table, survival checks, price history, dividends and buybacks, competitors, a normal year against the latest one.
- **Wrong before, right now**: "Projection Years $10.00", scores with 14 decimals, "N/A" for values it had, "quality business, price too high" for stocks with no value.
- **Rule**: the report words and rearranges saved figures. It never rates or values a stock, and gives no advice that was not saved with the rating.
- **Font**: Liberation Sans is in `web/fonts/` (open licence). With the built-in PDF font, Apple's Preview printed "€" on top of the next digit.
- **Checked**: 83 web tests, build, 766 real stocks. Astra: 10 faults, then 7 smaller ones, all changed; it has not seen the last round.
- **Found, not fixed**: a few stocks have the word "NaN" saved as their industry. The report hides it, the site does not.

## 2026-12-27 — Sign in and sign up with Google

- "Continue with Google" opens the MOSEE account with that email. New people enter the invite code, then "Sign up with Google". Sign-up stays invite-only (D3)
- The button was built earlier but hidden, because no Google keys were set, and new Google people were always refused
- Google's own ID decides who somebody is. The email is used only for the first link, and only if Google has confirmed it
- `d33973b`, live. Patrick's own Google sign-in worked and opened an account that already existed
- 12 browser checks with a stand-in for Google on a throwaway database. Astra: two rounds, 5 faults then 2; four fixed, the others left on purpose (see STATUS)

## 2026-12-27 — Limit against the cautious value (`half-value-2`)

- **What**: the buy price is the lower of half the middle value and 1.5 times the cautious value (`MAX_BUY_OVER_CAUTIOUS`). It is part of the buy price, not an extra check, so the price on the page is always one MOSEE would accept.
- **Why 1.5**: above it MOSEE already calls a stock significantly overvalued. For companies of grade C or better the typical buy price stays at 50c per €1 of middle value. A limit at the cautious value itself would cut that to 36c.
- **A cheap stock over the limit is WATCHLIST**: under half the middle value, grade C or better, enough earnings, but over 1.5 times the cautious value. The first version called it REDUCE or SELL, so one cent above the buy price turned a STRONG BUY into a sell (quant-reviewer).
- **Before/after** (3,418 saved ratings): no rating changes against `half-value-1`. Innoviva is still the only buy. Stocks at or below their buy price: 171, not 232. The limit sets the buy price for 384 of the 1,013 companies of grade C or better with a value.
- **Reviews**: quant-reviewer approved with 4 conditions, Astra found 4 faults. Fixed: the cliff above, the page naming the wrong limit after rounding (the rating now saves `buy_price_basis`), tests that skipped the engine's own check, and two docs examples. Left: when the gap is under a cent, a price can look equal to the buy price and still be above it.
- **Checked**: 626 Python and 65 web tests, build.
- **Closes** the open point in the entry below.

## 2026-12-27 — FAF, the scuttlebutt researcher

- "Ask FAF" at the top of each stock page, and a FAF button in the menu that opens a page with a stock search and the newest report for each stock. Signed-in people only. FAF (Claude Sonnet 5.6, hosted by Anthropic) reads the newest results, then competitors, then customers and staff, and looks for reasons not to buy first
- Each claim needs an address, a date and an exact quote. Code looks for the quote on the page FAF opened. A quote that is not there is sent back once, then dropped. "Not enough found" is an allowed answer
- Ends with who to ring and what to ask. Never changes a rating
- Two money limits: $3 a report (held by Anthropic) and 10 reports a month
- Checked with a pretend Claude and a throwaway Postgres: 14 cases (double tap, a page left open, two people after the last report, lost answer, invented quotes, both limits, timeout, failed start), phone and desktop. 104 web and 626 Python tests, and 12 browser checks.
- Astra: 13 points, then 8 and 5 on the fixes. Fixed: two people could both take the last report, a lost answer could start a second paid run, a limit of 0 or a mistyped one still spent, minus signs and decimals were ignored in quotes, and the smaller ones. On the buttons and page, 6 more: a page left open could pay for a second report, and £14m matched $14m. Astra has not seen the last fixes
- Left on purpose: a quote from a file that cannot be read is kept but marked unchecked; a source may be "undated"; a quote may come from a search result; an old report stays readable if FAF is switched off; when a claim is dropped but others stand, the headline stays, with a warning; a report first looked at after 30 minutes loses its bad quotes without a correction round; if the database fails in the moment after FAF starts, that report is lost but still counted
- **Real runs on Jet2**: Sonnet $1.14, Opus $2.71. Both found the main points of the report made by hand: price cuts, half of next summer's fuel unfixed, easyJet holidays growing faster, net cash that is customers' money, and an out-of-date profit. Patrick chose Sonnet. Only Opus said the Which? survey was old, so the instructions now ask for that. Sonnet again with those: $0.50, every quote checked, survey flagged, but easyJet holidays growing faster was missed. One company is not proof

## 2026-12-27 — 50c buy price (`half-value-1`)

- **What**: the buy price is half the middle value for every stock. It was the cautious value less 30% to 50%. A buy also needs quality grade C or better (score 60). The earnings check uses the middle value too. 35c or less is a STRONG BUY (score 65 or more) or a BUY (60 to 64); 50c or less is a BUY or an ACCUMULATE.
- **Unchanged**: every cap (survival, 6 years of accounts, unreliable profits, missing inputs, two valuation methods, banks/insurers/property). A stock that is not a buy is still rated on its cautious value.
- **Before/after**: the old code matched the saved rating on all 3,418 stocks compared. 57 ratings change: 1 HOLD to BUY (Innoviva), 32 to WATCHLIST (cheap enough now, held by a cap), 24 to HOLD (22 cheap stocks below grade C, 2 that now pass the earnings check).
- **Follows from it**: 232 of the 3,418 are now at or below their buy price (38 before), so that count on Home rises. 88 of them stay SELL or REDUCE because quality or earnings are too weak, and their page says so.
- **Dropped on purpose**: the bigger discount for cyclical, turnaround and distressed companies.
- **Not tested**: whether past 50c picks made money.
- **Checked**: 613 Python and 52 web tests. quant-reviewer approved, its 4 conditions fixed. Astra: 7 faults, all fixed.
- **Open (closed by `half-value-2`)**: nothing limits how far a buy can sit above its cautious value. Of the 47 stocks that pass on price, grade and earnings, 30 do; 5983.KL is at 18 times. Settle this before adding longer foreign accounts.
- **Not used by the site**: `valuation_range.py` still has its own `get_verdict`, `is_buyable` and `buy_below_price` on the old 0.7 rule. Only tests call them.

## 2026-12-27 — My picks, and sign-in repaired

- A star on every stock in Stocks, Screener, Picks and phone lists, and a button on the stock's own page. Picks has two tabs, "All picks" and "My picks" (`/picks?mine=1`), and the account menu links to it
- Saved per person in `mosee_user_picks`, so phone and computer agree. Signed out, the star goes to sign-in and back
- fix: password sign-in never sent anything. MOSEE's own `/api/auth/providers` took the address next-auth uses for its list of sign-in methods, on the live site too. Route removed, guard test added
- 63 web tests, 573 Python tests, build, and 19 browser checks on a throwaway database (two people, failed save, expired sign-in, phone width)
- Astra: 7 faults in round one (stars after a change of account, late answers, quick double taps, early taps, filters on unrated picks), all fixed with tests. The reviewer agent found 5 more points over two rounds, also fixed. Astra has not seen the final version (no internet)
- Not included: a star on the Home cards, or on the page of a stock with no analysis (its row in Stocks has one)

## 2026-12-27 — Engine tests pass on GitHub again

- fix(engine): GitHub installs the newest yfinance (1.9.0), which asks again in pieces after a failed statement request. When Yahoo was slow that doubled the wait, and a stock whose pieces arrived was still held back. MOSEE now stops there if the first request never got through, and lets the pieces run in every other case
- The one failing test had failed on every push since 8d8fb94. All 575 pass on Python 3.11 with yfinance 1.9.0 (GitHub's), and 573 on 3.9 with 1.2.0 (the Mac's; 2 do not apply); three real stocks (INVA, 7203.T, AZN.L) give the same ratings on both
- Astra: two rounds, 2 real faults in the first fix, both fixed. Accepted: on a network that always drops long web addresses every stock would be reported as not reached
- Open: package versions are not fixed, so GitHub, Vercel and the Mac can still differ

## 2026-12-27 — Filters open as a bottom sheet on a phone

- Below 768px the search box stays on the page beside a "Filters" button with a count. The rest opens as a sheet from the bottom, on Home, Picks, Screener and Stocks
- Rating, country, sector, industry and size each open their list inside the same sheet. The button at the bottom counts the matching stocks and closes it
- Wide screens keep the same layout. Filter rules, counts and web address unchanged (`FilterBar.tsx`, `globals.css` only)
- 51 web tests, build, and a run through in Safari's and Chrome's engines at phone size. Astra: 1 fault fixed. Not tried on a real phone

## 2026-12-27 — Debt check passes companies with net cash

- Companies with at least as much cash as debt (banks, insurers and property left out) no longer fail the debt check for want of an average profit: 1,491 of 6,210 stocks now pass it. Stamp `net-cash-1`
- No rating, value, buy price or score moved. Every stock that now passes all survival checks is still held by the 6-year accounts rule or by "normalisation refused"
- On Home, "survival not proven" drops off these stocks as each is re-rated
- Before/after: check recomputed for all 6,210 current ratings, 7 companies replayed old against new. quant-reviewer approved, its 3 points fixed; Astra checked

## 2026-12-27 — "Best 5-year return" on Home

- Replaces "Closest to a buy": stocks at 20% a year or more, the ones that passed every check first (grade C or better), then up to 6 "Not proven yet" with what is still to settle on each
- Stocks rated REDUCE or SELL are left out. No engine, rating or schema change; one database query fewer on Home
- 51 web tests, 51 insurer tests, build pass. Astra: two rounds, 2 faults fixed

## 2026-12-27 — One set of filters on every list page

- Home, Picks, Screener and Stocks share one filter bar (`FilterBar.tsx`, `stock-filters.ts`): minimums for MOSEE, grade, return and confidence; tick-as-many for rating, country, sector, industry and size; a live count beside every option
- One-tap searches replace buttons that returned nothing: Good and cheap (13 stocks), Two for one (27), 20% a year (4), Doubler (3), Fallen hard (134)
- A return limit now says how many stocks MOSEE's checks hold back and why (117 at 20%), and can show them. The checks themselves are unchanged
- Filters, sort and page number live in the web address, so Back and bookmarks work
- Sectors are worked out from the industry (`sectors.ts`). No schema, engine or rating change. Fixed on the way: sorting by size did nothing on Home and Picks, and sorting by quality put F first
- 45 web tests, 26 browser checks, build pass. Astra: two rounds, 8 faults fixed

## 2026-12-27 — 1,343 missing European companies

- Universe 7,049 to 8,392: UK 425, Sweden 384, Germany 146, Norway 142, Finland 115, Denmark 59, Ireland 13, others 59. Surgical Science, Nelly and AB Dynamics are in
- New `scripts/add_listings.py` (re-runnable, only adds). Floor EUR 20m; screened for funds, shells, second listings and foreign copies
- Stocks never tried go first in the nightly refresh, so no engine, schema or workflow change
- Trial of 12 through the real engine: 11 rated, 1 has no cash flow figures at Yahoo
- Astra: 9 findings; the real ones fixed (one company twice, 3 funds, 2 foreign copies, dropped tickers, lost exchange rate), the rest noted in STATUS.md

## 2026-12-27 — No rating from partial data

- fix(engine): if Yahoo, SEC, FMP or the stored history cannot be reached, the engine retries twice, then gives no rating. Before, 15 of 73 stocks in one run were saved with a source missing and marked as successful
- A skipped stock gets no strike in the nightly refresh; a dead connection still stops the run
- Re-Analyse stops with a clear message if the database or the company details cannot be reached
- 550 Python tests pass; ratings of the real stocks tried are unchanged. Astra: four rounds. Registry +1

## 2026-12-27 — New MOSEE score

- MOSEE is now one readable number: 0 = most overvalued, 1 = priced correctly, 2 = EUR 2 for every EUR 1, 10 = EUR 10. Score = sqrt((middle value / price) x (earnings to equity x 15))
- Worked out when a row is read (`moseeParts` / `withMosee` in `web/src/types/mosee.ts`). No schema change, no engine change, ratings unchanged. Registry +1
- 2,390 of 6,229 stocks have a score: 547 at 1 or more, 95 at 2 or more. No score for loss-makers, insurers, old-rules rows or INSUFFICIENT DATA
- All 6,229 matched an independent calculation; every other list field identical to the live site. 30 web tests, 519 Python tests, build pass. Astra: 6 display faults, all fixed

## 2026-12-27 — Wrong currencies and missing profits

- `a11cc09` fix(data): statement currency comes from Yahoo's per-figure tags. Unverified or conflicting currency is skipped, never saved. 20 stocks re-run
- `bda60fd` fix(engine): a just-reported year with EPS but no profit line uses EPS x average shares. Research only, never raises normal earnings, labelled on the stock pages. Stamp `eps-profit-1`
- Re-run: all 73 stocks with such a year saved on `eps-profit-1`; 61 now use a worked-out profit, 0 are BUY-side, 20 buy prices moved by more than 5% (CPG.L SELL $2.05 to REDUCE $6.12). Five were saved with a source missing and need another run
- Stored history: 174 of 207 rows with the wrong currency corrected after a row-by-row check; 33 left. Backup kept
- quant-reviewer approved; validator: one must-fix (a stale quant review), closed. Astra passed after three rounds
- 431 Python tests, tsc, web tests and next build pass. Registry +2

## 2026-12-27 — MOSEE as a phone app, and production fixes (live)

- `8d5f075`, `df41dc8`, pushed 2026-12-27, Vercel production READY. validator: pass with notes; its one real point (raw error text on three more public routes) fixed before the push. Registry +1
- Installs on iPhone and Android from the browser: icons, tab bar, phone stock lists, back button, "No connection" page
- One shared stock list instead of all 6,229 stocks inside every page. Screener page 5.9 MB to about 0.2 MB. First visit on a simulated iPhone 2.4-3.1 MB to 0.3-0.8 MB
- Every figure compared with the old lists on the live database: 0 differences, same order
- Saves survive a shared connection left read-only (this stopped live saves on 27 December)
- Failed rebuilds keep the last good page; raw error text is no longer public; security headers; `npm audit` at 0; `checks.yml` runs tests on each push
- Astra check: 13 findings, 10 fixed, 1 was deliberate (Stocks opens with the best verdict first), 1 older and harmless, 1 already fixed. Plan: `plans/completed/MINI-mobile-app.md`

## 2026-12-27 — Re-Analyse on the live site

- `596f4e1` feat(web): the live button calls a second Vercel project, `mosee-analysis`, which runs the same engine and saves to Supabase. 9-18 s a stock. Live since 2026-12-22
- `b1816a6` fix(web): abandoned runs are closed, a late connection is closed, clearer message if the two projects' keys differ
- One run per stock and three at once; a failed save shows an error. Registry +3
- validator: validated, no must-fix. 396 Python tests, tsc, web tests and lint on touched files pass

## 2026-12-22 — Missing-interest rule and backup-refresh fix

- `6164ac7`, `2d31ce7`: when the interest line is missing, survival passes if EBIT is at least 25% of debt; otherwise it stays unknown, never fails. No verdict changed on 60 frozen stocks. quant-reviewer approved. Plan: `plans/PLAN-steady-growth-and-inferred-interest.md`
- fix(web): test runs no longer count as the daily refresh. The Vercel settings the backup needs are still missing
- fix(web): ratings from the old rules show as "Old rules, awaiting refresh" with no advice (862 stocks at the time, including all 7 live BUYs)
- 377 Python tests, tsc, eslint on `src/lib`, web tests and next build pass

## 2026-12-22 — Trust the number (live)

- `d44650a`..`177e622`: phases 1-6 of `plans/PLAN-trust-the-number.md`. Unknown never zero; banks, insurers and property not valued; one 10% rate; cautious value = lowest credible method; 10-year normal earnings with guards; one-off gains and discontinued profits removed; shared survival checks cap BUY on fail or unknown
- quant-reviewer: Phase 1 cycle 2, Phase 4, Phase 5 (after a BLOCK), Phase 6 and the final result approved; all conditions landed
- `d5d6323` replay tool: frozen 20-stock sample replayed with old, new and no stored history, byte-identical after every phase
- `235cf17` before/after on 40 live stocks: 20 live BUY-side verdicts all lose BUY
- Pushed to `main` 2026-12-22, Vercel production READY. Database rows refresh at 01:23 UTC

## 2026-07-22 — Methodology Phase 2: the quality/cheapness split

- `d81235b` fix(methodology): price-free `business_quality.py` (8 dimensions, persistence-based) drives every quality consumer; composite retained as labeled second score; growth measurement fixed (regression CAGR, asymmetric consistency, per-share); quant blocker fixed (quality bonus requires ≥ MIN_VALUATION_METHODS — INSUFFICIENT DATA reachable again for single-method tickers). Circularity severance proof pinned (±30% price → quality delta exactly 0)
- Frozen-12: MSFT 50→79, AAPL 36→59, AZO 29→55; MSFT/AZN.L SELL→REDUCE (quality band, intended); banks gated; PRME/UA honest. All flips attributed. 55 tests green
- `cbecc12` fix(analysis): trailing-NaN close no longer silently skips European tickers
- ⚠️ Phase 2 NOT CLOSED: mixed-semantics window open until a full universe re-run on a DB-connected machine (STATUS.md). Registry +5. Not pushed

## 2026-07-22 — Paranoid execution: methodology Phase 1 + universe Phase 1

- `ef7ae7f` fix(methodology): Phase 1 missing-data honesty — None-propagation + confidence penalty for missing critical rows, ROE/D-E None for equity≤0/non-finite, scuttlebutt 35/35 inversion killed, financials sector gate (WATCHLIST cap), ≥2-method rule for directional verdicts, buyback alt-read, `bagger-p1` run stamp, 34-test suite. Before/after on the frozen 12: JPM/USB SELL→WATCHLIST (predicted), 5 controls clean, zero unexplained flips. Quant APPROVED (book-leg inflation catch fixed+pinned), validator VALIDATED. Registry +7
- `31fa08e` feat(scripts): universe Phase 1 — real full-market semantics (bare MOSEE_FULL=1 → 7,049), production cron/dispatch pinned to 1,035 (all 4 routes verified, test-pinned vs real CSV), unified cap taxonomy + migration script. Reviewer APPROVED (3 hardening items applied). Registry +4
- Plans: `PLAN-bagger-methodology.md` Phase 1 ✅ (Phase 2 unblocked via OQ5 amendment); `PLAN-universe-coverage.md` Phase 1 ✅. Not pushed

## 2026-07-21 — Bagger program launch: review, Phase 0 fixes, validation schema, 2 Ready plans

- `aab7eb8` fix(engine): Phase 0 robustness batch — A+→STRONG BUY recommendation, NII removed from interest-expense fallbacks + tax-rate guard, loss-maker growth never positive, get_stock_data through rate limiter (F7 closed), doubler screen quality≥65 + buy-side verdict floor, on-demand warehouse-first db_client. Gates: verifier GREEN, quant APPROVED (condition applied)
- `d52936d` feat(db): `mosee_verdict_outcomes` prospective validation — triple-barrier (+100%/−50%/5y, EUR total return, ACWI benchmark, all verdict cohorts incl. AVOID control), enrollment-on-verdict-change hook, universe CSV sha256 into runs.scope, monthly marking job + `mark-outcomes.yml` cron. Dual-stack, db-engineer PARITY PASS 36/36. Plan: `plans/PLAN-verdict-outcomes.md` (Implemented)
- Foundation: `reports/UNIVERSE-BAGGER-REVIEW-2026-07-21.md` — 6-agent review (investment committee + quant + pipeline); Patrick's goal clarified to 100%/5yr doubles at 50c/€, hold-until-death, deterioration-based sells
- Plans shipped Ready (Karen 2 cycles each): `plans/PLAN-universe-coverage.md` (staged 1,035→7,049), `plans/PLAN-bagger-methodology.md` (4 phases, Patrick gates OQ2/OQ3 outstanding); `plans/PLAN-qualitative-moat.md` gated stub
- FIXED-REGISTRY: +8 entries + scuttlebutt amendment (may feed business quality). Not pushed — Patrick chose commit-only

## 2026-07-06 — Consistency remediation: single analysis engine + cross-stack fixes

- `6b733ca` fix(methodology): unify the analysis engine into `MOSEE/analysis_runner.py` — retires the forked on-demand copy that flipped verdicts (abs-growth, phantom-5% imputation, fabricated EPS), crashed on distressed stocks, and NULLed `implied_annual_return`; adds NaN earnings-power gate, one quality-grade scale across Python+web, MoS/MOSEE band alignment, PDF WATCHLIST/INSUFFICIENT-DATA fix, `auth()` on analyze/ai-analysis/knowledge-base + shared `runPythonScript`, email case-normalization, cap_size derivation + scuttlebutt for all paths
- `0f43597` fix(db): Phase 4 — on-demand runs tagged `kind='on_demand'`, excluded from the deep-dive cooldown (dual-stack: `run_on_demand.py` write + `db.ts` read filters + `AnalysisRun.kind`)
- Audit: `reports/CONSISTENCY-AUDIT-2026-07-06.md` (3-agent read-only sweep). Gates: quant-reviewer APPROVED (weekly stored output unchanged, FX blocks intact, only intended NaN verdict flip), validator VALIDATED. tsc/py_compile clean
- On branch `consistency-remediation` (base `6d366c7`); NOT merged/pushed. Deferred (own passes): confidence-scale unify, numeric.py, error-envelope sweep, rate-limiter wrappers, dead-code. Pending on Patrick: live before/after verdict comparison (no pandas here) before merge
- 8 FIXED-REGISTRY entries added (no-fork rule, NaN gate, grade scale, on-demand cooldown exclusion, cap_size/scuttlebutt, auth, email, top-picks sort)

## 2026-06-12 — Wealth education layer

- `0267b6f` feat(web): wealth education layer — book/guru teachings registry (8 books, 48 teachings, attribution honesty flags), TeachingCard on all 8 wealth tools, Learn Library + guru sections on cure pages, Skills page (Cure 7) + DELETE endpoint, debt-payoff calculator tab, net-worth auto-snapshot, honest cure scores 5/6/7 (`number | null`, "Not tracked" UI)
- Plan: `plans/completed/PLAN-wealth-education.md` (Karen-approved, fully executed)
- Gates: tsc/eslint/next-build green; tester 10/11 live pass; reviewer approved (3 P2 fixes applied); validator VALIDATED; 4 FIXED-REGISTRY entries added
- Zero schema changes; cures 1–4 regression-verified byte-identical; not pushed

## 2026-06-11 — Jimmy agent system + deep-dive runs

- `d5f7d4a` fix: root-anchor `/lib/` in .gitignore — rescued silently-untracked `web/src/lib/` sources (deep-dive.ts, auth-db.ts, wealth-tree-db.ts); GitHub copy of the repo was unbuildable
- `4fe67fd` feat(web): on-demand + monthly deep-dive analysis runs — picks-page button (auth, cooldown, concurrency guard) and Vercel cron dispatch the GitHub Actions workflow; pending-row claim + live progress; dual-stack schema columns on `mosee_analysis_runs`; conservative MOSEE display in StockLookup
- Jimmy agent system (this commit): coordinator + 10 dev agents, jimmy-commands reference, STATUS/PROGRESS/ROADMAP/plans/FIXED-REGISTRY scaffolding, CLAUDE.md wiring
- Follow-up required before deep-dive works in prod: Vercel env vars `GITHUB_REPO`, `GITHUB_DISPATCH_TOKEN`, `CRON_SECRET`

## Pre-Jimmy history (from git log)

- `f153a91` feat: extended history, scuttlebutt scoring, warehouse, and stock UI refresh
- `3b0935c` feat: Full platform with auth, wealth tree, AI analysis, and knowledge base
- `5f7ad97` fix: Parse Neon connection URL properly for psycopg2
- `5f92427` feat: Full-stack web app with Vercel Postgres
- `9b82f52` adding gitignor
