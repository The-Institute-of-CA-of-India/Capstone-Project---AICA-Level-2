# PROMPT FOR GOOGLE AI STUDIO (Build mode). Copy everything below this line.

---

You are a senior quantitative developer and front-end engineer. Build a complete, production-quality web app called **"Gold Outlook Desk"**: a gold price forecasting and decision-support tool for a precious-metals refiner's treasury and finance team. It must run entirely in the browser (React + TypeScript + Vite, no Python, no backend server). Write all code, all unit tests, and a README. Ask me nothing; make sensible choices and state them in the README.

## 0. THE ACCURACY RULE (read first, it overrides everything)

No model can predict the gold price with anything near 100% accuracy, and the app must never claim or imply that it can. Gold is close to a random walk over short horizons. The goal of this app is therefore:
1. the best **honestly measured** point forecast, and
2. **well-calibrated uncertainty ranges** (an 80% range must contain the real price about 80% of the time), and
3. complete **transparency** about how each model performed in a walk-forward backtest compared with the "no change" benchmark.

Rules that enforce this:
- Every forecast screen must show the backtest skill of the model that produced it, next to the number, in plain language (for example "Over the last 60 months, this model's 3-month error was 6.4% against 7.1% for no-change").
- If a model does not beat the random walk out-of-sample, the UI must say so and make the random walk or the ensemble the default.
- Never show a single price without its range. Never use the words "guaranteed", "accurate to", or "predicts exactly".
- Never tune on the test period. All model selection and weighting must use only data available at each forecast origin (no look-ahead).
- Show a permanent footer disclaimer: "Statistical projections for decision support, not investment advice or a price guarantee."

## 1. Platform and tech constraints

- React 18 + TypeScript + Vite + Tailwind CSS. Charts with Recharts or hand-written SVG. No other paid or key-gated libraries.
- Pure client-side. All maths implemented in TypeScript in a `/src/models` folder with no external numerical library (write small helpers: mean, standard deviation, OLS via normal equations, simple Nelder-Mead optimiser, quantile).
- Use the Gemini API (`@google/genai`, key from `process.env.GEMINI_API_KEY`, which AI Studio injects) only for (a) fetching the latest price and headlines through Google Search grounding and (b) headline sentiment scoring. The app must keep working, with those two features disabled and a clear message, if the Gemini call fails.
- Persist user settings, uploaded data and the sentiment log in `localStorage`, wrapped in try/catch.
- Responsive layout, works at 400 px width, light and dark themes via CSS variables, keyboard accessible, no horizontal page scroll.
- Money formats: USD per troy ounce as the base unit. Provide an optional unit switch to INR per 10 grams using user-entered USD/INR rate, import duty % and GST % fields (leave them blank by default with a prompt to enter them; never invent default tax values).

## 2. Data layer

### 2.1 Built-in history (embedded, always available)
Embed the monthly average gold price series in Appendix A (USD per troy ounce, January 2000 to October 2026; source World Bank Commodity Markets "Pink Sheet" via DataHub, public domain). Parse it into `{date: 'YYYY-MM', price: number}`.

### 2.2 User-supplied better data (strongly encouraged)
- **CSV upload and paste**: accept `date,price` (any common date format) at daily, weekly or monthly frequency. Auto-detect frequency, validate (sorted, no duplicates, positive numbers, no gaps longer than 5 trading days, outliers beyond 6 standard deviations of returns flagged for review), and show a data-quality report before use.
- When daily data is present, run every model at daily frequency (with a 5-day weekly roll-up and a 21-trading-day monthly roll-up) and use the monthly embedded series only as long-run context. Daily data typically improves volatility and range quality a lot, so the Data screen should explain this.
- **Optional macro drivers**: an input for a free FRED API key (stored only in localStorage). If provided, fetch these series (if FRED blocks browser requests because of CORS, show a clear message and fall back to CSV upload for each series): DFII10 (10-year real yield), DGS10 (10-year Treasury yield), DTWEXBGS (broad US dollar index), DCOILWTICO (WTI oil), VIXCLS (VIX), T10YIE (10-year breakeven inflation). Also accept CSV upload for any of them.

### 2.3 Latest price (today's starting point)
- A "Latest spot" field with a clearly shown "as of" timestamp and source.
- A **Fetch latest with Gemini** button: call Gemini with Google Search grounding and ask for the current XAU/USD spot price, the timestamp, and the source URLs, returning strict JSON `{price:number, asOf:string, sources:string[], confidence:"high"|"medium"|"low"}`. Validate: price must be within 25% of the previous stored price, else reject and ask the user to confirm manually. Always show the sources. Let the user overwrite the value.
- Never silently use a stale price. If the latest point is older than 2 trading days, show a visible warning banner.

