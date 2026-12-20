# Field Mapping and Gap Analysis

**Project:** Payroll Connect, Intelligent Payroll & Tax Compliance System
**Developed by:** CA Chetana Shetty (M.No. 158416, Batch No. 123, Goa)

> **Confidentiality.** This document was prepared from the two client workbooks, which were inspected locally only. No employee name, PAN, bank account, date of birth or client company name is reproduced here. Rows are referred to by their spreadsheet row number only.

---

## 1. Workbooks inspected

| # | File | Format | Library used | Inspection result |
|---|------|--------|--------------|-------------------|
| 1 | `Salary Payout 2026 sent by client.xlsx` | Office Open XML | `openpyxl` (formulas and cached values) | Fully inspected, formulas included |
| 2 | `Salary Sheet working done by CA.xls` | Legacy BIFF8 | `xlrd` 2.0 (values only) | Values inspected. **Formulas could not be inspected.** `xlrd` does not expose formulas, and Microsoft Excel's file-block policy refused to open the legacy file through automation. Section 3 is therefore based on cell values and on recomputing a sample. Formula logic is *inferred*, not observed. |

### 1.1 Client workbook: one sheet, `Nov 26`

* Row 1: Title, "<Company> - Salary Sheet of Nov-2026"
* Row 3: Group headers, EMPLOYEE INFORMATION (D), FIXED SALARY (N:T), EARNED SALARY (U:AC), DEDUCTION DETAIL FROM SALARY (AD:AK)
* Row 4: Column headers (39 columns, A to AM)
* Rows 5 to 46: Employee rows (only row 5 is populated in the copy received)
* Row 47: `TOTAL` row with `SUM` formulas
* Row 52: Free text "Count: 5"

### 1.2 CA workbook: three sheets

| Sheet | Size | Purpose (as observed) |
|-------|------|------------------------|
| `SALARY` | 78 × 35 | Final monthly salary sheet returned to the client (November 2026). It has TDS, TDS on incentive and payable-salary columns, plus "Tax Regime" and free-text "Investment Details". |
| `Workings` | 102 × 86 | Employee-wise annual tax working. Each month from April to March has a group of columns (Salary / Incentive / TDS / Holiday / Subsistence / Health Insurance Perk / Visa-fee adjustment). These are followed by Gross Income, Investments, Total, TDS already deducted (fixed / incentive), TDS on fixed salary (annual / monthly), TDS on incentive, New-regime tax, Old-regime tax, Regime, Deductions (80C, 80D, 24, HRA) and declaration inputs (PPF, LIC, housing-loan principal, mediclaim, home-loan interest, rent, basic, HRA). |
| `Monthwise TDS` | 84 × 41 | Employee × month grid of *TDS on Fixed Salary*, *TDS on Incentive* and *Total TDS*, with a year total. |

---

## 2. Field mapping: client workbook to application

