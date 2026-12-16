# Data dictionary

## Inputs

| Field | Type / unit | Rule |
|---|---|---|
| date | ISO calendar date | Required, YYYY-MM-DD; one site record/day |
| energy_kwh | Number, kWh/day | Required, finite and non-negative; daily consumption |
| production_units | Number, consistent output unit/day | Optional, finite/non-negative if supplied; zero defines idle day |
| operating_hours | Number, hours/day | Optional, 0–24 if supplied; context only, not used to fit baseline |
| notes | Text | Optional operator context; not used to fit baseline |

Excel uploads read only the first sheet. CSV uses a comma delimiter and UTF-8. The sample contains no real names, accounts or sites.

## Derived output

| Field | Meaning |
|---|---|
| source_row | Row in the original file, header included |
| expected_kwh | Baseline prediction, blank for idle days lacking history |
| threshold_kwh | Upper threshold including both tolerances |
| baseline_group | Operating, Idle or All days |
| baseline_available | Whether that row has a usable baseline |
| idle_consumption | Zero output with positive energy; review flag |
| kwh_per_unit | Daily intensity; blank for zero production/missing production |
| excess_kwh | max(actual − expected, 0); blank without baseline |
| is_anomaly | Actual exceeds threshold |
| estimated_excess_cost | excess_kwh × tariff; not verified savings |
| energy_cost | Actual daily kWh × tariff |
| reason | Explanation for flag/status |

## Sample files

- `sample_90_days.csv`: 90 model-input rows; seed 42; 1 September–29 November 2026.
- `sample_ground_truth.csv`: separate expected anomaly labels, type and planted additional kWh. Never passed into model fitting.
- `invalid_rows_demo.csv`: 11 rows with six excluded rows (two duplicate-date rows and four other bad rows); five remain valid.
- `input_template.csv`: header-only template.

The synthetic generator uses operating-day load of approximately 180 + 2.35 × production plus noise; idle days around 110 kWh. These are invented parameters for demonstration, not industry benchmarks.
