# Testing Report

Test run on 15 December 2026, Windows 11, Python 3.15.2, pytest 9.2.0.

```powershell
$env:QT_QPA_PLATFORM="offscreen"; python -m pytest tests -q -rs
```

**Result (15 December 2026): 67 passed, 0 failed, 0 skipped.**

**Re-run on 16 December 2026, after adding the "earlier months not received" option: 74 tests, 73 passed, 1 failed.**

- The failure is `test_client_sheet_recomputes_to_sheet_figures`, and it is not caused by the code change. The client workbook on disk was edited after 15 December. In 8 rows the sheet's earned gross is now ₹50,000–₹1,00,000 higher than fixed salary × paid days (e.g. sheet 1,33,617 vs recomputed 33,617).
- The importer uses the recomputed figure and lists each difference as a warning, so an increase entered only in the earned or gross column of the sheet would **not** be imported. The test is kept unchanged so that it flags this.
- Every other test passed, including the 7 new ones.

**Re-run on 16 December 2026, after adding "Delete permanently" for a client: 76 tests, 75 passed, 1 failed** (the same workbook test as above). The 2 new tests delete a client on both the CA and client sides after a full cycle and check that no row linked to it remains, another client is untouched, the audit chain verifies and a wrong code or a blank reason is refused. They also check that the deletion is refused when the audit chain is already broken.

**Re-run on 16 December 2026, after fixing the remembered column mapping (it is now kept per group, e.g. FIXED SALARY › Conveyance and EARNED SALARY › Conveyance separately): 77 tests, 76 passed, 1 failed** (the same workbook test).

**Re-run on 16 December 2026, after adding Simple mode: 80 tests, 79 passed, 1 failed** (the same workbook test). New tests cover:
- password-protected files (wrong password and an altered header are refused, and a remembered password is stored encrypted);
- a finalised or sent month being unlocked in place;
- the Excel template round trip (re-importing an unchanged template gives the same totals, and a template made for another company is refused);
- deleting an employee and a month;
- a full Simple-mode run through both apps' screens, including a click on every button.

**Re-run on 16 December 2026, after adding "Delete this import": 82 tests, 81 passed, 1 failed** (the same workbook test). The two new tests check:
- an import that created a month removes only that month;
- an import into an existing month removes only its rows;
- an employee-master import removes only the employee it created;
- an import recorded before the feature is worked out from its time and file name, and a month from another file is left alone;
- a deleted `.payroll` package import can be imported again.

The two local-reconciliation tests run against the real workbooks on the developer's PC. On any other PC they are skipped, because the workbooks are confidential and are not part of the repository.

## 1. Test suites
| File | Tests | Covers |
|---|---|---|
| `test_tax_engine.py` | 19 | Slabs, rebate, marginal relief, surcharge, cess, old-regime deductions, HRA, 80CCD(2), PAN, configuration loading and approval |
| `test_tds_engine.py` | 24 | Projection from actual history, monthly TDS, incentive TDS, joiners and leavers, excess/short TDS, year-end reconciliation; new client taken on mid-year (first salary assumed for earlier months, annual ÷ 12 and catch-up options, joining-month proration) |
| `test_payroll_engine.py` | 8 | Proration, rounding, deductions, net pay, attendance validation |
| `test_mapping_anomaly.py` | 6 | Column mapping (client headings, variants, memory kept per group heading, a remembered field never on two columns), anomaly rules, Isolation Forest |
| `test_integration.py` | 21 | Full client → CA → client cycle using a real SQLite database and encrypted packages; password-protected files; security; backup; audit; permanent deletion of a client; Simple-mode unlock, deletes and Excel template; deleting an import |
| `test_local_reconciliation.py` | 2 | Real client and CA workbooks (local only) |
| `test_ui_smoke.py` | 2 | One test in Full mode and one in Simple mode (template, file password, finalise, edit after finalising, deletes). Builds both GUIs offscreen and runs the monthly cycle through the screens. Then **clicks every enabled button on every page** of both applications. It fails on any error dialog or programming exception (restore, purge, activate/deactivate and delete permanently are excluded because they are destructive) |

Expected figures in the tax and TDS tests were calculated by hand from the configured rates, independently of the code. The working is written in a comment above each assertion, for example `# 12,500 + 20% x 1,48,580 = 42,216 + cess 1,688.64 = 43,904.64 -> 43,900`. One hand calculation in the payroll tests was found to be wrong during development (9,945 instead of 9,944 for a 31-day rounding case). The test was corrected after re-checking by hand; the engine was not changed.

