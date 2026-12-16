# Validation evidence

## Reproduce

From the EnergyWatch folder, after installing requirements:

```bash
python generate_sample.py
python -m unittest discover -s tests -v
python verify_sample.py
```

The generator overwrites only the supplied demonstration CSV files. Verification recreates sample outputs in examples/.

## Synthetic benchmark

Dataset: seed 42; 90 days; 77 production days and 13 zero-production days. Ground truth is held in a separate file and never supplied to the model. Defaults: tariff 8, sensitivity 3, percentage tolerance 15%.

| Measure | Observed result |
|---|---:|
| Planted anomalies | 5 |
| True positives | 5 |
| False positives | 0 |
| False negatives | 0 |
| Synthetic precision / recall | 100% / 100% |
| Total energy | 113,274.67 kWh |
| Production | 40,468 units |
| Flagged excess estimate | 2,867.62 kWh |
| Flagged excess cost at tariff 8 | 22,940.94 currency units |

The fitted model uses the same 90-day input for exploratory analysis. This is not an independent holdout benchmark. Planted additional energy and fitted excess need not match exactly because normal noise and baseline estimation remain. Do not generalise these metrics to field data.

## Automated checks

- All 90 valid sample rows retained; exact match to five planted anomaly dates.
- Higher tariff scales costs without changing the baseline; increasing sensitivity cannot add flags.
- Higher production on a clean linear example does not itself trigger anomalies.
- Insufficient idle reference history produces blank estimates instead of invented values.
- Consumption-only and constant-production fallbacks remain usable.
- Missing required columns, too few operating days and invalid tariffs are rejected.
- Invalid-input demo excludes six rows and retains five; every duplicate-date row is excluded.
- Export workbook opens, includes five sheets and treats formula-like note text as text.
- Period summaries reconcile to the selected daily data.
- Streamlit application loads the default sample, changes sensitivity without exceptions and shows the upload empty state.

Results from the actual execution are saved in TEST_RUN.txt. Machine-readable benchmark results are in examples/validation_metrics.json.

## Manual participant checks before submission

Run the app on the target operating system; upload a real anonymised file if authorised; inspect workbook values; compare several predictions/costs independently; open the demo link from a signed-out browser. Windows launcher and Windows binary packaging have not been verified on this macOS host.
