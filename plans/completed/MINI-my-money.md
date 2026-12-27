# MINI: My Money, one easy page for stocks, savings and income

**Status**: Live since 2026-12-27
**From**: Patrick: "I need to be able to get my info into the app - my stock, my savings, my income - in a way that is easy". Scope he set: his own money only.

## Problems found
- Investments, debts and goals: Delete (and goal updates) called routes that did not exist. Nothing happened and no error showed.
- Every amount showed `$`, whatever currency the profile has. Values in different currencies were added together.
- Savings entries were summed, so a balance entered twice counted twice.
- Repeating income was only created when the Income page was opened, and two page loads at once could create it twice.
- Sign-in had no limit on password attempts.

## Work
1. **Sign-in limit**: 10 tries per email and 50 per address in 15 minutes (`mosee_login_attempts`). Google sign-in is not affected.
2. **Fixes**: the missing routes; currency from the profile on every Wealth Tree page; savings are balances, the newest per account counts; repeating entries are created once, for every page.
3. **My Money** (`/wealth-tree/money`): stock search, shares and price paid; savings balances; regular income and spending. Prices from Yahoo, else MOSEE's own stored close. Values convert at today's rate.

## Database (additive, both stacks)
- New table `mosee_login_attempts`, row level security on.
- `wt_investments.currency`: what `purchase_price` and `current_value` are in. NULL = the profile's currency.
- `wt_income.repeat_day`, `wt_expenses.repeat_day`: keeps a payment of the 31st on the 31st after its amount changes.
- Unique index on (`recurring_parent_id`, `entry_date`) for `wt_income` and `wt_expenses`.
- **Order: database first, then the website.** Sign-in needs the new table. The old website ignores the rest.

## Rules
- No price or no rate means "no price", left out of the total, and the page says so. Never a guess, never 1.0.
- UK prices are pounds, not pence, everywhere.
- Gain is measured in the currency the price was paid in.

## Not in scope
Broker file upload (needs to know the broker), bank links, household or business money, buy and sell rules.