## 3. Forecasting engine (implement every item)

All models work on log prices `y_t = ln(P_t)` and forecast horizons h = 1 to 12 periods. Convert back to price with exp().

1. **Random walk** (benchmark): forecast = last value.
2. **Drift**: last value plus h times the mean log return of the last N periods, N user-selectable (default 60 months or 252 days).
3. **ETS / damped-trend Holt**: level and damped trend, parameters alpha, beta, phi fitted by minimising one-step squared error on the trailing window (use Nelder-Mead with bounds alpha in (0,1), beta in (0,1), phi in [0.8, 0.98]).
4. **ARIMA-style AR(p) on returns**: select p in {0,1,2,3,6} by AIC on a trailing window, fit by OLS, forecast iteratively.
5. **ARIMAX / regression with drivers** (only if driver data is available): regress next-period gold log return on lagged changes of real yield, dollar index, oil, VIX, and the lagged gold return, using ridge regression (choose lambda by expanding-window cross-validation); include only drivers whose rolling out-of-sample contribution is positive, else drop them and say so.
6. **Mean-reversion / long-run check**: a simple error-correction term vs a 5-year moving average, only retained if it improves out-of-sample error.
7. **GARCH(1,1) volatility** with Student-t innovations, fitted by maximum likelihood (Nelder-Mead). Use it for the forecast variance path; also provide EWMA volatility (lambda 0.94 daily, 0.9 monthly) as fallback if GARCH does not converge.
8. **Ensemble**: weights proportional to the inverse of each model's trailing out-of-sample squared error (rolling window of the last 36 months or 252 days), shrunk 50% toward equal weights, with weights recomputed at every origin using only past data. The random walk is always one of the members.
9. **Sentiment overlay** (section 5), applied as a small, bounded adjustment, capped at plus or minus 3% of price, and only switched on by default if the sentiment backtest (section 5.4) shows it helped.

## 4. Uncertainty ranges (the part that matters most)

- Build predictive distributions from the ensemble centre and the GARCH (or EWMA) variance path, scaled by sqrt of horizon.
- **Conformal calibration**: for every horizon, compute the empirical quantiles of standardised out-of-sample errors (error divided by predicted standard deviation) over the trailing backtest window, and use those quantiles, not the normal 1.28 and 1.96 values, to build the 80% and 95% ranges. Re-estimate at each origin using only past errors.
- Show a **coverage table**: for 80% and 95% ranges at each horizon, the share of past actual prices that landed inside. Flag in red when coverage is more than 7 percentage points below target.
- Also show a **probability tool**: "Probability that gold is above X in h months", with X editable, using the calibrated distribution.
- Plot a fan chart: history, forecast line, 80% and 95% bands, and the latest point marked.

## 5. News sentiment

### 5.1 Headline input
A text area for headlines (one per line, optional `| source, date` suffix) plus a **Fetch recent headlines with Gemini** button that uses Google Search grounding to return 10 to 15 recent, real gold-market headlines with source and date as strict JSON. Show the source links. Never fabricate headlines: if grounding returns nothing, say so.

### 5.2 Scoring
- **Keyword scorer** (offline): weighted phrase lists for bullish and bearish gold drivers (for example weaker dollar, falling yields, rate cuts, central bank buying, safe-haven demand, strong physical demand versus stronger dollar, rising yields, Fed hikes, hawkish, forecast cuts, ETF outflows). Match longer phrases first and consume matched text to avoid double counting.
- **Gemini scorer**: send all headlines in one request with a JSON response schema returning, per headline, `{score:-1..1, driver:"dollar"|"rates"|"inflation"|"geopolitics"|"central_banks"|"physical_demand"|"positioning"|"other", reason: string(max 14 words)}`. Temperature 0. Validate length and ranges; retry once on bad JSON.
- Show both scores per headline and the agreement rate. The aggregate is the mean of the Gemini scores when available, else the keyword scores.

### 5.3 Sentiment history
Every time the user scores headlines, append `{date, meanScore, n}` to a sentiment log in localStorage, with export and import as CSV. Explain that the log is what lets the app test whether sentiment predicts prices.

### 5.4 Is sentiment useful? (honest test)
When the log has at least 40 dated observations, regress the next-period gold log return on lagged sentiment, report the coefficient, its t-statistic and out-of-sample improvement, and set the sentiment weight from the data. When the log is shorter, use a user-set weight (default 0%, slider 0% to 3%) and state clearly that the effect is an assumption.

## 6. Evaluation and transparency screen

