"""Building and importing payroll packages for both applications."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from core.fy import fy_label, MONTH_NAMES
from core.money import D, ZERO
from core.security import KeyPair, sha256_hex
from database.models import MONTHLY_KEYS, STRUCTURE_KEYS
from database.repository import Repository, RepositoryError
from import_export import payroll_exchange as px
from services import payroll_service as ps

EMP_EXPORT = ["emp_code", "name", "designation", "department", "employment_type", "status", "pan", "dob", "doj",
              "dor", "residential_status", "bank_name", "bank_account", "ifsc", "incentive_eligible",
              "regime_declared"]


def _jsonable(v):
    if isinstance(v, Decimal):
        return str(v)
    return v


def build_payload(repo: Repository, run_id: int, kind: str) -> dict:
    run = repo.get_run(run_id)
    company = repo.get_company(run["company_id"])
    rows = repo.run_rows(run_id)
    employees = []
    for r in rows:
        emp = repo.get_employee(r["employee_id"], reveal=True)
        rec = {k: _jsonable(emp.get(k)) for k in EMP_EXPORT}
        st = repo.structure_as_of(emp["id"], ps.ym(run["fy"], run["month_index"]))
        if st:
            rec["structure"] = {"effective_from": st["effective_from"], **{k: st[k] for k in STRUCTURE_KEYS}}
        decl, meta = repo.get_declaration(emp["id"], run["fy"])
        if meta.get("status") != "none":
            rec["declaration_status"] = meta.get("status")
        employees.append(rec)
    out_rows = []
    tds = repo.monthly_tds(run_id) if kind == "approvedpayroll" else {}
    for r in rows:
        rec = {"emp_code": r["emp_code"], **{k: _jsonable(r[k]) for k in MONTHLY_KEYS},
               "adjustment_reason": r.get("adjustment_reason"), "remarks": r.get("remarks")}
        t = tds.get(r["employee_id"])
        if t:
            rec["tds_system_normal"] = t["system_normal"]
            rec["tds_system_incentive"] = t["system_incentive"]
            rec["tds_override_reason"] = t["override_reason"]
            rec["annual_tax"] = t["annual_tax"]
            rec["regime"] = t["regime"]
        out_rows.append(rec)
    history = []
    if kind == "payroll":
        # Year-to-date months already paid by the client (approved by the CA or imported as history), so a CA
        # receiving its first package for a client can project the annual salary from actuals.
        codes = {r["emp_code"].upper() for r in rows}
        for m in range(1, run["month_index"]):
            hr = repo.latest_run(run["company_id"], run["fy"], m, ("approved_received", "historical"))
            if not hr:
                continue
            hrows = [{"emp_code": h["emp_code"], **{k: _jsonable(h[k]) for k in MONTHLY_KEYS}}
                     for h in repo.run_rows(hr["id"]) if h["emp_code"].upper() in codes]
            history.append({"month_index": m, "client_status": hr["status"], "version": hr["version"],
                            "rows": hrows})
    totals = {"employees": len(rows),
              "earned_gross": str(sum((r["earned_gross"] for r in rows), ZERO)),
              "total_deductions": str(sum((r["total_deductions"] for r in rows), ZERO)),
              "net_pay": str(sum((r["net_pay"] for r in rows), ZERO)),
              "tds": str(sum((r["tds_normal"] + r["tds_incentive"] for r in rows), ZERO))}
    return {
        "kind": kind,
        "company": {k: company.get(k) for k in ("code", "name", "address", "pan", "tan", "contact_person", "email",
                                                "mobile", "payroll_frequency")},
        "fy": run["fy"], "month_index": run["month_index"], "version": run["version"],
        "status": run["status"], "approved_by": run.get("approved_by"), "approved_at": run.get("approved_at"),
        "calc_version": run.get("calc_version"),
        "employees": employees, "rows": out_rows, "totals": totals, "history": history,
    }


# =========================================================== file passwords (simple mode)
PASSWORD_SETTING = "exchange_password_enc"


def remembered_password(repo: Repository, company_id: int | None) -> str | None:
    """The file password agreed with the other party, stored encrypted with the user's data key."""
    if company_id is None or not repo.cipher:
        return None
    enc = repo.company_setting(company_id, PASSWORD_SETTING)
    try:
        return repo.cipher.decrypt(enc) if enc else None
    except Exception:  # noqa: BLE001 - unreadable value: ask again
        return None