| Excel column | Heading in the workbook | Excel logic | Application field (`monthly_salary` / `employees`) | Notes |
|---|---|---|---|---|
| A | SR | serial | (not stored) | Re-generated on export |
| B | Emp. Code | input | `employees.emp_code` | Unique per company |
| C | NAME OF EMPLOYEE | input | `employees.name` | |
| D | DESIGNATION | input | `employees.designation` | |
| E | DEPARTMENT | input | `employees.department` | |
| F | Empl. Status | input ("Payroll") | `employees.employment_type` | |
| G | PAN | input | `employees.pan` (encrypted at rest) | Blank in the copy received |
| H | DOB | input (date) | `employees.dob` | Drives the age category for the old regime |
| I | D. O. J | input (date) | `employees.doj` | |
| J | Bank Account no. | input | `employees.bank_account` (encrypted) | Blank in the copy received |
| K | MONTH DAYS | input | `monthly_salary.month_days` | |
| L | PAID DAYS | input | `monthly_salary.paid_days` | |
| M | Holiday Days | input | `monthly_salary.holiday_days` | Not used by any formula |
| N | FIXED GROSS | input | `salary_structures.fixed_gross` | |
| O to S | Basic / HRA / Supplementary / Conveyance / Medical | input | `fixed_basic` … `fixed_medical` | |
| T | Monthly Gross Salary | `=SUM(O:S)` | derived (validation) | Duplicates N. The app checks N = T. |
| U to Y | Earned Basic … Medical | `=ROUND(O/K*L,0)` | `earned_basic` … `earned_medical` | Proration policy is configurable per company |
| Z | Holiday Payment | input | `holiday_payment` | |
| AA | INCENTIVES | input | `incentives` | |
| AB | Subsitence Allowance | input | `subsistence_allowance` | Spelling kept in the client-format export |
| AC | Earned Gross Salary | `=SUM(U:AB)` | `earned_gross` | |
| AD | TDS | blank (filled by the CA) | `tds_normal` | |
| AE | TDS on Incentives | blank (filled by the CA) | `tds_incentive` | |
| AF | PF | `=IF(U>25000,3000,ROUND(U*12%,0))` | `pf` (Phase 1: imported or manual) | See gap C-3 |
| AG | VPF | input | `vpf` | |
| AH | ESI | `=IF(O>21000,0,ROUNDUP(U*0.75%,0))` | `esi` (Phase 1: imported or manual) | See gap C-4 |
| AI | Advance | input | `advance_recovery` | |
| AJ | LWF | input (10) | `lwf` | |
| AK | Total Deduction | `=SUM(AD:AJ)` | `total_deductions` | |
| AL | Net in hand Salary | `=AC-AK` | `net_pay` | |
| AM | Eligible for Commission | input ("No") | `employees.incentive_eligible` | |

## 3. Field mapping: CA workbook to application

| Sheet / column(s) | Heading | Application destination |
|---|---|---|
| SALARY K | WORKING DAYS | `monthly_salary.paid_days` |
| SALARY L | Monthly CTC | `fixed_gross` (the heading says *CTC*, but the values equal gross salary) |
| SALARY M to Q | Basic … Medical | earned components |
| SALARY R | Vairable Incentive | `incentives` |
| SALARY S | Holiday Allowance | `holiday_payment` |
| SALARY T | Education Allowance | `other_earnings` |
| SALARY U | Gratuity | `other_earnings` (flagged for CA review) |
| SALARY V | Advance Salary | `other_earnings` (an advance is not salary income when it is a loan, so flagged) |
| SALARY W | Gross Salary | `earned_gross` |
| SALARY X / Y / Z | TDS Adjustment / TDS on Incentive / Total TDS | `tds_normal`, `tds_incentive`, total |
| SALARY AA to AF | Statutory PF / Voluntary PF / ESI / LWF / Health Insurance Deduction / Recovery of Advance | `pf`, `vpf`, `esi`, `lwf`, `other_deductions`, `advance_recovery` |
| SALARY AG | PAYABLE SALARY | `net_pay` |
| SALARY AH | Tax Regime | `tax_declarations.regime` |
| SALARY AI | Investment Details (free text) | `tax_declarations` (structured: 80C, 80D, 80CCD(1B), 24(b), rent) |
| Workings month groups | Salary / Incentive / TDS / Holiday / Subsistence / Health Insurance Perk | Historical `monthly_salary` rows (`source = 'historical_import'`) |
| Workings AY to BM | Gross Income … Regime | Recomputed by the tax engine and stored in `annual_tax_computations` |
| Workings BN to BY | 80C, 80D, 24, HRA, PPF, LIC, Housing-loan principal, Mediclaim, Home-loan interest, Rent, Basic, HRA | `tax_declarations` |
| Monthwise TDS | TDS on Fixed Salary / on Incentive / Total, by month | `monthly_tds` (history) |

---

## 4. Methodology inferred from the CA workbook

1. **Annual gross.** Actual monthly salary from April up to the current month, plus the current monthly salary repeated for the remaining months (the projection), plus all incentives, holiday pay and perquisites paid so far.
   *Check performed:* for the sample employee in `Workings` row 4, 12 × 47,500 + holiday 4,581 + net incentives 1,24,000 = **6,98,581**, which is exactly the "Gross Income" in column AY.