Walk-forward (expanding window) backtest over the most recent 60 monthly origins (or 500 trading days), horizons 1, 3, 6 months (or 1, 5, 21, 63 trading days). For each model and horizon report:
- MAE, RMSE, MAPE on price; MASE versus random walk; **skill score = 1 minus (model RMSE / random-walk RMSE)**;
- Directional accuracy (only counted when the model predicts a non-zero move) with a binomial test p-value against 50%;
- **Diebold-Mariano test** versus the random walk (squared error loss, Newey-West variance) with p-value;
- 80% and 95% range coverage and average width;
- Pinball (quantile) loss for the 10th, 50th, 90th percentiles.
Add a plain-English verdict per model: "Beats no-change", "No better than no-change", or "Worse than no-change", based on the Diebold-Mariano p-value at the 10% level. Show a ranked table and a chart of cumulative squared-error difference versus the random walk. Add a **rolling 12-month performance** line so users can see when models stopped working.

## 7. Decision support for a refiner

- **Hedging module**: inputs are inventory (kg or oz), current hedge ratio, base hedge policy, horizon and cost of hedge (% per annum, blank by default). Outputs: market value, value at risk at 95% for the horizon from the calibrated distribution, expected shortfall, suggested hedge ratio using a transparent rule (base policy plus or minus 10 or 20 points when the model outlook is more than 0.2 or 0.5 standard deviations from the current price AND the model has beaten the random walk in the backtest; otherwise keep the base policy), and the quantity to add or remove.
- **Inventory cover module**: inputs are monthly sales volume, lead time, safety stock months and a price-demand response slider (default -0.5, explained). Output the cover target and the gap to current stock. State that demand is a price-response assumption, not a forecast from demand data, and allow the user to upload monthly sales history as CSV, in which case fit a simple seasonal model (month-of-year factors plus trend) and use it instead.
- **Scenario table**: base, bear (10th percentile path) and bull (90th percentile path) with the effect on inventory value and hedge result.

## 8. Screens and layout

1. **Overview**: KPI cards (latest price with as-of time, forecast and range for chosen horizon, volatility, sentiment, model verdict) and the fan chart.
2. **Forecast**: controls for horizon, model, range method, drift window, sentiment weight; model comparison chart; the probability tool.
3. **Backtest**: section 6.
4. **Sentiment**: section 5.
5. **Hedging and Inventory**: section 7.
6. **Data**: embedded data summary, CSV upload, FRED keys, latest-price fetch, data-quality report, export of the forecast table as CSV.
7. **How to use and install**: render the README content inside the app.

Add a one-paragraph "How to read this page" help panel on each screen in plain language for a non-technical finance user.

## 9. Code quality and tests

- Folder structure: `src/models/*.ts`, `src/data/*`, `src/components/*`, `src/pages/*`, `src/lib/gemini.ts`, `src/lib/stats.ts`, `src/tests/*`.
- Use Vitest unit tests for: log/exp round trips, AR coefficient recovery on simulated data, Holt on a known linear series, GARCH recovering known parameters within tolerance on simulated data, coverage logic, Diebold-Mariano on synthetic data where one model is clearly better, CSV parser edge cases. Provide a "Run self-tests" button in the app that runs lightweight in-browser versions of the key checks and shows pass or fail.
- No look-ahead: add an automated test proving that forecasts at origin t are identical whether or not data after t exists.
- Handle all errors with friendly messages. No console errors on load.

## 10. Installation and running instructions (must be included in the README and in the in-app "How to use and install" page)

Write step-by-step instructions for a non-programmer, with numbered steps and what they should see after each step:

**A. Run it inside Google AI Studio (easiest, nothing to install)**
1. Open aistudio.google.com and sign in with a Google account.
2. Choose Build, paste this whole prompt, and click Run or Generate.
3. When the app preview appears, open the Data screen and check the "as of" date and the data-quality report.
4. Click Fetch latest with Gemini to update the spot price, or type it in.
5. Use Share or Deploy to publish a link, and explain how to save the project.

**B. Run it on your own computer (optional)**
1. Download or export the project from AI Studio as a ZIP, or push it to GitHub, and unzip it.
2. Install Node.js LTS from nodejs.org (screenshots not needed; give the exact download choice for Windows).
3. Open a terminal in the project folder and run `npm install`, then create a file named `.env.local` containing `GEMINI_API_KEY=your_key_here` (explain where to get a free key from Google AI Studio), then run `npm run dev` and open the address printed in the terminal.
4. How to build a static version with `npm run build`, and how to run the tests with `npm test`.
5. A troubleshooting table: blank page, "API key not valid", CORS errors from FRED, corporate firewall blocking installs (suggest using AI Studio preview, or building on a personal machine and copying the `dist` folder), and what to do when the latest-price fetch looks wrong.