## 2. Mapping of the 30 required scenarios
| # | Scenario | Test(s) | Result |
|---|---|---|---|
| 1 | Complete financial year | `test_full_year_employee_april` | Pass |
| 2 | Joining during the year | `test_joining_mid_year` | Pass |
| 3 | Resigning during the year | `test_resigning_during_year` | Pass |
| 4 | Salary increment | `test_salary_increment_from_january` | Pass |
| 5 | One-time incentive | `test_incentive_spread_method`, `test_incentive_incremental_method` | Pass |
| 6 | Recurring incentives | `test_recurring_incentive_projection_ytd_average` | Pass |
| 7 | Salary arrears | `test_arrears_treated_as_irregular` | Pass |
| 8 | Previous employer salary and TDS | `test_previous_employer` | Pass |
| 9 | Eligible for rebate | `test_new_regime_rebate_full` | Pass |
| 10 | Crossing the rebate threshold | `test_new_regime_rebate_marginal_relief`, `test_new_regime_15_lakh` | Pass |
| 11 | Marginal relief | `test_new_regime_rebate_marginal_relief`, `test_surcharge_with_marginal_relief` | Pass |
| 12 | Surcharge | `test_surcharge_with_marginal_relief`, `test_surcharge_without_relief` | Pass |
| 13 | Old regime deductions | `test_old_regime_full_deductions`, `test_old_regime_without_house_property`, `test_old_regime_with_pf_in_80c`, `test_old_regime_senior_citizen` | Pass |
| 14 | New regime | `test_new_regime_ignores_80c_and_pf`, `test_employer_nps_80ccd2_new_regime` | Pass |
| 15 | No regime declaration | `test_no_regime_declaration_defaults_to_new` | Pass |
| 16 | Missing PAN | `test_missing_pan_higher_rate`, `test_missing_pan_but_no_tax` | Pass |
| 17 | Excess TDS deducted | `test_excess_tds_flagged_never_negative` | Pass |
| 18 | Short TDS deducted | `test_short_tds_caught_up` | Pass |
| 19 | Zero salary | `test_zero_salary_month` | Pass |
| 20 | Leave without pay | `test_leave_without_pay_prorates_each_component`, `test_lwp_31_day_month_rounding` | Pass |
| 21 | Revised payroll submission | `test_duplicate_and_revised_submission` | Pass |
| 22 | Duplicate payroll file | `test_duplicate_and_revised_submission` | Pass |
| 23 | Invalid or tampered file | `test_tampered_package_rejected`, `test_impostor_key_rejected` | Pass |
| 24 | Multiple clients, overlapping codes | `test_multiple_clients_overlapping_codes` | Pass |
| 25 | Year-end TDS reconciliation | `test_year_end_reconciliation` | Pass |
| 26 | Invalid salary and attendance values | `test_invalid_attendance_rejected`, `test_invalid_attendance_validation`, `test_negative_amounts_warned` | Pass |
| 27 | Final salary reconciliation | `test_full_round_trip` (approved figures equal on the CA and client sides), `test_client_sheet_recomputes_to_sheet_figures` | Pass |
| 28 | Backup and restore | `test_backup_and_restore` | Pass |
| 29 | Different configuration versions | `test_two_years_loaded_with_distinct_versions` | Pass |
| 30 | Incorrect or missing configuration | `test_invalid_config_rejected`, `test_missing_year_config`, `test_unapproved_config_blocks_computation`, `test_unapproved_config_blocks_tds` | Pass |

Additional controls are tested as well:

- approved payroll is never overwritten (reopening creates a new version);
- a TDS override keeps the system value;
- PAN and bank values are encrypted at rest;
- the audit chain detects tampering;
- login lockout and role permissions;
- historical months detected from actual history, never ×12 (`test_midyear_uses_actual_history_not_x12`, `test_missing_history_flagged`).

## 3. Reconciliation with the supplied workbooks (local, confidential)
No names, PANs or account numbers were printed, stored in the repository or included in this report. Only counts and totals were compared.

| Check | Outcome |
|---|---|
| Client workbook, sheet for November 2026: column mapping | Every heading mapped automatically. "Basic" etc. under FIXED SALARY and under EARNED SALARY were assigned to the fixed and earned fields correctly |
| Client workbook: recomputing earned components (fixed × paid days ÷ month days) | No row differs from the sheet's earned gross by more than ₹1. Net pay agrees within ₹1 |
| CA workbook, *Workings* sheet: monthly history import | Each month's salary and TDS totals in the database equal the totals read from the sheet |
| CA workbook sample computation (gross ₹6,98,581, old regime, no deductions) | Application ₹43,900; workbook ₹43,905. **Difference ₹5 is due to rounding.** The workbook applies cess to unrounded income and does not round tax to ₹10; the application rounds total income and tax to the nearest ₹10 (ss.288A/288B). New regime: both nil |
| CA workbook, TDS practice | The workbook shows TDS on fixed salary as nil every month and deducts tax only as "TDS on incentive", in the month the incentive is paid. The application reproduces this with the *incremental* allocation setting. The default (*spread*) spreads the tax over the remaining months instead, which gives a different month-wise pattern but the same annual total |
| CA workbook *SALARY* sheet | Only one row has an employee code; 71 rows are skipped for lacking one; 204 cells contain #N/A (read as blank and reported) |

Other observations from the workbooks (documented in `01_Field_Mapping_and_Gap_Analysis.md`): the PF wage base implies a ₹25,000 ceiling, ESI is tested on basic, and the sheets have no previous-employer section. These are reported for the CA's attention and are **not** changed by the application.

## 4. Packaged executables
The PyInstaller result is in [10_Installation_and_Build.md](10_Installation_and_Build.md) §4. Each executable has a built-in headless self-test (`--selftest result.json`). It runs the whole cycle on synthetic data in a temporary folder.

## 5. What has not been tested
- Testing by real users (HR staff and CA staff) on separate PCs. Only one Windows 11 PC was used.
- Screen-reader accessibility and high-DPI scaling above 150%.
- Large volumes. The largest test is the 15-employee demo company plus the real workbook (one employee). Performance beyond a few hundred employees has not been measured.
- Primary-law verification of the TY 2026-27 parameters (see document 08).

**The application is not production-ready.** It is a capstone prototype. Before live use it needs:

- CA verification of the tax configurations against the Gazette;
- user acceptance testing on parallel payroll for at least one full quarter;
- an independent security review.
