"""Excel / CSV imports into the database (employee master, monthly salary, historical workings)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from core.fy import month_days as cal_days, fy_month_index
from core.money import D, ZERO, round_rupee
from core.payroll_engine import FIXED_COMPONENTS, ProrationPolicy
from core.security import sha256_hex
from database.models import MONTHLY_KEYS
from database.repository import Repository, RepositoryError
from import_export.excel_import import Table, apply_mapping, read_workings_history, Sheet
from services import payroll_service as ps

EMPLOYEE_TARGETS = {"emp_code", "name", "designation", "department", "employment_type", "pan", "dob", "doj", "dor",
                    "bank_name", "bank_account", "ifsc", "incentive_eligible", "regime_declared"}


@dataclass
class ImportResult:
    run_id: int | None = None
    employees_created: int = 0
    employees_updated: int = 0
    rows: int = 0
    warnings: list = field(default_factory=list)
    start_year: int | None = None
    month_index: int | None = None
    created_employee_ids: list = field(default_factory=list)


def _employee_payload(rec: dict, existing: dict | None) -> dict:
    data = dict(existing) if existing else {}
    for k in EMPLOYEE_TARGETS:
        if k in rec and rec[k] not in (None, ""):
            data[k] = rec[k]
    if existing:
        data["id"] = existing["id"]
        # do not wipe sensitive data with blanks from a sheet; re-send the stored values only if changed
        if "pan" not in rec or not rec.get("pan"):
            data.pop("pan", None)
        if "bank_account" not in rec or not rec.get("bank_account"):
            data.pop("bank_account", None)
    return data


def import_employees(repo: Repository, company_id: int, records: list[dict], effective_from: str,
                     reason: str, source_file: Path | None = None) -> ImportResult:
    """Create / update employees. With source_file the import is recorded in the import history (an employee
    master import on its own); inside a salary import the caller records it."""
    res = ImportResult()
    with repo.db.transaction():
        for rec in records:
            code = (rec.get("emp_code") or "").strip()
            if not code:
                res.warnings.append(f"Row {rec.get('_row')}: no employee code - skipped.")
                continue
            existing = repo.employee_by_code(company_id, code, reveal=True)
            data = _employee_payload(rec, existing)
            if not data.get("name"):
                res.warnings.append(f"Row {rec.get('_row')}: {code} has no name - skipped.")
                continue
            emp_id = repo.save_employee(company_id, data, reason=reason)
            res.employees_updated += 1 if existing else 0
            res.employees_created += 0 if existing else 1
            if not existing:
                res.created_employee_ids.append(emp_id)
            fixed = {c: rec.get(f"fixed_{c}") for c in FIXED_COMPONENTS if rec.get(f"fixed_{c}") is not None}
            if fixed:
                values = {c: fixed.get(c, 0) for c in FIXED_COMPONENTS}
                values["fixed_gross"] = rec.get("fixed_gross") or sum((D(v) for v in values.values()), ZERO)
                values["pf_monthly"] = rec.get("pf", 0)
                values["pt_monthly"] = rec.get("professional_tax", 0)
                repo.save_structure(emp_id, effective_from, values, reason=reason)
            res.rows += 1
        if source_file is not None:
            repo.record_import(company_id, Path(source_file).name, sha256_hex(Path(source_file).read_bytes()),
                               "employee_master", res.rows, "imported",
                               undo={"employees_created": res.created_employee_ids})
    return res


def import_monthly(repo: Repository, company_id: int, table: Table, mapping: dict[int, str], start_year: int,
                   month_index: int, source_file: Path, historical: bool = False,
                   keep_tds: bool = False) -> ImportResult:
    """Import a monthly salary sheet into a new payroll run.

    historical=True  -> status 'historical' (treated as approved history for TDS projection),
                        imported amounts kept exactly as in the sheet.
    """
    records, problems = apply_mapping(table, mapping)
    res = ImportResult(warnings=list(table.warnings) + problems)
    mapped = set(mapping.values())
    days_default = cal_days(start_year, month_index)
    policy = ps.ProrationPolicy.from_dict(ps.company_settings(repo, company_id)["proration_policy"])
    ym = ps.ym(start_year, month_index)
    with repo.db.transaction():
        emp_res = import_employees(repo, company_id, records, ym, reason=f"Excel import {source_file.name}")
        res.employees_created, res.employees_updated = emp_res.employees_created, emp_res.employees_updated
        res.created_employee_ids = emp_res.created_employee_ids
        run_created = True
        res.warnings += emp_res.warnings
        if historical:
            run_id = repo.create_run(company_id, start_year, month_index, status="historical",
                                     source="historical_import", notes=f"Imported from {source_file.name}")
        else:
            current = repo.latest_run(company_id, start_year, month_index)
            if current and current["status"] in ("draft", "validated", "reopened", "imported", "under_review"):
                run_id = current["id"]
                run_created = False
                res.warnings.append(f"Rows were merged into the existing {current['status']} version "
                                    f"{current['version']}.")
            else:
                run_id = repo.create_run(company_id, start_year, month_index,
                                         status="imported" if repo.get_setting("app_role") == "ca" else "draft",
                                         source="excel", notes=f"Imported from {source_file.name}")
        written: list[int] = []
        has_fixed = any(f"fixed_{c}" in mapped for c in FIXED_COMPONENTS)
        for rec in records:
            code = (rec.get("emp_code") or "").strip()
            if not code:
                continue
            emp = repo.employee_by_code(company_id, code)
            if not emp:
                continue
            vals = {k: rec[k] for k in MONTHLY_KEYS if k in rec and rec[k] is not None}
            vals.setdefault("month_days", days_default)
            days = int(vals["month_days"] or days_default)
            vals.setdefault("paid_days", days)
            paid = D(vals["paid_days"])
            if not has_fixed:
                # sheet carries only earned figures: derive monthly fixed amounts from them
                for c in FIXED_COMPONENTS:
                    earned = D(rec.get(f"earned_{c}"))
                    vals[f"fixed_{c}"] = round_rupee(earned * days / paid) if paid else earned
                res.warnings.append(f"{code}: fixed salary not in sheet - derived from earned amounts "
                                    f"(paid {paid}/{days} days).") if paid and paid != days else None
            if not keep_tds:
                vals["tds_normal"] = 0
                vals["tds_incentive"] = 0
            if historical:
                for c in FIXED_COMPONENTS:
                    vals.setdefault(f"earned_{c}", vals.get(f"fixed_{c}", 0))
                computed = ps.recompute_row({k: vals.get(k, 0) for k in MONTHLY_KEYS}, policy)
                for c in FIXED_COMPONENTS:   # keep the sheet's earned figures for history
                    computed[f"earned_{c}"] = D(vals.get(f"earned_{c}"))
                earned_gross = sum((D(computed[f"earned_{c}"]) for c in FIXED_COMPONENTS), ZERO) + \
                    sum((D(computed.get(k)) for k in ("holiday_payment", "incentives", "commission", "bonus",
                                                       "subsistence_allowance", "overtime", "arrears",
                                                       "other_earnings")), ZERO)
                computed["earned_gross"] = earned_gross
                ded = sum((D(computed.get(k)) for k in ("pf", "vpf", "esi", "lwf", "professional_tax",
                                                          "advance_recovery", "loan_recovery", "other_deductions",
                                                          "tds_normal", "tds_incentive")), ZERO)
                computed["total_deductions"] = ded
                computed["net_pay"] = earned_gross - ded
                if "earned_gross" in rec and rec["earned_gross"] is not None and D(rec["earned_gross"]) != earned_gross:
                    res.warnings.append(f"{code}: sheet gross {D(rec['earned_gross'])} differs from sum of "
                                        f"components {earned_gross}.")
            else:
                computed = ps.recompute_row({k: vals.get(k, 0) for k in MONTHLY_KEYS}, policy)
                if "earned_gross" in rec and rec["earned_gross"] is not None and \
                        abs(D(rec["earned_gross"]) - computed["earned_gross"]) > 1:
                    res.warnings.append(f"{code}: sheet earned gross {D(rec['earned_gross'])} vs recomputed "
                                        f"{computed['earned_gross']} - recomputed figure used.")
            repo.upsert_monthly(run_id, emp["id"], {k: computed[k] for k in MONTHLY_KEYS}, log=False)
            written.append(emp["id"])
            res.rows += 1
        undo = {"employees_created": res.created_employee_ids,
                "runs_created": [run_id] if run_created else [],
                "rows_written": {} if run_created else {str(run_id): written}}
        repo.record_import(company_id, source_file.name, sha256_hex(Path(source_file).read_bytes()),
                           "excel_history" if historical else "excel", res.rows, "imported", undo=undo)
    res.run_id = run_id
    res.warnings = [w for w in res.warnings if w]
    return res


def import_workings_history(repo: Repository, company_id: int, sheet: Sheet, upto_month: int,
                            source_file: Path) -> ImportResult:
    """Import the CA's April-onward 'Workings' sheet as historical months (status 'historical')."""
    fy, records, warnings = read_workings_history(sheet)
    if fy is None:
        raise RepositoryError("Could not identify the financial year in the Workings sheet: " + "; ".join(warnings))
    res = ImportResult(warnings=warnings)
    runs: list[int] = []
    by_month: dict[int, list] = {}
    for r in records:
        if r.month_index <= upto_month:
            by_month.setdefault(r.month_index, []).append(r)
    with repo.db.transaction():
        for m, recs in sorted(by_month.items()):
            run_id = repo.create_run(company_id, fy, m, status="historical", source="historical_import",
                                     notes=f"Historical month from {source_file.name}")
            runs.append(run_id)
            days = cal_days(fy, m)
            for r in recs:
                emp = repo.employee_by_code(company_id, r.emp_code)
                if not emp:
                    emp_id = repo.save_employee(company_id, {"emp_code": r.emp_code, "name": r.name,
                                                             "pan": r.pan if len(r.pan) == 10 else ""},
                                                reason="Created from historical workings")
                    res.employees_created += 1
                    res.created_employee_ids.append(emp_id)
                else:
                    emp_id = emp["id"]
                salary = D(r.salary)
                vals = {"month_days": days, "paid_days": days,
                        "fixed_other_allowance": salary, "earned_other_allowance": salary,
                        "incentives": D(r.incentive), "holiday_payment": D(r.holiday),
                        "subsistence_allowance": D(r.subsistence), "perquisites": D(r.perquisites),
                        "other_earnings": D(r.other), "tds_normal": D(r.tds), "tds_incentive": 0}
                gross = salary + D(r.incentive) + D(r.holiday) + D(r.subsistence) + D(r.other)
                vals.update(earned_gross=gross, total_deductions=D(r.tds), net_pay=gross - D(r.tds))
                repo.upsert_monthly(run_id, emp_id, vals, remarks="Historical lump-sum salary (component split "
                                                                  "not available in workings)", log=False)
                res.rows += 1
        repo.record_import(company_id, source_file.name, sha256_hex(Path(source_file).read_bytes()),
                           "ca_workings_history", res.rows, f"months 1..{upto_month}",
                           undo={"runs_created": runs, "employees_created": res.created_employee_ids})
    res.warnings.append("Historical salary is held as a single amount per month (the workbook has no component "
                        "split); old-regime HRA / 80CCD(2) computations need the structure to be entered.")
    return res


def import_template(repo: Repository, company_id: int, path: Path, unlock: bool = False) -> ImportResult:
    """Import a filled Payroll Connect salary template (fixed headings, no mapping screen).
    The month and company are read from the template itself. unlock=True (simple mode): a month that was
    already sent / finalised is made editable again and updated in place instead of creating a new version."""
    from import_export import salary_template as st
    table, mapping, sy, mi, code = st.read_template(Path(path))
    company = repo.get_company(company_id)
    if code.strip().upper() != company["code"].upper():
        raise RepositoryError(f"This template was made for company {code}, not {company['code']}. Select that "
                              "company first.")
    current = repo.latest_run(company_id, sy, mi)
    if unlock and current:
        repo.unlock_run(current["id"], "Updated from the salary template")
    res = import_monthly(repo, company_id, table, mapping, sy, mi, Path(path), keep_tds=False)
    res.start_year, res.month_index = sy, mi
    return res