2. **Old regime.** Standard deduction of ₹50,000 and slabs of 0 / 5 / 20 / 30 % with 4 % cess. For the same row, (6,98,581 − 50,000) = 6,48,581 gives tax 42,216.20, plus cess, = **43,905**, which matches column BL.
3. **New regime.** For the same row the taxable income is 6,23,581, below ₹12 lakh, so the section 87A rebate brings tax to **0** (column BK = 0). This matches.
4. **TDS split.** "TDS on fixed salary" is **nil in every month**. All TDS is shown as "TDS on incentive" in the months in which incentives are paid (`Monthwise TDS`). In effect, the incremental annual tax caused by each incentive is deducted in the month of payment, and the tax on fixed salary is deferred.

The application reproduces items 1 to 3. For item 4 it offers both allocation methods (see `documentation/06_Payroll_Computation_Methodology.md`).

---

## 5. Gaps, inconsistencies and possible statutory issues

### 5.1 Client workbook

| Ref | Observation | Risk | Treatment in the application |
|---|---|---|---|
| C-1 | Row formulas exist **only in row 5**. Rows 6 to 46 have none. | New employees added to the sheet would not be calculated. | All calculations are done by the payroll engine. Excel is used for output only. |
| C-2 | Note "Count: 5" (row 52), but only one employee row is populated. | Control total does not agree. | Validation reports the employee count and the submission totals. |
| C-3 | PF formula `IF(U>25000,3000,ROUND(U*12%,0))` uses an implied wage ceiling of ₹25,000. The EPF wage ceiling is ₹15,000 (₹1,800) unless the employer contributes on higher wages voluntarily. PF wages are tested on earned Basic only. Whether supplementary allowance forms part of "basic wages" may need review in the light of judicial precedent on allowances paid universally. | Under- or over-deduction of PF; possible PF wage dispute. | Phase 1: PF is entered or imported **as given** and is not computed. Flagged for the client's PF adviser. |
| C-4 | ESI formula `IF(O>21000,0,…)` tests eligibility on **fixed Basic** (O), while the ESI coverage threshold (₹21,000) relates to **gross wages**. The contribution is computed on earned Basic only, not on gross wages. | Employees with gross pay up to ₹21,000 may be wrongly excluded or under-contributed. | Phase 1: manual or imported. Validation warns when gross ≤ ₹21,000 and ESI = 0. |
| C-5 | Each component is rounded separately (`ROUND(component/K*L,0)`). | Sum of earned components can differ by ±₹1 to ₹4 from the prorated gross. | Rounding policy is configurable: per-component (default, to match the client) or prorate-gross. |
| C-6 | Column T (`SUM(O:S)`) duplicates column N (Fixed Gross) with no cross-check. | A component total that does not match goes unnoticed. | Validation "Fixed gross ≠ sum of components". |
| C-7 | PAN and bank account are blank. | The higher TDS rate for missing PAN (section 206AA / its 2025-Act equivalent) cannot be assessed. Bank payout file cannot be prepared. | Mandatory-field and PAN-format validation. A missing PAN is a *warning* at the client stage and a *TDS review alert* at the CA stage. |
| C-8 | "Holiday Days" (M) is not linked to "Holiday Payment" (Z). | Holiday pay is not traceable to attendance. | Both are captured. An informational alert is shown when holiday days > 0 and holiday payment = 0. |
| C-9 | "Eligible for Commission" exists, but there is no Commission column. | | A separate `commission` field is provided. |
| C-10 | LWF is hard-coded at ₹10. | State LWF periodicity is ignored. | Manual entry (Phase 1). |

### 5.2 CA workbook