**C. Daily routine (5 minutes)**: update the spot price, paste new headlines, score them, glance at the model verdict and coverage table, read the hedging suggestion. Include a weekly routine for adding fresh CSV data and a monthly routine for reviewing the backtest.

Also include a "Limits and honest expectations" section explaining that the app improves decisions by quantifying uncertainty, that forecasts of gold over weeks and months are inherently uncertain, and listing what would improve accuracy (daily data, macro drivers, a long sentiment history).

## 11. Acceptance criteria (verify before you finish)

- The app builds and runs with no errors and works with only the embedded data.
- Every forecast shows range, model name, backtest skill and as-of date.
- Backtests contain no look-ahead and tests prove it.
- The coverage table shows 80% ranges landing within 7 points of 80% in the backtest using the conformal method, or flags clearly when they do not.
- Sentiment and driver models are disabled by default unless their out-of-sample tests show benefit.
- The README and in-app guide contain the full install and run instructions above.
- No claims of near-100% accuracy anywhere in the UI or documentation.

When finished, reply with: a short summary of the architecture, the list of files, how you handled the accuracy rule, and any assumptions you made.

## APPENDIX A: Embedded monthly gold price data (USD per troy ounce)

Format: year followed by 12 monthly averages Jan to Dec (2026 has 10 values, Jan to Oct). Source: World Bank Commodity Markets (Pink Sheet) via DataHub, public domain (ODC-PDDL).

2000: 284, 300, 286, 280, 275, 286, 282, 274.47, 274, 270, 266, 271
2001: 265, 262, 263, 260, 272, 270, 268, 272, 283, 283, 276, 276
2002: 282, 296, 294, 303, 314, 321, 313, 310, 319, 317, 319, 332
2003: 357, 359, 341, 328, 356, 356, 351, 360, 379, 379, 390, 407
2004: 414, 405, 407, 403, 384, 392, 398, 401, 405, 420, 439, 442
2005: 424, 423, 434, 429, 422, 431, 424, 438, 456, 470, 477, 510
2006: 550, 555, 557, 611, 675, 596, 634, 633, 598, 586, 628, 630
2007: 631, 665, 655, 679, 667, 656, 665, 665, 713, 755, 806, 803
2008: 890, 922, 968, 910, 889, 889, 940, 839, 830, 807, 761, 816
2009: 859, 943, 924, 890, 929, 946, 934, 949, 997, 1043, 1127, 1135
2010: 1118, 1095, 1113, 1149, 1205, 1233, 1193, 1216, 1271, 1342, 1370, 1391
2011: 1360, 1375, 1423, 1481, 1513, 1529, 1573, 1759, 1772, 1666, 1739, 1640
2012: 1654, 1745, 1676, 1649, 1589, 1599, 1594, 1630, 1745, 1747, 1722, 1685
2013: 1672, 1628, 1593, 1488, 1414, 1343, 1286, 1352, 1349, 1317, 1276, 1222
2014: 1244, 1300, 1336, 1298, 1289, 1279, 1311, 1295, 1237, 1222, 1175, 1201
2015: 1251, 1227, 1179, 1199, 1199, 1182, 1128, 1118, 1125, 1159, 1086, 1076
2016: 1098, 1200, 1245, 1242, 1261, 1276, 1337, 1340, 1327, 1267, 1238, 1157
2017: 1192, 1234, 1231, 1267, 1246, 1260, 1237, 1283, 1314, 1280, 1282, 1264
2018: 1331, 1331, 1325, 1335, 1303, 1282, 1238, 1202, 1198, 1215, 1221, 1250
2019: 1292, 1320, 1301, 1286, 1284, 1359, 1413, 1500, 1511, 1495, 1471, 1479
2020: 1561, 1597, 1592, 1683, 1716, 1732, 1847, 1969, 1922, 1900, 1866, 1858
2021: 1867, 1808, 1718, 1760, 1850, 1835, 1808, 1785, 1775, 1777, 1822, 1790
2022: 1816, 1856, 1948, 1937, 1849, 1837, 1733, 1765, 1681, 1664, 1725, 1798
2023: 1898, 1855, 1913, 2000, 1992, 1943, 1951, 1919, 1916, 1916, 1984, 2026
2024: 2034, 2023, 2158, 2331, 2351, 2326, 2398, 2470, 2571, 2690, 2651, 2648
2025: 2710, 2895, 2983, 3218, 3309, 3353, 3340, 3368, 3668, 4058, 4087, 4309
2026: 4753, 5020, 4856, 4721, 4587, 4228, 4073, 4411, 4319, 4105