def remember_password(repo: Repository, company_id: int, password: str | None) -> None:
    repo.set_company_setting(company_id, PASSWORD_SETTING,
                             repo.cipher.encrypt(password) if (password and repo.cipher) else None)


def uses_keys_client(repo: Repository) -> bool:
    return bool(repo.get_setting("ca_sign_pub") and repo.get_setting("ca_enc_pub"))


def package_company_code(data: bytes) -> str:
    return px.read_envelope(data)["header"].get("company_code", "")


# =========================================================== CLIENT side
def client_submit(repo: Repository, kp: KeyPair, run_id: int, out_dir: Path, password: str | None = None) -> Path:
    """Key mode when the CA's key card has been imported; otherwise password mode (password required)."""
    ca_sign = repo.get_setting("ca_sign_pub")
    ca_enc = repo.get_setting("ca_enc_pub")
    use_keys = bool(ca_sign and ca_enc) and not password
    if not use_keys and not password:
        raise RepositoryError("Import the CA's key card (Settings), or protect the file with a password agreed "
                              "with your CA.")
    run = repo.get_run(run_id)
    issues = ps.validate_run(repo, run_id)
    if any(i.level == "error" for i in issues):
        raise RepositoryError("Resolve validation errors before submitting to the CA.")
    company = repo.get_company(run["company_id"])
    sub_id = px.new_submission_id()
    payload = build_payload(repo, run_id, "payroll")
    hdr = {"company_code": company["code"], "fy": run["fy"], "month_index": run["month_index"],
           "version": run["version"], "submission_id": sub_id}
    if use_keys:
        data = px.seal("payroll", payload, kp, company["name"], ca_enc, ca_sign, hdr)
    else:
        data = px.seal_with_password("payroll", payload, password, company["name"], hdr)
    name = px.package_filename(company["code"], fy_label(run["fy"]), MONTH_NAMES[run["month_index"] - 1], "payroll",
                               run["version"])
    path = Path(out_dir) / name
    px.write_bytes(path, data)
    with repo.db.transaction():
        repo.db.execute("UPDATE payroll_runs SET submission_id=? WHERE id=?", (sub_id, run_id))
        repo.set_run_status(run_id, "submitted")
        repo.record_submission(company["id"], sub_id, run["fy"], run["month_index"], run["version"], "outgoing",
                               "payroll", name, sha256_hex(data), run_id, "submitted")
    return path


def client_import_approved(repo: Repository, kp: KeyPair, data: bytes, file_name: str,
                           password: str | None = None) -> int:
    if px.is_password_protected(data):
        pkg = px.open_with_password(data, password or "", expected_kind="approvedpayroll")
    else:
        ca_sign = repo.get_setting("ca_sign_pub")
        if not ca_sign:
            raise RepositoryError("Import the CA's public key file before importing approved payroll.")
        pkg = px.open_package(data, kp, expected_kind="approvedpayroll", trusted_sender_sign_pub=ca_sign)
    p = pkg.payload
    company = repo.company_by_code(p["company"]["code"])
    if not company:
        raise RepositoryError("The approved payroll is for a company that is not set up in this application.")
    if repo.submission_by_hash(pkg.file_hash) or repo.submission(pkg.header["submission_id"]):
        raise RepositoryError("This approved payroll file has already been imported.")
    with repo.db.transaction():
        run_id = repo.create_run(company["id"], p["fy"], p["month_index"], status="approved_received",
                                 source="approved_package", submission_id=pkg.header["submission_id"],
                                 notes=f"Approved by CA ({p.get('approved_by')}) on {p.get('approved_at')}; "
                                       f"CA version {p.get('version')}")
        for r in p["rows"]:
            emp = repo.employee_by_code(company["id"], r["emp_code"])
            if not emp:
                raise RepositoryError(f"Employee {r['emp_code']} in the approved file is not in the employee master.")
            repo.upsert_monthly(run_id, emp["id"], {k: r[k] for k in MONTHLY_KEYS if k in r},
                                adjustment_reason=r.get("adjustment_reason"), log=False)
        repo.db.execute("UPDATE payroll_runs SET locked=1, approved_by=?, approved_at=?, calc_version=? WHERE id=?",
                        (p.get("approved_by"), p.get("approved_at"), p.get("calc_version"), run_id))
        repo.record_submission(company["id"], pkg.header["submission_id"], p["fy"], p["month_index"], p["version"],
                               "incoming", "approvedpayroll", file_name, pkg.file_hash, run_id, "received")
    return run_id


