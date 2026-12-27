# MINI: MOSEE as a phone app, and production fixes

**Status**: Built and tested 2026-12-27 on branch `job/mobile-app`; not live yet
**Goal**: MOSEE installs on a phone from the browser, fits the screen, loads fast on mobile data, and does not fail silently in production.

## Decision: installable web app (PWA)
One codebase, no store review, instant updates. A store app would add two builds and review for no feature MOSEE needs today.

## Measured before (live site, simulated iPhone 13, 2026-12-27)
- Every page is laid out 844px wide on a 390px screen, because the desktop menu cannot shrink.
- About 2.4 to 3.1 MB downloaded per page, login included: each list page carries all ~6,200 stocks, and the menu preloads every list page.
- Stock tables are cut off after two columns. Three of the eight Wealth Tree sections cannot be reached on a phone.
- `/api/deep-dive/status` returned 500: a pooled connection was stuck read-only.

## Work
1. **Page weight**: `getStockList()` replaces four list queries. Pages render their first 50 rows; `/api/stocks` serves the whole list once, column by column, shared by every page and the search box. Figures are not rounded.
2. **Phone layout**: bottom tab bar, "More" sheet, stock rows instead of tables below `md`, collapsible filters, 16px inputs (iOS zooms on smaller ones), back button, loading screen for stock pages.
3. **Install**: manifest, icons, service worker. The worker only serves an offline page. It never stores prices, ratings or Wealth Tree data.
4. **Production**:
   - A write refused by a read-only pooled connection is retried in an explicit read-write transaction.
   - The public status check no longer alters tables.
   - A failed page rebuild keeps the last good page instead of publishing an error page.
   - Database error text is logged, not shown to visitors.
   - Security headers, `npm audit` at 0, and a checks workflow on GitHub.

## Not in scope
Scoring, valuation, database structure, notifications, Python-backed preview on the live site.

## Done when
- No page is wider than a 390px screen; each public page downloads under 1 MB on a first visit.
- Old and new lists hold identical figures for every stock.
- Type check, web tests and production build pass; Chrome reports the app as installable; the offline page shows with the network off.
