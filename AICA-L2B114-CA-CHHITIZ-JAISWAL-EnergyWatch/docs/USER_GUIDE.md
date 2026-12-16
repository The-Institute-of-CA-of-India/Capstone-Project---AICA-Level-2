# EnergyWatch user guide

## Start

Install Python 3.11/3.12, extract the complete project, and use the launcher for your operating system or the commands in README.md. Keep the terminal open while using the dashboard. The app binds to localhost in the supplied launchers. Installation downloads packages; normal analysis does not call an AI API.

## Explore the sample

1. Open the dashboard. The synthetic sample is selected automatically.
2. Keep tariff 8, sensitivity 3 and minimum excess 15% for the documented validation result.
3. Inspect the KPI cards and the red anomaly markers.
4. Open Investigation register. It shows anomalies plus all idle consumption review days. Tick Show all valid days to see the complete data.
5. Move the sensitivity slider upward. Expected consumption remains the same; statistical tolerance increases. The percentage floor may dominate, so some slider changes will not change the flag count.
6. Change the tariff. Consumption/flags do not change; cost estimates do.
7. Select a display period. All KPIs, charts and analysis exports reflect that period. The baseline continues to use the entire input/reference file.
8. Open Method & exports to download the workbook, daily CSV and report.

## Use your readings

Use one record per date and daily kWh consumption. Convert cumulative meter readings into daily differences before upload. Use a consistent production unit; do not mix tonnes and pieces. If production mix differs substantially, analyse a comparable line/product separately.

Choose Upload your data and select a CSV or XLSX (first worksheet, maximum 10 MB). Map date and energy columns; map optional fields if available. Dates must use YYYY-MM-DD. Remove thousands separators/currency text from numeric cells. Blank/invalid supplied production or hours fields exclude that row; omit the entire optional field when unavailable.

All duplicate-date rows are excluded until consolidated. Missing calendar days are reported without being filled. Review Data quality before trusting KPIs. Source row numbers count the header as row 1.

At least five valid operating readings are needed. Fourteen or more reference readings are preferred; three to six months is a more useful starting history. With no production field, consumption-only analysis is available.

## Historical reference

Expand Optional: use a separate historical reference file. Upload a representative, preferably earlier, known-normal period and map its columns. The app does not enforce chronology or guarantee normality. Avoid mixing sites/products or including events that should not define normal operation. A reference file without production disables production adjustment. Reference validation uses the same rules; any reference-file quality issue must be corrected before the baseline is fitted.

## Interpret results

- Expected kWh: model baseline, not a physical engineering guarantee.
- Threshold kWh: expected plus the larger of the statistical and percentage tolerance.
- Excess kWh: positive difference between actual and expected; may appear on unflagged days too.
- KPI flagged excess: sums excess only on anomaly days.
- Idle review: positive consumption at zero production. Legitimate standby loads can explain it.
- Energy intensity: daily kWh/units only where production > 0; period intensity includes all energy, including idle energy.
- Cost: consumption multiplied by the flat tariff. Set the currency label separately.

Investigate meter accuracy, operating hours, product mix, maintenance, weather and standby equipment before assigning a cause or calculating verified savings.

## Troubleshooting

- Python not found: install Python and enable its PATH option; on Windows the launcher uses `py -3`.
- Module not found: run `python -m pip install -r requirements.txt` in the same virtual environment used to start Streamlit.
- Port 8501 occupied: add `--server.port 8502` to the run command.
- No valid rows: check ISO dates, numeric fields and duplicate dates.
- No anomalies: reduce tolerances cautiously and inspect the baseline; a normal dataset may contain none.
- Workbook export: needs openpyxl; reinstall requirements if missing.
- Stop application: Ctrl+C in its terminal. The app does not save uploads to a database; keep your downloaded results.
