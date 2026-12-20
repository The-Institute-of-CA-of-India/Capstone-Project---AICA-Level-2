# Ind AS 36 Impairment Test Workbook Generator

**AICA Level 2 Capstone Project**
Prepared by: Vishnu Khandelwal | Membership Number 418701 | AICA L2 Batch 82

> Illustrative tool, not a valuation, impairment conclusion or audit opinion. Outputs depend entirely on the inputs and must be reviewed by a qualified professional.

Offline Streamlit app (no API keys, no internet needed after install). Amounts are INR crore.

## The challenge

Annual goodwill impairment tests are usually built in ad hoc spreadsheets. The pre-tax discount rate, terminal value, recoverable amount and loss allocation are easy to get wrong, and the disclosure note has to be drafted by hand every year.

## The solution

The tool takes a cash-generating unit's carrying amounts and a five-year forecast, runs a value-in-use test under Ind AS 36, allocates any impairment loss, shows sensitivities, and drafts the disclosure note and an Excel working-paper pack.

## Key outputs

- Result summary: value in use, recoverable amount, carrying amount, and headroom or impairment loss
- Allocation table: loss applied to goodwill first, then pro rata to other assets
- Two sensitivity grids (negative headroom in red)
- Break-even discount rate and EBITDA margin
- Draft Ind AS 36 note
- Excel workbook (values only) with sheets: Inputs, Cash Flows, Result, Allocation, Sensitivity, Draft Note
- Chart (PNG download) and a CSV input template

## Powered by

| Layer | Tool |
|---|---|
| Backend | Python 3, pandas, numpy |
| Frontend | Streamlit (runs in the browser on the user's computer) |
| Exports | openpyxl (Excel), matplotlib (chart), CSV template |
| Testing | pytest |
| Build assistant | Claude Code |
| Run mode | Local, offline, no API keys, no data leaves the computer |

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open http://localhost:8501. Tests: `.\.venv\Scripts\python.exe -m pytest -q`

## How to use

1. Click **Load IndiaMART Busy Infotech case** in the sidebar to see a worked example, or enter your own inputs, or upload a CSV (download the template from the sidebar).
2. In the CSV, percentages are written as plain numbers, e.g. `25` for 25%.
3. Review the result, allocation, sensitivity grids and break-even points.
4. Download the Excel workbook and the chart, and copy the draft note.

## What it does

- Pre-tax cash flows, pre-tax discount rate, end-of-year discounting. Cash flow = EBITDA - capex - change in working capital.
- Terminal value = final-year cash flow x (1+g) / (r - g). A discount rate at or below terminal growth is rejected.
- Recoverable amount = higher of value in use and FVLCD (if given), floored at zero.
- Impairment loss goes to goodwill first, then pro rata (on carrying amounts) to the other assets, never below zero and never below an asset's own recoverable amount when entered. Any loss that cannot be placed is shown as unallocated.
- Two sensitivity grids, break-even discount rate and EBITDA margin, a chart (PNG download), a draft Ind AS 36 note, and an Excel workbook (values only).

## Data sources: what is real and what is assumed

The built-in case uses IndiaMART's Busy Infotech cash-generating unit.

- **Disclosed by the company** (IndiaMART consolidated financial statements for FY26, Note 6A, filed with NSE on 30 April 2026): goodwill allocated to Busy Infotech of INR 412.23 crore, pre-tax discount rate of 22.5%, terminal growth of 4%, five-year forecast, and average annual revenue growth of 25.6%.
- **Assumed by the author for illustration** (the company does not disclose them): net identifiable assets of INR 150 crore, base-year revenue of INR 250 crore, EBITDA margin of 25%, capex of 3% of revenue, working capital of 5% of incremental revenue, and the year-by-year growth path (32, 28, 25, 23, 20%).
- Any other company shown in sample files is **fictional** and used only to test the software.

## Testing

Automated tests cover the calculation functions. Expected results were computed independently of the app. With the built-in case (EBITDA margin 25%), the tool should give value in use of about INR 631.88 crore against a carrying amount of INR 562.23 crore, i.e. headroom of about INR 69.65 crore. With a 10% margin, value in use is about INR 182.30 crore and the impairment loss is about INR 379.93 crore, all against goodwill. A discount rate at or below terminal growth must produce an error and no result.

## Assumptions to know

- The case's 150 of net identifiable assets is held under "Other net assets".
- Net working capital and other net assets take part in the pro rata allocation only if their carrying amount is positive.
- In the margin vs growth grid, the growth axis is a shift (in percentage points) applied to every year's growth rate.
- Code layout: calculation functions are at the top of `app.py`; the UI is in `main()`.

## Limitations

- One cash-generating unit at a time, with a five-year forecast.
- The forecast, discount rate and terminal growth are user inputs, not advice.
- Future restructuring and capex that enhances performance must be excluded by the user from the cash flows.
- Illustrative tool: not an audit opinion or valuation report.

## Possible next steps

- Multiple CGUs and corporate asset allocation
- Post-tax to pre-tax discount rate conversion
- Reading assumptions directly from annual reports
