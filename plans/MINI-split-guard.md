# MINI: Hold a stock back when it has just split
**Status**: Built (Karen: Ready with edits; Data Engineer consulted; all edits applied) · **Date**: 2026-12-27 · **Mode**: thorough (engine change, skips only)
**Ask**: Patrick, 2026-12-27: "yes build both, the ticker fix and split guard".

## The fault
BOSCHLTD.NS split on 23 December, the morning it was analysed. Yahoo's price was already re-based, its share count was not: market value 20 times too small, and a stock worth about $7 shown as worth $143 at a $30 price. No existing check can see it: both share figures were equally old.

## What Yahoo gives (tested today)
- `yf.download(actions=True)` adds `Stock Splits` in the same request; prices are identical.
- The event can understate the change: Bosch's event says 5, its count went up 20 times.
- Yahoo later restates old accounts to the new count (NVDA, AVGO, WMT), so "today = accounts" is normal months after a split and wrong only just after one.

## The rule
In `run_single_analysis`, once today's share counts are read and before the fallback that would invent one:
- F = product of split factors in the last 30 days. No split, or F between 1/1.2 and 1.2: carry on.
- B = `Ordinary Shares Number` on the newest balance sheet. S = both counts the engine uses (`fast_info`, `get_shares_outstanding`).
- F > 1: each S must be at least 0.9 x F x B. F < 1: each S must be at most 1.1 x F x B. Any count unknown or 0: hold.
- Hold = `SplitPending` is raised. No row is written, so the last good rating stays on the site.

A hold is never the stock's fault (like a missing exchange rate): no strike in the ledger, still due, checked again **every night**. The 1/7/28-day ladder would have jumped past day 30 and let a stale count through.

Re-Analyse shows: "Share split on 23 Dec 2026: Yahoo's share count has not caught up yet. Try again in a few days."

## Changes
| File | Change |
|---|---|
| `MOSEE/splits.py` (new) | `take_events`, `check_share_count`, `SplitPending` |
| `MOSEE/data_retrieval/rate_limiter.py` | `actions=True` and two extra days (Asia can already be at tomorrow's date): yfinance drops events dated on its own end date, so a split on the day of the run (Bosch) was invisible. `take_events` puts the split dates in `attrs` and cuts the prices back to what they were. Otherwise yfinance leaves a blank-price row on the morning of a split or dividend, and market value becomes NaN |
| `MOSEE/analysis_runner.py` | The check; `SplitPending` passes through the catch-all |
| `scripts/run_weekly_analysis.py`, `run_on_demand.py`, `run_local_report.py` | Handle a hold |

No verdict, formula, schema or stamp changes. No extra Yahoo requests.

Also fixed on the way (Astra): a hold is not counted as a failure in the nightly run, `M&M.NS` asked the backup source for "M" (Macy's), cached pence prices could be divided twice, Re-Analyse run locally lost the reason, long tickers overlapped the name in the PDF, and frozen captures dropped the split dates.

## Known limits
- Held for up to 30 days without need: Yahoo restates the accounts at once, or an ADR whose count never matches its accounts (IQ, 0.14x).
- Can still pass while stale: a company whose listed units far outnumber its accounts (Berkshire B, VIPS); a real change bigger than the listed one that Yahoo applies in steps; a count still stale after 30 days.
- A stale count passes when share issues or buybacks since the accounts cover the gap (F = 1.25 and 13% more shares). The error is then at most the split factor.
- A split Yahoo has not listed yet, or never lists, is not seen.
- Follow-up worth having: compare with the count saved by the last analysis before the split. Same source and units, so ADRs and share classes stop mattering.

## Verification
Replay the 20 + 43 frozen companies: identical on every field. They hold no split data, so this proves only that nothing else moved; the split itself is tested with synthetic frames and a simulated split through the real engine. Live run of BOSCHLTD.NS without saving. Karen on this plan; quant-reviewer and Astra on the build.
