# Trust the number: before and after on live stocks (21 Dec 2026)

The 40 stocks are every stock the live site rated STRONG BUY, BUY or ACCUMULATE, every stock priced at 70% of cautious value or less, and the 30 highest implied returns. Data was captured live on 21 Dec 2026 and replayed offline through the live engine (f36c475) and the new one (branch `job/trust-the-number`). There were no database writes.

"Price/value" is price divided by cautious value: below 1 means the price is under the cautious value. "Live" is the verdict the site shows today, from an older daily run. "Replay before" is the live engine on today's data.

| Ticker | Country | Industry | Live | Replay before | New | Price/value before → new | Implied return before → new | Survival | Main reasons |
|---|---|---|---|---|---|---|---|---|---|
| 8473.T | Japan | Financial Conglomerates | STRONG BUY | WATCHLIST | WATCHLIST | 0.35 → — | 40% → — | unknown | Survival; Sector Model Fit |
| 9201.T | Japan | Airlines | STRONG BUY | ACCUMULATE | REDUCE | 0.58 → 1.44 | 25% → 4% | unknown | Missing valuation inputs; Survival; Earnings Power; Margin of Safety |
| CMCSA | United States | Telecom Services | STRONG BUY | BUY | HOLD | 0.48 → 1.02 | 33% → 22% | pass | Margin of Safety; Quality Check |
| LEG.DE | Germany | Real Estate Services | STRONG BUY | BUY | WATCHLIST | 0.41 → — | — → — | fail | Survival; Sector Model Fit |
| 9503.T | Japan | Utilities - Renewable | BUY | BUY | REDUCE | 0.44 → 1.18 | 36% → 10% | unknown | Missing valuation inputs; Survival; Margin of Safety; Quality Check |
| BRBR | United States | Packaged Foods | BUY | INSUFFICIENT DATA | SELL | 1.02 → 2.24 | — → 6% | fail | Survival; Earnings Power; Margin of Safety |
| OMF | United States | Credit Services | BUY | WATCHLIST | WATCHLIST | 0.28 → — | — → — | unknown | Missing valuation inputs; Survival; Sector Model Fit |
| SYF | United States | Credit Services | BUY | WATCHLIST | WATCHLIST | 0.31 → — | — → — | unknown | Missing valuation inputs; Survival; Sector Model Fit |
| 1925.T | Japan | Real Estate - Development | ACCUMULATE | HOLD | WATCHLIST | 0.97 → — | 16% → — | fail | Survival; Sector Model Fit |
| 9005.T | Japan | Department Stores | ACCUMULATE | ACCUMULATE | HOLD | 0.57 → 1.13 | 30% → 8% | fail | Missing valuation inputs; Survival; Margin of Safety; Quality Check |
| 9021.T | Japan | Railroads | ACCUMULATE | ACCUMULATE | REDUCE | 0.56 → 1.21 | 26% → 8% | unknown | Missing valuation inputs; Survival; Margin of Safety; Quality Check |
| 9202.T | Japan | Airlines | ACCUMULATE | HOLD | SELL | 0.72 → 1.74 | 24% → 20% | unknown | Survival; Margin of Safety; Quality Check |
| 9502.T | Japan | Utilities - Diversified | ACCUMULATE | ACCUMULATE | HOLD | 0.55 → 0.78 | 33% → 18% | fail | Missing valuation inputs; Survival; Margin of Safety; Quality Check |
| BBWI | United States | Specialty Retail | ACCUMULATE | INSUFFICIENT DATA | HOLD | 0.44 → 0.61 | — → — | pass | Margin of Safety; Quality Check |
| EDEN.PA | France | Credit Services | ACCUMULATE | WATCHLIST | WATCHLIST | 0.55 → — | 30% → — | unknown | Survival; Sector Model Fit |
| FGR.PA | France | Engineering & Construction | ACCUMULATE | HOLD | REDUCE | 0.77 → 1.28 | 24% → 22% | unknown | Survival; Margin of Safety; Quality Check |
| FISV | — | — | ACCUMULATE | HOLD | HOLD | 0.64 → 1.14 | 24% → 24% | unknown | Survival; Margin of Safety; Quality Check |
| FMS | Germany | Medical Care Facilities | ACCUMULATE | ACCUMULATE | HOLD | 0.55 → 0.99 | 32% → 24% | unknown | Survival; Margin of Safety; Quality Check |
| JD.L | United Kingdom | Apparel Retail | ACCUMULATE | BUY | HOLD | 0.47 → 1.13 | 32% → 31% | unknown | Survival; Margin of Safety; Quality Check |
| SCR.PA | France | Insurance - Reinsurance | ACCUMULATE | WATCHLIST | WATCHLIST | 0.61 → — | 33% → — | unknown | Survival; Sector Model Fit |
| 7259.T | Japan | Auto Parts | HOLD | HOLD | REDUCE | 0.75 → 1.39 | 25% → 19% | unknown | Survival; Earnings Power; Margin of Safety |
| 9042.T | Japan | Conglomerates | HOLD | HOLD | REDUCE | 1.05 → 1.50 | 14% → 4% | fail | Missing valuation inputs; Survival; Earnings Power; Margin of Safety |
| BEP | Canada | Utilities - Renewable | HOLD | INSUFFICIENT DATA | INSUFFICIENT DATA | 0.56 → — | — → — | fail | Survival; Data Quality; Cash burn |
| CNA | United States | Insurance - Property & Casualty | HOLD | WATCHLIST | WATCHLIST | 0.72 → — | 25% → — | unknown | Survival; Sector Model Fit |
| EEFT | United States | Software - Infrastructure | HOLD | HOLD | HOLD | 0.66 → 1.06 | 22% → 20% | pass | Margin of Safety; Quality Check |
| GFC.PA | France | REIT - Office | HOLD | HOLD | INSUFFICIENT DATA | 0.81 → — | 23% → — | fail | Survival; Data Quality |
| GPK | United States | Packaging & Containers | HOLD | INSUFFICIENT DATA | SELL | 1.07 → 2.10 | — → — | fail | Survival; Earnings Power; Margin of Safety |
| IMB.L | United Kingdom | Tobacco | HOLD | WATCHLIST | REDUCE | 1.02 → 1.87 | 18% → 16% | unknown | Survival; Earnings Power; Margin of Safety |
| LI.PA | France | REIT - Retail | HOLD | HOLD | WATCHLIST | 0.98 → — | 20% → — | unknown | Survival; Sector Model Fit |
| LYFT | United States | Software - Application | HOLD | HOLD | SELL | 0.72 → 3.93 | — → — | fail | Survival; Earnings Power; Margin of Safety |
| MTG | United States | Insurance - Specialty | HOLD | WATCHLIST | WATCHLIST | 0.61 → — | 27% → — | unknown | Survival; Sector Model Fit |
| NFE | United States | Utilities - Regulated Gas | HOLD | INSUFFICIENT DATA | INSUFFICIENT DATA | 1.08 → — | — → — | fail | Survival; Data Quality; Cash burn |
| OZK | United States | Banks - Regional | HOLD | WATCHLIST | WATCHLIST | 0.66 → — | 28% → — | unknown | Missing valuation inputs; Survival; Sector Model Fit |
| POST | United States | Packaged Foods | HOLD | ACCUMULATE | REDUCE | 0.54 → 1.34 | 33% → 23% | fail | Survival; Margin of Safety; Quality Check |
| RITM | United States | REIT - Mortgage | HOLD | INSUFFICIENT DATA | WATCHLIST | 0.66 → — | — → — | unknown | Missing valuation inputs; Survival; Sector Model Fit |
| 7181.T | Japan | Insurance - Life | WATCHLIST | WATCHLIST | WATCHLIST | 0.79 → — | 23% → — | fail | Survival; Sector Model Fit |
| BABWF | United Kingdom | Airlines | WATCHLIST | HOLD | SELL | 0.62 → 1.70 | 28% → 20% | unknown | Survival; Margin of Safety; Quality Check |
| BYD | United States | Resorts & Casinos | WATCHLIST | HOLD | SELL | 0.90 → 2.76 | 15% → 6% | pass | Earnings Power; Margin of Safety |
| PAH3.DE | Germany | Auto Manufacturers | WATCHLIST | HOLD | INSUFFICIENT DATA | 0.33 → 0.39 | — → — | unknown | Missing valuation inputs; Survival; Data Quality |
| PPC | United States | Packaged Foods | WATCHLIST | HOLD | SELL | 0.94 → 1.62 | 21% → 20% | unknown | Survival; Margin of Safety; Quality Check |
