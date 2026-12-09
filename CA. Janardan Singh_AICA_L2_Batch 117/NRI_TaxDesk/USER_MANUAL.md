# NRI TaxDesk - Operating Manual (version 1.4.0)

## Left menu

| Menu | What is inside |
|---|---|
| Upload & Check | Upload one file; every client / financial year in it is computed and checked |
| Client Master | Clients; **Add financial year** starts a year for the selected client |
| Residential Status | Facts (with **tax regime**, return dates and brought-forward losses), preceding 10 years, determination |
| Income Details | Salary, House Property, Business / Profession, Other Sources, **Capital Gains**, Deductions, Supporting Documents, Scope of Total Income |
| DTAA Analysis | **Case analysis** and **Treaty articles** of the NRI's country of residence |
| Foreign Tax Credit | Credit lines (residents only) |
| Tax Computation | Summary, **Checklist**, computation sheet, regime comparison, review points, **TDS and Withholding**, rules used |
| Reports | Preview, PDF, Excel, print |
| Tax Rules, Backup and Restore, Settings | Rules, backup / restore, firm name and demo data |

The **Client / financial year** box at the top (with **Add year** and **Remove year**) appears
only on the screens that work on one client and one year (Residential Status, Income Details,
DTAA Analysis, Foreign Tax Credit, Tax Computation, Reports). There is no separate Tax Cases tab:
every record is entered against a client and a financial year, and that link is created
automatically when you press **Add year** or upload a file that names the client and the year.

## Working with any list

| Button | What it does |
|---|---|
| New | Empty form for a new record |
| Save / Update | Validate and store. The button reads *Update* when a record is selected |
| Edit, View | Edit or read the selected record |
| Delete | Delete the ticked rows (or the selected record) after confirmation; a backup is taken first when several are deleted, and if one cannot be deleted none is |
| Clear, Refresh | Empty the form; reload |
| Upload Excel / Word / PDF | Add records from a file (see below) |
| Template | Save a file in the right layout, optionally with a fictional example |
| Select, Select All, Unselect All | Tick the highlighted rows, every row shown, or none |
| Export selected | Save the ticked rows to Excel |

Search, the two filter boxes and column headings (click to sort) work on every list. Leaving a
form with unsaved changes asks Save / Discard / Cancel. Fields marked `*` are mandatory.
Dates are chosen from a calendar: press **Select date...**, pick the day (the year can
be changed in the calendar), and use **Clear** to remove it. Years in the preceding-years
table and the financial-year boxes are dropdown lists, so nothing has to be typed.

## Recommended workflow

1. **Client Master > Clients** - create the client, including the **country of residence**.
2. **Client Master > Add financial year** (or **Add year** in the header) - choose the client and
   the financial year. That client and year become the active selection.
3. **Residential Status** - facts (including the tax regime), history; the status is
   determined from them.
4. **Income Details** - every source, capital gain, deduction and supporting document.
5. **DTAA Analysis** - treaty articles of the country of residence, then the case analysis.
6. **Foreign Tax Credit** - for residents.
7. **Tax Computation > TDS and Withholding** - tax credits; then **Compute and save**; read the
   **Checklist** and **Review points**.
8. **Reports** - preview, export, print.

## Client and financial year

* The assessment / tax year and governing law follow from the financial year: up to FY 2025-26
  the Income-tax Act, 1961; from FY 2026-27 the Income-tax Act, 2025.
* **Tax regime**, **return due date**, **return filing date** and the **brought-forward losses**
  are entered on Residential Status > Facts. A blank regime means NEW.
* **Copy from earlier year** (Residential Status) brings residency facts, history, salary,
  property and business records forward. Amounts are last year's and must be reviewed.
* **Compare years** (Tax Computation) shows all years of a client side by side.
* **Remove year** (header) deletes the selected year with all of its records and computations.
* Data created by version 1.3.1 or earlier opens unchanged: its regime and losses are still
  used until the Facts record of that year is saved.

## Residential Status

Enter the total days in India for the year (arrival and departure days both count). The 10 preceding years (days and status) are needed for the ordinary-residence tests.
If facts are missing the result is **REVIEW** and nothing is computed. To override, choose a
status under *Professional override* with a reason; it is printed in the report. Uploading a file
on the facts tab fills the form; press **Save facts** after checking.

## Income Details

Every record asks three questions: does it accrue or arise in India, is it received in India,
is it deemed to accrue in India. For a non-resident, income is taxable if any answer is *Yes*; if
none is *Yes* and any is *Unsure*, it is **excluded and flagged** and the computation is marked
PROVISIONAL.

* **Salary** - the higher of salary due and received is used.
* **House Property** - enter whole-property amounts and your ownership %.
* **Business / Profession** - for a non-resident confirm the permanent establishment position.
* **Other Sources** - the income type decides exemption (NRE, FCNR) and special rates.
* **Capital Gains** - one record per transfer, dated in the case year. Select one and press
  **Compute selected** for the working. Exemptions (54, 54EC, 54F, 115F) need the amount and date
  of reinvestment. Losses are set off automatically.
* **Deductions** - 1961 Act section codes are used as labels for both Acts. The new regime allows
  only 80CCD(2) among these.