| Ref | Observation | Risk | Treatment |
|---|---|---|---|
| A-1 | Formulas could not be inspected (see section 1). | The analysis is inferred from values. | Documented. The engine is independent of the workbook. |
| A-2 | In `SALARY`, Emp. Code and Name are blank for almost all rows. The lookup-driven columns **TDS on Incentive (Y), Total TDS (Z) and PAYABLE SALARY (AG) show `#N/A`** for nearly every row and in the total row. | **Critical.** Net pay and TDS in the returned sheet cannot be relied on. | All figures are computed directly. Every employee is keyed on Emp. Code, which is mandatory and unique. |
| A-3 | In `Workings`, projected months (Nov to Mar), Gross Income, New-/Old-regime tax and TDS columns show `#N/A` for most employees. This is consistent with lookups into `SALARY` failing because of the blank codes. | Annual tax not computed for most employees. | The projection engine uses the salary structure, not lookups. |
| A-4 | Month groups have **different column layouts** (for example Holiday in May and October, Subsistence in April and August, Health Insurance Perk from Sep to Feb, Visa-fee adjustment in March). | Positional formulas are fragile, and a copy-across error is likely. | Each month is a separate record with the same typed fields. |
| A-5 | **TDS on fixed salary is nil all year.** TDS is deducted only in incentive months, in amounts that are a large share of the incentive (in one sample month, about 74 % of the incentive). | The section 192 / 392 "average rate" principle supports spreading the estimated tax. Deferring all tax to incentive months gives volatile net pay, and if incentives stop, short deduction (and interest under s.201(1A)) is likely. | Default method: **spread** the remaining liability over the remaining months, and show the incremental tax caused by an incentive as "TDS on Incentives". A company setting "incremental in month of payment" reproduces the existing practice. Both reconcile to the same annual liability. |
| A-6 | Negative values in the Incentive columns (for example −1,000, −2,000). | Recoveries netted against income understate gross salary. Recoveries are not deductible from salary income unless they reverse an earlier excess payment. | Validation warns on negative earnings. Adjustments require a reason. |
| A-7 | "Health Insurance Perk" is included in gross income. | Employer-paid medical insurance premium under an IRDA-approved scheme is generally **not** a taxable perquisite (proviso to section 17(2)). The CA should verify the nature of the payment. | Captured as `perquisites` with a CA-review flag. It is not auto-excluded. |
| A-8 | "Visa Fee Reimbursement Adjustment" appears in the salary of one month. | Reimbursement of business expenditure is not salary. | Map to `other_earnings` only after CA review. Flagged. |
| A-9 | Investment details are kept as **free text** (for example "80C=Rs.1,50,000 80D=…"). | They cannot be used reliably in calculation. Provisional and verified amounts cannot be told apart. | Structured declarations with a *provisional / verified* status and a CA approval. |
| A-10 | Regime = "New" for everyone, while an old-regime tax is computed for some. | | Regime comparison screen. Regime changes need an employee declaration and CA approval. |
| A-11 | Date of joining is held both as Excel serials and as text (for example " March 01, 2021"). | Date logic breaks. | The importer parses both. Invalid dates are rejected. |
| A-12 | One Emp. Code is incomplete (prefix only, no number). Several rows have no Emp. Code. One PAN is "-". One PAN fails the PAN format (10th character is a digit). Two rows share an identical DOB with similar attributes. | Duplicate or unidentifiable employees; TDS credit mismatch in Form 24Q. | PAN regex validation, duplicate detection (rule-based and statistical), and mandatory Emp. Code. |
| A-13 | Unlabelled helper columns (`CA`, `CE`, `CF`, `CH`) and unexplained sub-total rows under the totals. | Audit trail is weak. | Every computed figure is labelled and stored with its calculation version. |
| A-14 | Headings "Monthly CTC" and "Gratuity" appear in the monthly salary sheet. | CTC includes employer costs that are not salary. Gratuity is normally paid on exit (partially exempt under section 10(10)). | Mapped to `fixed_gross` / `other_earnings`, with a review flag. |

---

## 6. Redundant fields

* Client T (Monthly Gross) duplicates N (Fixed Gross). Kept only as a validation cross-check.
* CA `Workings` "Total" (BA) = Gross Income (AY) − Investments (AZ). Investments are not regime-aware, so the field is replaced by the engine's step-wise computation.
* CA `SALARY` "Total TDS" (Z) = X + Y. Kept as a derived figure.

## 7. Conclusion

The application keeps the client's terminology and column order in the final salary sheet export (`reports/salary_sheet.py`). It replaces lookup-based and positional calculations with a deterministic, auditable engine that is configured by year. The two critical gaps (A-2 and A-3, `#N/A` in TDS and payable salary) and the TDS-allocation practice (A-5) are the main reasons for automating the process.