# =========================================================== CA side
@dataclass
class ImportPreview:
    package: px.OpenedPackage
    company_exists: bool
    company_id: int | None
    key_status: str                 # new | match | mismatch
    duplicate: bool
    revision_of: dict | None
    approved_exists: bool
    new_employees: list = field(default_factory=list)
    missing_employees: list = field(default_factory=list)
    resigned: list = field(default_factory=list)
    salary_revisions: list = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    history_months: list = field(default_factory=list)     # earlier months to be stored as client-supplied history


def ca_preview(repo: Repository, kp: KeyPair, data: bytes, password: str | None = None) -> ImportPreview:
    env = px.read_envelope(data)
    code = env["header"].get("company_code", "")
    company = repo.company_by_code(code) if code else None
    if px.is_password_protected(env):
        key_status = "password"
        pkg = px.open_with_password(data, password or "", expected_kind="payroll")
    else:
        trusted = company.get("client_sign_pub") if company else None
        key_status = "new"
        if trusted:
            key_status = "match" if trusted == env["sender"]["sign_pub"] else "mismatch"
        if key_status == "mismatch":
            raise px.PackageError(
                f"SECURITY: the package for {code} is signed with a key that does not match the client key "
                f"registered earlier (received fingerprint {env['sender'].get('fingerprint')}). Import refused.")
        pkg = px.open_package(data, kp, expected_kind="payroll", trusted_sender_sign_pub=trusted)
    p = pkg.payload
    dup = bool(repo.submission(pkg.header["submission_id"]) or repo.submission_by_hash(pkg.file_hash))
    prev = None
    approved = False
    pv = ImportPreview(pkg, bool(company), company["id"] if company else None, key_status, dup, None, False,
                       totals=p.get("totals", {}))
    if company:
        prev = repo.latest_run(company["id"], p["fy"], p["month_index"])
        approved = bool(repo.latest_run(company["id"], p["fy"], p["month_index"], ("approved",)))
        pv.revision_of = prev
        pv.approved_exists = approved
        existing = {e["emp_code"].upper(): e for e in repo.list_employees(company["id"])}
        incoming = {e["emp_code"].upper(): e for e in p["employees"]}
        pv.new_employees = [e["emp_code"] for k, e in incoming.items() if k not in existing]
        pv.missing_employees = [e["emp_code"] for k, e in existing.items()
                                if k not in incoming and e["status"] == "Active"]
        for k, e in incoming.items():
            if e.get("dor") and (k not in existing or existing[k].get("dor") != e.get("dor")):
                pv.resigned.append(e["emp_code"])
            if k in existing and e.get("structure"):
                st = repo.structure_as_of(existing[k]["id"], e["structure"]["effective_from"])
                if st and D(st["fixed_gross"]) != D(e["structure"]["fixed_gross"]):
                    pv.salary_revisions.append(f"{e['emp_code']}: {D(st['fixed_gross'])} -> "
                                               f"{D(e['structure']['fixed_gross'])}")
    else:
        pv.new_employees = [e["emp_code"] for e in p["employees"]]
    for h in p.get("history", []):
        have = company and repo.latest_run(company["id"], p["fy"], h["month_index"], ("approved", "historical"))
        if not have:
            pv.history_months.append(h["month_index"])
    if pv.history_months:
        pv.warnings.append("Year-to-date history supplied by the client will be stored for months with no approved "
                           "record here: " + ", ".join(MONTH_NAMES[m - 1] for m in pv.history_months) +
                           ". Review it in the Historical Register; months approved by you always take precedence.")
    if dup:
        pv.warnings.append("This exact submission has already been imported (duplicate) - it cannot be imported again.")
    if approved:
        pv.warnings.append("An APPROVED payroll already exists for this month. The approved version will be kept; this "
                           "file will be imported as a new revision for review.")
    elif prev:
        pv.warnings.append(f"A payroll (version {prev['version']}, status {prev['status']}) already exists for this "
                           "month. This file will be imported as a revised submission.")
    if key_status == "new":
        pv.warnings.append(f"First package from this client. Confirm the client's key fingerprint "
                           f"{pkg.sender.get('fingerprint')} with the client by phone before accepting.")
    if key_status == "password":
        pv.warnings.append("Password-protected file: it was opened with the agreed password. There is no digital "
                           "signature, so make sure the password has been shared only with this client.")
    return pv


