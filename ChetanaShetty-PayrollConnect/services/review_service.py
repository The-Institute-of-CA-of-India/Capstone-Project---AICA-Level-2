"""CA review: anomaly detection run, review summary and tax-planning alerts."""
from __future__ import annotations

import json
from datetime import date

from core import anomaly_detection as ad
from core import review_summary as rs
from core import validators
from core.fy import month_label, to_date, month_start
from core.money import D
from core.tax_config import TaxConfigRegistry, ConfigError
from database.models import APPROVED_STATUSES
from database.repository import Repository
from services import payroll_service as ps


def history_rows(repo: Repository, run: dict, months_back: int = 12) -> dict[int, list[dict]]:
    """employee_id -> rows of up to N earlier approved/historical months (oldest first)."""
    out: dict[int, list[dict]] = {}
    fy, m = run["fy"], run["month_index"]
    seq = []
    for _ in range(months_back):
        m -= 1
        if m == 0:
            m, fy = 12, fy - 1
        seq.append((fy, m))
    for fy_, m_ in reversed(seq):
        r = repo.latest_run(run["company_id"], fy_, m_, APPROVED_STATUSES)
        if not r:
            continue
        for row in repo.run_rows(r["id"]):
            out.setdefault(row["employee_id"], []).append(row)
    return out


def run_anomalies(repo: Repository, run_id: int, settings: ad.Settings | None = None) -> dict:
    run = repo.get_run(run_id)
    current = repo.run_rows(run_id, reveal=True)
    for r in current:
        r["pan_key"] = r.get("pan") or None
        r["bank_key"] = r.get("bank_account") or None
    result = ad.detect(current, history_rows(repo, run), settings)
    repo.replace_anomalies(run_id, result["items"])
    repo.log("anomaly_detection", "run", company_id=run["company_id"],
             new={"run_id": run_id, "items": len(result["items"]), "model_used": result["model_used"],
                  "training_rows": result["training_rows"]})
    return result


def build_review(repo: Repository, registry: TaxConfigRegistry, run_id: int) -> dict:
    run = repo.get_run(run_id)
    current = repo.run_rows(run_id)
    prev = ps.previous_month_rows(repo, run)
    issues = ps.validate_run(repo, run_id)
    anomalies = repo.anomalies(run_id)
    tds = repo.monthly_tds(run_id)
    declarations_missing = 0
    alerts: dict[str, list] = {}
    try:
        cfg = registry.require_approved(run["fy"])
    except ConfigError:
        cfg = None
    for row in current:
        decl, meta = repo.get_declaration(row["employee_id"], run["fy"])
        if decl.regime is None:
            declarations_missing += 1
        t = tds.get(row["employee_id"])
        if cfg and t:
            try:
                res = ps.employee_tds(repo, registry, run_id, row["employee_id"])
            except Exception:
                continue
            doj = _d(row.get("doj"))
            joined = bool(doj and doj >= month_start(run["fy"], 1))
            hist = repo.tax_computation_history(row["employee_id"], run["fy"])
            prev_tax = None
            for h in hist:
                if h["run_id"] != run_id:
                    prev_tax = D(h["annual_tax"])
                    break
            a = rs.tax_planning_alerts(row["emp_code"], res, cfg, meta.get("status", "none"), joined, prev_tax)
            if a:
                alerts[row["emp_code"]] = a
    facts = rs.build_facts(current, list(prev.values()), anomalies, alerts, declarations_missing,
                           validators.summary(issues))
    return {"facts": facts, "summary": rs.template_summary(facts, month_label(run["fy"], run["month_index"])),
            "alerts": alerts, "issues": issues, "anomalies": anomalies}


def _d(v):
    try:
        return to_date(v)
    except ValueError:
        return None
