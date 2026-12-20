"""Orchestration: salary computation, TDS computation, validation and approval for a payroll run."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from core.fy import (fy_month_index, month_days, month_start, month_end, to_date, calendar_year, calendar_month,
                     month_label)
from core.money import D, ZERO
from core.payroll_engine import (FIXED_COMPONENTS, ProrationPolicy, MonthlyInput, compute_month,
                                 ADDITIONAL_EARNINGS, DEDUCTIONS, IRREGULAR_EARNINGS)
from core.tax_config import TaxConfigRegistry, ConfigError
from core.tds_engine import MonthFigures, SalaryStructure, TdsContext, compute_tds, compare_regimes, TdsResult
from core import validators
from database.models import MONTHLY_KEYS, STRUCTURE_KEYS
from database.repository import Repository, RepositoryError

DEFAULT_SETTINGS = {
    "proration_policy": ProrationPolicy().to_dict(),
    "projection_method": "actual_only",     # actual_only | ytd_average | declared
    "tds_allocation": "spread",             # spread | incremental
    "tds_rounding": "nearest",
    # earlier months of the year not received: assume_monthly_share | assume_catch_up | nil
    "missing_history": "assume_monthly_share",
}


def company_settings(repo: Repository, company_id: int) -> dict:
    return {k: repo.company_setting(company_id, k, v) for k, v in DEFAULT_SETTINGS.items()}


def ym(start_year: int, month_index: int) -> str:
    return f"{calendar_year(start_year, month_index):04d}-{calendar_month(month_index):02d}"


def employed_in_month(emp: dict, start_year: int, month_index: int) -> bool:
    doj = _d(emp.get("doj"))
    dor = _d(emp.get("dor"))
    if doj and doj > month_end(start_year, month_index):
        return False
    if dor and dor < month_start(start_year, month_index):
        return False
    return True


def _d(v):
    try:
        return to_date(v)
    except ValueError:
        return None


# --------------------------------------------------------------------- salary
def recompute_row(values: dict, policy: ProrationPolicy) -> dict:
    """Recompute earned components and totals for one monthly row (keeps TDS figures)."""
    inp = MonthlyInput(
        month_days=int(values.get("month_days") or 30),
        paid_days=D(values.get("paid_days")),
        fixed={c: D(values.get(f"fixed_{c}")) for c in FIXED_COMPONENTS},
        earnings={k: D(values.get(k)) for k in ADDITIONAL_EARNINGS},
        deductions={k: D(values.get(k)) for k in DEDUCTIONS},
        lwp_days=D(values.get("lwp_days")), holiday_days=D(values.get("holiday_days")),
        perquisites=D(values.get("perquisites")), employer_nps=D(values.get("employer_nps")),
    )
    res = compute_month(inp, policy)
    res.apply_tds(D(values.get("tds_normal")), D(values.get("tds_incentive")))
    out = dict(values)
    for c in FIXED_COMPONENTS:
        out[f"earned_{c}"] = res.earned[c]
    out["earned_gross"] = res.earned_gross
    out["total_deductions"] = res.total_deductions
    out["net_pay"] = res.net_pay
    out["_warnings"] = res.warnings
    return out


def recompute_run(repo: Repository, run_id: int) -> None:
    run = repo.get_run(run_id)
    policy = ProrationPolicy.from_dict(company_settings(repo, run["company_id"])["proration_policy"])
    with repo.db.transaction():
        for row in repo.run_rows(run_id):
            new = recompute_row({k: row[k] for k in MONTHLY_KEYS}, policy)
            repo.upsert_monthly(run_id, row["employee_id"], {k: new[k] for k in MONTHLY_KEYS}, log=False)


def prepare_run(repo: Repository, company_id: int, start_year: int, month_index: int) -> int:
    """Return an editable run for the month, creating it (pre-filled from master and the
    previous month) if needed. Approved runs are never modified."""
    editable = ("draft", "validated", "reopened")
    run = repo.latest_run(company_id, start_year, month_index)
    if run and run["status"] in editable:
        return run["id"]
    if run and run["status"] in ("submitted",):
        # client revising an already-submitted payroll -> new version copied from the submitted one
        new_id = repo.create_run(company_id, start_year, month_index, notes=f"Revision of version {run['version']}")
        for r in repo.run_rows(run["id"]):
            repo.upsert_monthly(new_id, r["employee_id"], {k: r[k] for k in MONTHLY_KEYS}, log=False)
        return new_id
    run_id = repo.create_run(company_id, start_year, month_index)
    populate_from_master(repo, run_id)
    return run_id


def populate_from_master(repo: Repository, run_id: int) -> int:
    run = repo.get_run(run_id)
    cid, fy, m = run["company_id"], run["fy"], run["month_index"]
    days = month_days(fy, m)
    policy = ProrationPolicy.from_dict(company_settings(repo, cid)["proration_policy"])
    prev_m, prev_fy = (m - 1, fy) if m > 1 else (12, fy - 1)
    prev_run = repo.latest_run(cid, prev_fy, prev_m)
    prev_rows = {r["employee_id"]: r for r in repo.run_rows(prev_run["id"])} if prev_run else {}
    existing = {r["employee_id"] for r in repo.run_rows(run_id)}
    added = 0
    with repo.db.transaction():
        for emp in repo.list_employees(cid, include_inactive=True):
            if emp["id"] in existing or emp["status"] == "Inactive" or not employed_in_month(emp, fy, m):
                continue
            st = repo.structure_as_of(emp["id"], ym(fy, m))
            prev = prev_rows.get(emp["id"])
            vals = {"month_days": days, "paid_days": days}
            doj, dor = _d(emp.get("doj")), _d(emp.get("dor"))
            if doj and month_start(fy, m) < doj <= month_end(fy, m):
                vals["paid_days"] = (month_end(fy, m) - doj).days + 1
            if dor and month_start(fy, m) <= dor < month_end(fy, m):
                vals["paid_days"] = (dor - month_start(fy, m)).days + 1
            for c in FIXED_COMPONENTS:
                if st:
                    vals[f"fixed_{c}"] = D(st.get(c))
                elif prev:
                    vals[f"fixed_{c}"] = prev[f"fixed_{c}"]
            if st:
                vals["pf"] = D(st.get("pf_monthly"))
                vals["professional_tax"] = D(st.get("pt_monthly"))
                vals["employer_nps"] = D(st.get("employer_nps"))
            if prev:
                for k in ("pf", "vpf", "esi", "lwf", "professional_tax", "loan_recovery", "employer_nps", "perquisites"):
                    if not st or k in ("vpf", "esi", "lwf", "loan_recovery", "perquisites"):
                        vals[k] = prev[k]
            vals = recompute_row(vals, policy)
            repo.upsert_monthly(run_id, emp["id"], {k: vals[k] for k in MONTHLY_KEYS if k in vals}, log=False)
            added += 1
    return added


def previous_month_rows(repo: Repository, run: dict) -> dict:
    m, fy = run["month_index"], run["fy"]
    prev_m, prev_fy = (m - 1, fy) if m > 1 else (12, fy - 1)
    prev = repo.latest_run(run["company_id"], prev_fy, prev_m,
                           ("approved", "historical", "submitted", "imported", "approved_received", "under_review"))
    if not prev:
        return {}
    return {r["emp_code"].upper(): r for r in repo.run_rows(prev["id"])}


def validate_run(repo: Repository, run_id: int) -> list[validators.Issue]:
    run = repo.get_run(run_id)
    rows = repo.run_rows(run_id, reveal=True)
    for r in rows:
        r["pan_plain"] = r.get("pan") or ""
        r["has_bank"] = bool(r.get("bank_account"))
    prior_submitted = any(x["status"] in ("submitted", "imported", "approved", "under_review") and x["id"] != run_id
                          for x in repo.list_runs(run["company_id"], run["fy"]) if x["month_index"] == run["month_index"])
    return validators.validate_rows(rows, run["fy"], run["month_index"], previous_month_rows(repo, run),
                                    existing_submission=prior_submitted)


# --------------------------------------------------------------------- TDS
def figures_from_row(row: dict, kind: str = "actual") -> MonthFigures:
    regular = sum((D(row.get(f"earned_{c}")) for c in FIXED_COMPONENTS), ZERO)
    regular += sum((D(row.get(k)) for k in ("holiday_payment", "subsistence_allowance", "overtime", "other_earnings")), ZERO)
    return MonthFigures(
        salary_regular=regular,
        irregular=sum((D(row.get(k)) for k in IRREGULAR_EARNINGS), ZERO),
        perquisites=D(row.get("perquisites")), employer_nps=D(row.get("employer_nps")),
        basic=D(row.get("earned_basic")), hra=D(row.get("earned_hra")),
        pf_vpf=D(row.get("pf")) + D(row.get("vpf")), professional_tax=D(row.get("professional_tax")),
        tds=D(row.get("tds_normal")) + D(row.get("tds_incentive")), kind=kind,
    )


def full_month_figures(row: dict) -> MonthFigures:
    """Full-month regular salary of a monthly row (fixed components, before proration), without incentives,
    arrears or TDS. Used to assume the salary of months that were never received. Falls back to the earned
    figures when the row has no fixed components (e.g. imported history with earned figures only)."""
    fixed = sum((D(row.get(f"fixed_{c}")) for c in FIXED_COMPONENTS), ZERO)
    earned = figures_from_row(row)
    if fixed <= 0:
        return MonthFigures(salary_regular=earned.salary_regular, perquisites=earned.perquisites,
                            employer_nps=earned.employer_nps, basic=earned.basic, hra=earned.hra,
                            pf_vpf=earned.pf_vpf, professional_tax=earned.professional_tax)
    return MonthFigures(salary_regular=fixed, perquisites=D(row.get("perquisites")),
                        employer_nps=D(row.get("employer_nps")), basic=D(row.get("fixed_basic")),
                        hra=D(row.get("fixed_hra")), pf_vpf=D(row.get("pf")) + D(row.get("vpf")),
                        professional_tax=D(row.get("professional_tax")))


def structures_for(repo: Repository, employee_id: int, start_year: int, current_row: dict | None,
                   month_index: int) -> list[SalaryStructure]:
    out: list[SalaryStructure] = []
    fy_start = ym(start_year, 1)
    fy_endm = ym(start_year, 12)
    for s in repo.list_structures(employee_id):
        eff = s["effective_from"]
        if eff > fy_endm:
            continue
        idx = 1 if eff < fy_start else fy_month_index(int(eff[5:7]))
        out.append(SalaryStructure(
            from_index=idx, basic=D(s["basic"]), hra=D(s["hra"]),
            other_regular=D(s["supplementary"]) + D(s["conveyance"]) + D(s["medical"]) + D(s["other_allowance"]),
            pf_vpf=D(s["pf_monthly"]), professional_tax=D(s["pt_monthly"]), employer_nps=D(s["employer_nps"])))
    if current_row is not None:
        # the current month's fixed salary (freshest information from the client) applies from this month
        # onwards unless a structure revision dated later exists
        cur = SalaryStructure(
            from_index=month_index, basic=D(current_row.get("fixed_basic")), hra=D(current_row.get("fixed_hra")),
            other_regular=sum((D(current_row.get(f"fixed_{c}")) for c in
                               ("supplementary", "conveyance", "medical", "other_allowance")), ZERO),
            pf_vpf=D(current_row.get("pf")) + D(current_row.get("vpf")),
            professional_tax=D(current_row.get("professional_tax")),
            employer_nps=D(current_row.get("employer_nps")), perquisites=D(current_row.get("perquisites")))
        out = [s for s in out if s.from_index != month_index] + [cur]
    return sorted(out, key=lambda s: s.from_index)


def build_context(repo: Repository, registry: TaxConfigRegistry, employee_id: int, start_year: int,
                  month_index: int, current_row: dict) -> TdsContext:
    cfg = registry.require_approved(start_year)
    emp = repo.get_employee(employee_id)
    settings = company_settings(repo, emp["company_id"])
    history = {}
    full_month = {month_index: full_month_figures(current_row)}
    for i, row in repo.employee_year_history(employee_id, start_year).items():
        if i < month_index:
            history[i] = figures_from_row(row)
            full_month[i] = full_month_figures(row)
    decl, _meta = repo.get_declaration(employee_id, start_year)
    return TdsContext(
        cfg=cfg, start_year=start_year, month_index=month_index, current=figures_from_row(current_row, "current"),
        history=history, structures=structures_for(repo, employee_id, start_year, current_row, month_index),
        declaration=decl, dob=_d(emp.get("dob")), doj=_d(emp.get("doj")), dor=_d(emp.get("dor")),
        resident=(emp.get("residential_status") or "Resident").lower().startswith("resident"),
        pan_available=bool(emp.get("pan_enc")),
        projection_method=settings["projection_method"], allocation=settings["tds_allocation"],
        tds_rounding=settings["tds_rounding"], missing_months=settings["missing_history"], full_month=full_month)


@dataclass
class RunTdsOutcome:
    results: dict           # employee_id -> TdsResult
    errors: dict            # employee_id -> message
    calc_version: str


def compute_run_tds(repo: Repository, registry: TaxConfigRegistry, run_id: int) -> RunTdsOutcome:
    run = repo.get_run(run_id)
    if run["locked"]:
        raise RepositoryError("Payroll is approved and locked")
    cfg = registry.require_approved(run["fy"])
    policy = ProrationPolicy.from_dict(company_settings(repo, run["company_id"])["proration_policy"])
    results, errors = {}, {}
    with repo.db.transaction():
        for row in repo.run_rows(run_id):
            values = recompute_row({k: row[k] for k in MONTHLY_KEYS}, policy)
            try:
                ctx = build_context(repo, registry, row["employee_id"], run["fy"], run["month_index"], values)
                res = compute_tds(ctx)
            except (ConfigError, ValueError) as exc:
                errors[row["employee_id"]] = str(exc)
                continue
            results[row["employee_id"]] = res
            repo.save_monthly_tds(run_id, row["employee_id"], res.tds_normal, res.tds_incentive, res.annual_tax,
                                  res.regime, res.flags, cfg.calc_version)
            final = repo.monthly_tds(run_id)[row["employee_id"]]
            values["tds_normal"] = D(final["final_normal"])
            values["tds_incentive"] = D(final["final_incentive"])
            values = recompute_row(values, policy)
            repo.upsert_monthly(run_id, row["employee_id"], {k: values[k] for k in MONTHLY_KEYS}, log=False)
            repo.save_tax_computation(row["employee_id"], run_id, run["fy"], res.regime, res.annual_tax,
                                      tds_result_dict(res), cfg.calc_version)
        repo.db.execute("UPDATE payroll_runs SET calc_version=? WHERE id=?", (cfg.calc_version, run_id))
        if run["status"] in ("imported", "draft", "reopened"):
            repo.set_run_status(run_id, "under_review")
    repo.log("tds", "compute_run", company_id=run["company_id"],
             new={"run_id": run_id, "employees": len(results), "errors": len(errors)}, calc_version=cfg.calc_version)
    return RunTdsOutcome(results, errors, cfg.calc_version)


def employee_tds(repo: Repository, registry: TaxConfigRegistry, run_id: int, employee_id: int) -> TdsResult:
    run = repo.get_run(run_id)
    row = next((r for r in repo.run_rows(run_id) if r["employee_id"] == employee_id), None)
    if row is None:
        raise RepositoryError("Employee is not in this payroll")
    policy = ProrationPolicy.from_dict(company_settings(repo, run["company_id"])["proration_policy"])
    values = recompute_row({k: row[k] for k in MONTHLY_KEYS}, policy)
    return compute_tds(build_context(repo, registry, employee_id, run["fy"], run["month_index"], values))


def employee_regime_comparison(repo: Repository, registry: TaxConfigRegistry, run_id: int, employee_id: int) -> dict:
    run = repo.get_run(run_id)
    row = next((r for r in repo.run_rows(run_id) if r["employee_id"] == employee_id), None)
    if row is None:
        raise RepositoryError("Employee is not in this payroll")
    policy = ProrationPolicy.from_dict(company_settings(repo, run["company_id"])["proration_policy"])
    values = recompute_row({k: row[k] for k in MONTHLY_KEYS}, policy)
    return compare_regimes(build_context(repo, registry, employee_id, run["fy"], run["month_index"], values))


def tds_result_dict(res: TdsResult) -> dict:
    return {
        "regime": res.regime, "regime_source": res.regime_source, "annual_tax": str(res.annual_tax),
        "tds_prior": str(res.tds_prior), "prev_employer_tds": str(res.prev_employer_tds),
        "remaining_liability": str(res.remaining_liability), "remaining_periods": res.remaining_periods,
        "tds_normal": str(res.tds_normal), "tds_incentive": str(res.tds_incentive),
        "incremental_tax_on_irregular": str(res.incremental_tax_on_irregular),
        "actual_salary": str(res.actual_salary), "current_salary": str(res.current_salary),
        "projected_salary": str(res.projected_salary), "assumed_salary": str(res.assumed_salary),
        "assumed_tds": str(res.assumed_tds), "flags": res.flags,
        "projection": [{"month": r.label, "kind": r.kind, "salary": str(r.figures.total_salary),
                        "irregular": str(r.figures.irregular), "tds": str(r.figures.tds)} for r in res.rows],
        "tax": res.tax.as_dict(),
    }


# --------------------------------------------------------------------- approval
def approve_run(repo: Repository, registry: TaxConfigRegistry, run_id: int) -> None:
    run = repo.get_run(run_id)
    issues = validate_run(repo, run_id)
    if validators.has_errors(issues):
        raise RepositoryError("Resolve validation errors before approval:\n" +
                              "\n".join(f"{i.emp_code}: {i.message}" for i in issues if i.level == "error")[:2000])
    tds = repo.monthly_tds(run_id)
    missing = [r["emp_code"] for r in repo.run_rows(run_id) if r["employee_id"] not in tds]
    if missing:
        raise RepositoryError("TDS has not been computed for: " + ", ".join(missing[:20]))
    cfg = registry.require_approved(run["fy"])
    repo.approve_run(run_id, cfg.calc_version)


def month_title(start_year: int, month_index: int) -> str:
    return month_label(start_year, month_index)
