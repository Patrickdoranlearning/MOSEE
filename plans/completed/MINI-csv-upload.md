# MINI: upload a CSV from any broker

**Status**: Live since 2026-12-27
**From**: Patrick, 2026-12-27: "we should be able to upload csv's".

## What it does
- My Money, under Stocks: "Upload a CSV from your broker". Holdings or trades, any broker, several yearly files at once.
- The file is read in the browser (`web/src/lib/broker-file.ts`). Only the codes, names and currencies go to MOSEE to be looked up, then the ticked stocks to be saved.
- Columns are found by their headings. Unclear ones are asked. So is whether 1,234 is a thousand.
- Stocks are found by ISIN, else by ticker and currency, else by name. The last two stay unticked if another listing fits as well.
- Everything is shown before saving. Saving is all or none, and refused if the stock changed since the page showed it.

## Rules
- Today's price in a holdings file is never taken as the price paid.
- A split, or a line it does not know, leaves the stock unticked with the reason.
- More sold than bought means the file starts too late, and it says so.
- A stock that is not in the file is left alone.

## Not in it
- Excel files, bank statements, splits worked out automatically.
- The layouts come from published descriptions, not from a real export of Patrick's.