def ca_import(repo: Repository, preview: ImportPreview, file_name: str) -> int:
    if preview.duplicate:
        raise RepositoryError("Duplicate submission - already imported.")
    pkg = preview.package
    p = pkg.payload
    c = p["company"]
    with repo.db.transaction():
        company_id = preview.company_id
        if not company_id:
            company_id = repo.save_company({**c, "current_fy": p["fy"]}, reason="Created from client payroll package")
        if preview.key_status == "new":
            repo.set_company_keys(company_id, pkg.sender["sign_pub"], pkg.sender["enc_pub"])
        for e in p["employees"]:
            existing = repo.employee_by_code(company_id, e["emp_code"])
            data = {k: e.get(k) for k in EMP_EXPORT}
            if existing:
                data["id"] = existing["id"]
                # keep the CA's tax-regime decision; client sends only its declaration
                data["regime_declared"] = existing.get("regime_declared") or e.get("regime_declared")
            emp_id = repo.save_employee(company_id, data, reason=f"Client submission {pkg.header['submission_id'][:8]}")
            if e.get("structure"):
                st = e["structure"]
                repo.save_structure(emp_id, st["effective_from"], st, reason="From client submission")
        run_id = repo.create_run(company_id, p["fy"], p["month_index"], status="imported", source="payroll_package",
                                 submission_id=pkg.header["submission_id"],
                                 notes=f"Client version {p['version']} received {pkg.header['created_at']}")
        for r in p["rows"]:
            emp = repo.employee_by_code(company_id, r["emp_code"])
            vals = {k: r[k] for k in MONTHLY_KEYS if k in r}
            vals["tds_normal"] = 0
            vals["tds_incentive"] = 0
            repo.upsert_monthly(run_id, emp["id"], vals, adjustment_reason=r.get("adjustment_reason"),
                                remarks=r.get("remarks"), log=False)
        ps.recompute_run(repo, run_id)
        created = [run_id]
        for h in p.get("history", []):
            if h["month_index"] not in preview.history_months:
                continue
            hid = repo.create_run(company_id, p["fy"], h["month_index"], status="historical", source="client_history",
                                  submission_id=pkg.header["submission_id"],
                                  notes=f"Year-to-date history supplied by the client with submission "
                                        f"{pkg.header['submission_id'][:8]} (client status {h['client_status']}, "
                                        f"version {h['version']})")
            created.append(hid)
            for r in h["rows"]:
                emp = repo.employee_by_code(company_id, r["emp_code"])
                if emp:
                    repo.upsert_monthly(hid, emp["id"], {k: r[k] for k in MONTHLY_KEYS if k in r}, log=False)
        repo.record_submission(company_id, pkg.header["submission_id"], p["fy"], p["month_index"], p["version"],
                               "incoming", "payroll", file_name, pkg.file_hash, run_id, "imported")
        repo.record_import(company_id, file_name, pkg.file_hash, "payroll_package", len(p["rows"]), "imported",
                           undo={"runs_created": created, "submission_hash": pkg.file_hash})
    return run_id


def ca_export_approved(repo: Repository, kp: KeyPair, run_id: int, out_dir: Path, ca_name: str,
                       password: str | None = None) -> Path:
    """Key mode when the client's key is registered (and no password is given); otherwise password mode."""
    run = repo.get_run(run_id)
    if run["status"] != "approved":
        raise RepositoryError("Only an approved payroll can be exported to the client.")
    company = repo.get_company(run["company_id"])
    use_keys = bool(company.get("client_enc_pub")) and not password
    if not use_keys and not password:
        raise RepositoryError("The client's public key is not registered (import at least one .payroll package from "
                              "the client, or import the client's key card), and no file password was given.")
    payload = build_payload(repo, run_id, "approvedpayroll")
    sub_id = px.new_submission_id()
    hdr = {"company_code": company["code"], "fy": run["fy"], "month_index": run["month_index"],
           "version": run["version"], "submission_id": sub_id, "in_reply_to": run.get("submission_id")}
    if use_keys:
        data = px.seal("approvedpayroll", payload, kp, ca_name, company["client_enc_pub"],
                       company["client_sign_pub"], hdr)
    else:
        data = px.seal_with_password("approvedpayroll", payload, password, ca_name, hdr)
    name = px.package_filename(company["code"], fy_label(run["fy"]), MONTH_NAMES[run["month_index"] - 1],
                               "approvedpayroll", run["version"])
    path = Path(out_dir) / name
    px.write_bytes(path, data)
    repo.record_submission(company["id"], sub_id, run["fy"], run["month_index"], run["version"], "outgoing",
                           "approvedpayroll", name, sha256_hex(data), run_id, "sent")
    return path
