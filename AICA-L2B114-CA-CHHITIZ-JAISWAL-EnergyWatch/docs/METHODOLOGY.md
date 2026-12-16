# Detection methodology

## Validation

Strict ISO dates; finite non-negative energy/production; hours 0–24. Every duplicate-date row is excluded to avoid arbitrarily choosing a reading or double-counting. Missing calendar dates are not imputed. Positive production with zero energy is retained with a visible warning.

## Operating baseline

With at least five positive-production reference days, fit `energy = intercept + slope × production` if at least four production values and a range greater than 10% of median production are present. Iteratively refit after trimming residuals outside 3.5 robust standard deviations (up to six iterations). The scale uses `1.4826 × median absolute deviation`, with a 1 kWh minimum. This is an explanatory heuristic, not a calibrated confidence interval.

Reject a final line with negative intercept or non-positive slope; use median operating-day energy/production instead. Limited production variation also uses median intensity. Centre the expected values by the median training residual. Predictions are clipped at zero. Without production in both the input and reference files, use median daily consumption.

## Idle baseline

Zero production defines an idle day. With three or more idle reference days, use their median energy and robust residual scale. With fewer, show positive idle consumption for review and leave expected/excess/cost blank. Never infer that all idle electricity is wasted.

## Flags and cost

`upper threshold = expected + max(sensitivity × robust residual scale, expected × minimum excess % / 100)`

Flag only actual > threshold. Default sensitivity 3; minimum excess 15%. These are demonstration settings and should be calibrated to local operations.

`excess = max(actual − expected, 0)`

`estimated excess cost = excess × flat tariff`

Dashboard flagged-excess KPIs sum only flagged days. Workbook daily rows retain excess estimates even on days within tolerance. All energy cost uses a flat tariff; taxes, demand charges, power factor penalties and time-of-use rates are excluded.

## Reference and filtering

Without a separate reference file, fit on the full uploaded dataset. This is exploratory retrospective analysis, with no holdout performance claim. A separate earlier representative reference file is recommended for prospective review. The app warns on extrapolated production. Display filters never refit the baseline.

## Important limits

A contaminated reference or widespread persistent inefficiency may look normal. No explicit weather, product mix, occupancy, shift or run-hour correction is applied. Low-consumption anomalies are not scored. Nonlinear processes may require another model. Missing fields and dates reduce interpretability. The model does not prove root cause, energy waste, safety issues or savings.
