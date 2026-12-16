# EnergyWatch — capstone project report

**Participant:** CA. CHHITIZ JAISWAL  
**Membership number:** 304409  
**AICA Level 2 batch / location:** AICA - L2B114 - COE KOLKATA  
**Demonstration video:** [Insert link]

## Problem statement

Factories often review monthly electricity bills without connecting daily consumption to production. High consumption may be justified by increased output, while unnecessary standby load or an unusual operating day may go unnoticed. A daily review tool can direct investigation toward readings that differ from a reasonable baseline.

## Objective and intended users

Provide plant managers, operations teams and energy reviewers with a repeatable way to upload readings, understand consumption patterns, identify unusual days and export evidence. The prototype supports one site and one consistent production measure at a time.

## Implemented solution

EnergyWatch validates CSV/Excel readings and estimates expected daily energy use. It adjusts for production where feasible and treats zero-production days separately. It shows interactive trends, KPIs, an investigation register and exportable results. Thresholds and tariffs are user-adjustable. An optional historical reference file separates baseline fitting from the period being reviewed.

## Technologies and architecture

- Python: application and analysis logic.
- Streamlit: local browser interface, controls, uploads and downloads.
- pandas / NumPy: validation, calculations and robust statistical fitting.
- Plotly: interactive charts.
- openpyxl: formatted Excel exports.
- unittest / Streamlit AppTest: automated verification.

Flow: CSV/XLSX → column mapping → validation → baseline fitting → anomaly scoring → dashboard → Excel/CSV/report export.

The application uses no external AI API. Its intelligence is explainable statistical detection. AI-assisted software development generated the initial implementation and supporting documentation; the participant must review and validate it before claiming ownership of the final professional judgement.

## Analysis approach

Use a robust line relating operating-day kWh to production, with median fallbacks. Use a separate median for idle-day energy when enough idle readings exist. A flag must exceed both a statistical tolerance and a user-selected percentage tolerance. See METHODOLOGY.md for exact formulas and limitations.

## Demonstration dataset and results

The package contains 90 synthetic days covering 1 September–29 November 2026. It deliberately introduces three operating spikes and two idle spikes. The ground truth is withheld from the analysis inputs. Default settings identify all five planted anomalies with no false positives in this dataset. The result is illustrative and does not establish real-world accuracy.

The examples directory includes an analysis workbook, daily output CSV, management investigation report and machine-readable validation metrics. Tests also verify validation, production adjustment, idle-history handling, cost calculations and export safety.

## Business usefulness

The dashboard prioritises days for review, makes production-related consumption easier to interpret, and quantifies the monetary size of departures from baseline. Actual savings require a verified cause, corrective action and measurement afterward. No savings claim is made from anomaly detection alone.

## Limitations

No adjustment for weather, product mix, start-ups, shift schedules or demand charges. Operating hours are displayed/validated but are not a model predictor. The model can be distorted by persistent abnormal conditions. A reference period should be representative and checked by an operator. Only upper-tail anomalies are flagged; unusually low readings require manual review. The prototype is not a real-time energy management system.

## Future scope

Meter/API integration, separate equipment and product baselines, weather/run-hour predictors, prospective holdout evaluation, user annotations, threshold calibration, time-of-use tariffs and scheduled alerts.

## Participant review and declaration

Before submission, complete: [Describe your role in choosing the problem, checking assumptions, reviewing the generated code, testing the outputs and interpreting the findings.]

All supplied demonstration data is fictional. Replace this paragraph with your own truthful declaration after reviewing the project. Do not claim field deployment, verified savings or independent authorship of AI-generated code unless supported.