* **Supporting Documents** - passport, Tax Residency Certificate, Form 10F and so on. They feed
  the Checklist and the report.
* **TDS deducted** on an income form creates a linked entry under *TDS and tax payments*; do not
  enter the same TDS twice.

## DTAA Analysis

The top line shows the NRI's **country of residence** (from the client) and the DTAA between
India and that country.

* **Treaty articles** lists the articles (income categories, article number, rate, taxing
  rights, conditions, documents) for that country; tick *Show the treaties of all countries* to
  see the others. **Upload DTAA articles** accepts Excel, Word or PDF; rows without a country take
  the NRI's country, and you are asked before articles of other countries are imported. New rows
  start with that country filled in. Rates and article numbers are illustrative until you verify
  them with the treaty and mark them.
* **Case analysis** holds one line per category for this case. **Add all articles to this case**
  creates a line for every article of the NRI's country. Open each line to record the TRC, Form
  10F / 41, PE and other conditions and whether to claim the benefit. **Analyse** shows the
  outcome.

A treaty rate replaces domestic tax for interest, dividend and royalty / FTS only when the
benefit is claimed, every condition is *Yes*, and the total tax is lower. Other categories are
advisory.

## Foreign Tax Credit

Available to residents and not-ordinarily-resident persons; the top line shows the status. Enter
the income also under its head. Convert foreign tax to rupees yourself. If the treaty cap is left
blank it is taken from the treaty articles. Credit is the lower of creditable foreign tax and
Indian tax at the average rate; the excess is not carried forward.

## Tax Computation

* **Compute and save**, **Compare regimes**.
* **Checklist** reviews the case across the tabs: residency concluded, income recorded, tax
  credits, treaty articles for the country, analyses missing for income types, TRC / Form 10F
  marked held but not recorded as documents, withholding that does not match the credit
  recorded, foreign tax lines for a non-resident, and missing documents. **ACTION** must be fixed;
  **CHECK** should be looked at.
* **TDS and Withholding** - *TDS and tax payments* are the credits used in the computation (TDS,
  TCS, advance tax, self-assessment tax; give dates for advance tax). *Withholding analysis*
  gives the rate for a payment to the client and never prescribes one when facts are
  insufficient. Treaty country, rate and document status are filled from the client's country,
  the treaty articles and the DTAA analysis. **Add as TDS credit** records the analysed tax as
  deducted (use only if the payer deducted it).

## Reports

**Generate preview** shows the 16-part report: client, case, residency, scope,
income, capital gains, deductions, tax, special-rate income, TDS and withholding, DTAA (with the
treaty articles of the NRI's country), foreign tax credit, net result, and remarks including
supporting documents and the cross-tab data checks. Export to PDF or Excel, or tick the schedules
to export (Select, Select All). **Page setup**, **Print preview** and **Print** use the same data.
Set your firm name under Settings.

## Uploading files

On every data tab **Upload Excel / Word / PDF** adds records for the active client and year (or selected
client). A preview lists each row; double-click a value to correct it, press **Re-validate**, then
**Import valid rows**. Headings not recognised are listed and not imported. Existing records are
never overwritten.

Layouts that can be read: the file from **Template...** (Excel sheet, Word tables, or fillable PDF
form); a Word or PDF table with field names as column headings; a two-column field / value table;
lines of the form `Field name: value`. **Scanned or photographed documents cannot be read, and
Form 16, bank statements, sale deeds and treaties are not interpreted** - copy their figures into
a template. **Upload & Check** takes a whole workbook (a sheet per record type, optionally an
`ExpectedResults` sheet) or a Word / PDF where every record starts with a *Record type* row; it
imports what is new, computes every client-year in the file and marks each MATCHES or DIFFERS.

## Tax Rules

Rates and thresholds per financial year with effective dates, provision, source and status. The
*Value* is JSON, for example `4`, `"12.5"` or `[[400000,0],[null,30]]`. After checking a rule
against the official text press **Mark verified**. **Copy year** drafts a new year (marked
UNVERIFIED). `NOT_CONFIGURED` blocks computations that need the rule.

## Backup and Restore

* **Backup Data** - default folder or one you choose; `NRI_TaxDesk_Backup_YYYYMMDD_HHMMSS.db`.
* On exit you are asked: **Yes** backup, **No** exit, **Cancel** stay.
* **Restore Data** - the file is checked (format, integrity, tables, version), you confirm, your
  current data is backed up automatically, then replaced. A rejected or failed restore leaves
  your data as it was.

Backups contain personal data and are not encrypted.

## Settings

Data location, firm name, demonstration data (load; remove every client whose name ends (DEMO) or
(SAMPLE)) and the Excel import / template tool.

## Troubleshooting

| Message | Action |
|---|---|
| "Residential status is not concluded" | Complete facts / history or record an override |
| "No tax rules are configured for FY ..." | Add or copy rules under Tax Rules, then verify |
| "Select a client and financial year ..." | Choose one in the header, or press **Add year** |
| "There are no treaty articles for ..." | Upload them on DTAA Analysis > Treaty articles |
| Report cannot be written | Close the file in Excel / PDF reader and retry |
| Application cannot start | Check `logs\app.log`; restore the latest backup |
