"""Data-access layer. All writes that change payroll or tax data are audit-logged.

Sensitive fields (PAN, bank account) are encrypted with the session's FieldCipher before
they are written, and decrypted only on request (``reveal=True``).
"""
from __future__ import annotations

import json
from dataclasses import asdict, fields as dc_fields
from decimal import Decimal

from core.fy import fy_label
from core.money import D, ZERO
from core.security import FieldCipher, mask_pan, mask_account
from core.tds_engine import Declaration
from . import audit
from .connection import Database, now_iso
from .models import MONTHLY_KEYS, MONEY_KEYS, STRUCTURE_KEYS, APPROVED_STATUSES


class RepositoryError(Exception):
    pass


def _s(value) -> str:
    return str(D(value))


class Repository:
    def __init__(self, db: Database, cipher: FieldCipher | None, username: str = "system"):
        self.db = db
        self.cipher = cipher
        self.username = username

    def log(self, entity, action, **kw):
        audit.log(self.db, self.username, entity, action, **kw)

    # ------------------------------------------------------------- settings
    def get_setting(self, key: str, default=None):
        row = self.db.one("SELECT value FROM app_settings WHERE key=?", (key,))
        return row["value"] if row else default

    def set_setting(self, key: str, value) -> None:
        self.db.execute("INSERT INTO app_settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, None if value is None else str(value)))

    # ------------------------------------------------------------- companies
    def list_companies(self, search: str | None = None, active_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM companies WHERE 1=1"
        params: list = []
        if active_only:
            sql += " AND active=1"
        if search:
            sql += " AND (name LIKE ? OR code LIKE ? OR pan LIKE ? OR tan LIKE ?)"
            params += [f"%{search}%"] * 4
        return self.db.query(sql + " ORDER BY name", params)

    def get_company(self, company_id: int) -> dict:
        row = self.db.one("SELECT * FROM companies WHERE id=?", (company_id,))
        if not row:
            raise RepositoryError("Company not found")
        return row

    def company_by_code(self, code: str) -> dict | None:
        return self.db.one("SELECT * FROM companies WHERE code=?", (code.strip(),))

    def save_company(self, data: dict, reason: str | None = None) -> int:
        cols = ["code", "name", "address", "pan", "tan", "current_fy", "contact_person", "email", "mobile",
                "payroll_frequency", "logo_path", "active"]
        payload = {c: data.get(c) for c in cols if c in data}
        if not payload.get("code") and not data.get("id"):
            raise RepositoryError("Company code is required")
        if "code" in payload:
            payload["code"] = payload["code"].strip().upper()
        for c in ("pan", "tan"):
            if payload.get(c):
                payload[c] = payload[c].strip().upper()
        with self.db.transaction():
            if data.get("id"):
                old = self.get_company(data["id"])
                sets = ", ".join(f"{c}=?" for c in payload)
                self.db.execute(f"UPDATE companies SET {sets}, updated_at=? WHERE id=?",
                                (*payload.values(), now_iso(), data["id"]))
                self.log("company", "update", company_id=data["id"], old=old, new=payload, reason=reason)
                return data["id"]
            if self.company_by_code(payload["code"]):
                raise RepositoryError(f"Company code {payload['code']} already exists")
            payload.setdefault("payroll_frequency", "Monthly")
            cols_sql = ", ".join(payload)
            cur = self.db.execute(f"INSERT INTO companies({cols_sql}, created_at) VALUES ({','.join('?' * len(payload))}, ?)",
                                  (*payload.values(), now_iso()))
            cid = cur.lastrowid
            self.log("company", "create", company_id=cid, new=payload, reason=reason)
            return cid

    def delete_company(self, company_id: int, typed_code: str, reason: str) -> dict:
        """Permanently delete a client/company and every record linked to it: employees, salary structures,
        payroll versions, TDS, declarations, packages, import/export history, column mappings and its audit
        entries (the audit chain is re-sealed and the deletion itself is logged without personal data).
        Existing backup files and exported reports are files outside the database and are NOT touched."""
        company = self.get_company(company_id)
        if (typed_code or "").strip().upper() != company["code"].upper():
            raise RepositoryError("The company code typed does not match - nothing was deleted.")
        if not (reason or "").strip():
            raise RepositoryError("A reason is required.")
        ok, broken = audit.verify_chain(self.db)
        if not ok:
            raise RepositoryError(f"The audit trail fails its integrity check ({len(broken)} entries) - resolve "
                                  "that before deleting a client. Nothing was deleted.")
        emp_ids = [r["id"] for r in self.db.query("SELECT id FROM employees WHERE company_id=?", (company_id,))]
        run_ids = [r["id"] for r in self.db.query("SELECT id FROM payroll_runs WHERE company_id=?", (company_id,))]

        def _in(ids):
            return ",".join("?" * len(ids))

        counts = {"employees": len(emp_ids), "payroll_versions": len(run_ids)}
        with self.db.transaction():
            if run_ids:
                for t in ("payroll_anomalies", "monthly_tds", "annual_tax_computations", "monthly_salary",
                          "payroll_approvals"):
                    self.db.execute(f"DELETE FROM {t} WHERE run_id IN ({_in(run_ids)})", run_ids)
            self._purge_employees(emp_ids)
            for t in ("payroll_submissions", "import_history", "export_history", "column_mappings",
                      "company_settings"):
                self.db.execute(f"DELETE FROM {t} WHERE company_id=?", (company_id,))
            self.db.execute("DELETE FROM payroll_runs WHERE company_id=?", (company_id,))
            self.db.execute("DELETE FROM companies WHERE id=?", (company_id,))
            removed, old_head = audit.remove_company_entries(self.db, company_id, emp_ids)
            counts["audit_entries"] = removed
            self.log("company", "delete_permanently",
                     new={"company_code": company["code"], **counts, "audit_chain_head_before": old_head},
                     reason=reason.strip())
        # secure_delete is ON; also flush the write-ahead log and compact so freed pages are not left behind
        try:
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self.db.execute("VACUUM")
        except Exception:  # noqa: BLE001 - housekeeping only; the deletion itself is committed
            pass
        return counts

    def set_company_keys(self, company_id: int, sign_pub: str, enc_pub: str) -> None:
        self.db.execute("UPDATE companies SET client_sign_pub=?, client_enc_pub=?, updated_at=? WHERE id=?",
                        (sign_pub, enc_pub, now_iso(), company_id))
        self.log("company", "register_client_key", company_id=company_id, new={"sign_pub": sign_pub})

    def company_setting(self, company_id: int, key: str, default=None):
        row = self.db.one("SELECT value FROM company_settings WHERE company_id=? AND key=?", (company_id, key))
        if not row or row["value"] is None:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return row["value"]

    def set_company_setting(self, company_id: int, key: str, value) -> None:
        old = self.company_setting(company_id, key)
        self.db.execute("INSERT INTO company_settings(company_id, key, value) VALUES(?,?,?) "
                        "ON CONFLICT(company_id, key) DO UPDATE SET value=excluded.value",
                        (company_id, key, json.dumps(value)))
        if old != value:
            self.log("company_setting", key, company_id=company_id, old=old, new=value)

    # ------------------------------------------------------------- employees
    def _decorate_employee(self, row: dict, reveal: bool) -> dict:
        row = dict(row)
        if reveal and self.cipher:
            row["pan"] = self.cipher.decrypt(row.get("pan_enc"))
            row["bank_account"] = self.cipher.decrypt(row.get("bank_account_enc"))
        else:
            row["pan"] = row.get("pan_masked") or ""
            row["bank_account"] = row.get("bank_account_masked") or ""
        row["has_pan"] = bool(row.get("pan_enc"))
        return row

    def list_employees(self, company_id: int, include_inactive: bool = True, search: str | None = None,
                       reveal: bool = False) -> list[dict]:
        sql = "SELECT * FROM employees WHERE company_id=?"
        params: list = [company_id]
        if not include_inactive:
            sql += " AND status='Active'"
        if search:
            sql += " AND (emp_code LIKE ? OR name LIKE ? OR department LIKE ? OR designation LIKE ?)"
            params += [f"%{search}%"] * 4
        rows = self.db.query(sql + " ORDER BY emp_code", params)
        return [self._decorate_employee(r, reveal) for r in rows]

    def get_employee(self, employee_id: int, reveal: bool = False) -> dict:
        row = self.db.one("SELECT * FROM employees WHERE id=?", (employee_id,))
        if not row:
            raise RepositoryError("Employee not found")
        return self._decorate_employee(row, reveal)

    def employee_by_code(self, company_id: int, code: str, reveal: bool = False) -> dict | None:
        row = self.db.one("SELECT * FROM employees WHERE company_id=? AND emp_code=?", (company_id, code.strip()))
        return self._decorate_employee(row, reveal) if row else None

    def employees_with_pan(self, pan: str, exclude_id: int | None = None) -> list[dict]:
        if not self.cipher or not pan:
            return []
        h = self.cipher.blind_index(pan)
        rows = self.db.query("SELECT id, company_id, emp_code, name FROM employees WHERE pan_hash=?", (h,))
        return [r for r in rows if r["id"] != exclude_id]

    def save_employee(self, company_id: int, data: dict, reason: str | None = None) -> int:
        if not self.cipher:
            raise RepositoryError("Session is locked - cannot write sensitive data")
        code = (data.get("emp_code") or "").strip()
        if not code:
            raise RepositoryError("Employee code is required")
        if not (data.get("name") or "").strip():
            raise RepositoryError("Employee name is required")
        payload = {
            "emp_code": code, "name": data["name"].strip(), "designation": data.get("designation"),
            "department": data.get("department"), "employment_type": data.get("employment_type") or "Payroll",
            "status": data.get("status") or "Active", "dob": data.get("dob"), "doj": data.get("doj"),
            "dor": data.get("dor"), "residential_status": data.get("residential_status") or "Resident",
            "bank_name": data.get("bank_name"), "ifsc": (data.get("ifsc") or "").strip().upper() or None,
            "incentive_eligible": 1 if data.get("incentive_eligible") else 0,
            "regime_declared": data.get("regime_declared") or None,
        }
        for k in ("dob", "doj", "dor"):
            if payload[k] is not None and not isinstance(payload[k], str):
                payload[k] = payload[k].isoformat()
        sensitive = {}
        if "pan" in data:
            pan = (data.get("pan") or "").strip().upper()
            sensitive.update(pan_enc=self.cipher.encrypt(pan), pan_hash=self.cipher.blind_index(pan),
                             pan_masked=mask_pan(pan))
        if "bank_account" in data:
            acct = (data.get("bank_account") or "").strip()
            sensitive.update(bank_account_enc=self.cipher.encrypt(acct), bank_account_masked=mask_account(acct))
        payload.update(sensitive)
        audit_new = {k: v for k, v in payload.items() if not k.endswith(("_enc", "_hash"))}
        with self.db.transaction():
            existing = self.db.one("SELECT * FROM employees WHERE company_id=? AND emp_code=?", (company_id, code))
            emp_id = data.get("id")
            if emp_id:
                current = self.db.one("SELECT * FROM employees WHERE id=?", (emp_id,))
                if not current or current["company_id"] != company_id:
                    raise RepositoryError("Employee does not belong to this company")
                if existing and existing["id"] != emp_id:
                    raise RepositoryError(f"Employee code {code} is already used by another employee")
                old = {k: current.get(k) for k in audit_new}
                sets = ", ".join(f"{k}=?" for k in payload)
                self.db.execute(f"UPDATE employees SET {sets}, updated_at=? WHERE id=?",
                                (*payload.values(), now_iso(), emp_id))
                changed = {k: v for k, v in audit_new.items() if old.get(k) != v}
                if changed:
                    self.log("employee", "update", company_id=company_id, employee_id=emp_id,
                             old={k: old.get(k) for k in changed}, new=changed, reason=reason)
                return emp_id
            if existing:
                raise RepositoryError(f"Duplicate employee code {code} for this company")
            cols = ", ".join(payload)
            cur = self.db.execute(
                f"INSERT INTO employees(company_id, {cols}, created_at) VALUES (?, {','.join('?' * len(payload))}, ?)",
                (company_id, *payload.values(), now_iso()))
            self.log("employee", "create", company_id=company_id, employee_id=cur.lastrowid, new=audit_new,
                     reason=reason)
            return cur.lastrowid

    def deactivate_employee(self, employee_id: int, status: str, dor: str | None, reason: str) -> None:
        emp = self.get_employee(employee_id)
        self.db.execute("UPDATE employees SET status=?, dor=COALESCE(?, dor), updated_at=? WHERE id=?",
                        (status, dor, now_iso(), employee_id))
        self.log("employee", "status_change", company_id=emp["company_id"], employee_id=employee_id,
                 old={"status": emp["status"], "dor": emp["dor"]}, new={"status": status, "dor": dor}, reason=reason)

    # ------------------------------------------------------------- salary structures
    def list_structures(self, employee_id: int) -> list[dict]:
        return self.db.query("SELECT * FROM salary_structures WHERE employee_id=? ORDER BY effective_from",
                             (employee_id,))

    def structure_as_of(self, employee_id: int, ym: str) -> dict | None:
        row = self.db.one("SELECT * FROM salary_structures WHERE employee_id=? AND effective_from<=? "
                          "ORDER BY effective_from DESC LIMIT 1", (employee_id, ym))
        if row:
            return row
        return self.db.one("SELECT * FROM salary_structures WHERE employee_id=? ORDER BY effective_from LIMIT 1",
                           (employee_id,))

    def save_structure(self, employee_id: int, effective_from: str, values: dict, reason: str | None = None) -> int:
        payload = {k: _s(values.get(k, 0)) for k in STRUCTURE_KEYS}
        comp_sum = sum(D(payload[k]) for k in ("basic", "hra", "supplementary", "conveyance", "medical",
                                              "other_allowance"))
        if D(payload["fixed_gross"]) == 0:
            payload["fixed_gross"] = str(comp_sum)
        emp = self.get_employee(employee_id)
        with self.db.transaction():
            existing = self.db.one("SELECT * FROM salary_structures WHERE employee_id=? AND effective_from=?",
                                   (employee_id, effective_from))
            if existing:
                old = {k: existing[k] for k in STRUCTURE_KEYS}
                if old == payload:
                    return existing["id"]
                sets = ", ".join(f"{k}=?" for k in payload)
                self.db.execute(f"UPDATE salary_structures SET {sets}, reason=? WHERE id=?",
                                (*payload.values(), reason, existing["id"]))
                sid = existing["id"]
            else:
                old = None
                prev = self.structure_as_of(employee_id, effective_from)
                if prev:
                    old = {k: prev[k] for k in STRUCTURE_KEYS}
                cols = ", ".join(payload)
                cur = self.db.execute(
                    f"INSERT INTO salary_structures(employee_id, effective_from, {cols}, reason, created_by, created_at)"
                    f" VALUES (?,?,{','.join('?' * len(payload))},?,?,?)",
                    (employee_id, effective_from, *payload.values(), reason, self.username, now_iso()))
                sid = cur.lastrowid
            self.db.execute("INSERT INTO salary_structure_revisions(structure_id, previous_json, revised_json, reason,"
                            " revised_by, revised_at) VALUES (?,?,?,?,?,?)",
                            (sid, json.dumps(old) if old else None, json.dumps(payload), reason, self.username,
                             now_iso()))
            self.log("salary_structure", "revise" if old else "create", company_id=emp["company_id"],
                     employee_id=employee_id, old=old, new={"effective_from": effective_from, **payload}, reason=reason)
            return sid

    # ------------------------------------------------------------- payroll runs
    def list_runs(self, company_id: int, fy: int | None = None) -> list[dict]:
        sql = "SELECT * FROM payroll_runs WHERE company_id=?"
        params: list = [company_id]
        if fy is not None:
            sql += " AND fy=?"
            params.append(fy)
        return self.db.query(sql + " ORDER BY fy DESC, month_index DESC, version DESC", params)

    def get_run(self, run_id: int) -> dict:
        row = self.db.one("SELECT * FROM payroll_runs WHERE id=?", (run_id,))
        if not row:
            raise RepositoryError("Payroll run not found")
        return row

    def get_run_or_none(self, run_id: int) -> dict | None:
        return self.db.one("SELECT * FROM payroll_runs WHERE id=?", (run_id,))

    def latest_run(self, company_id: int, fy: int, month_index: int, statuses: tuple | None = None) -> dict | None:
        sql = "SELECT * FROM payroll_runs WHERE company_id=? AND fy=? AND month_index=?"
        params: list = [company_id, fy, month_index]
        if statuses:
            sql += f" AND status IN ({','.join('?' * len(statuses))})"
            params += list(statuses)
        return self.db.one(sql + " ORDER BY version DESC LIMIT 1", params)

    def create_run(self, company_id: int, fy: int, month_index: int, status: str = "draft",
                   source: str = "manual", submission_id: str | None = None, notes: str | None = None) -> int:
        approved = self.latest_run(company_id, fy, month_index, ("approved",))
        version = (self.db.scalar("SELECT MAX(version) FROM payroll_runs WHERE company_id=? AND fy=? AND month_index=?",
                                  (company_id, fy, month_index)) or 0) + 1
        cur = self.db.execute(
            "INSERT INTO payroll_runs(company_id, fy, month_index, version, status, source, submission_id, notes,"
            " created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (company_id, fy, month_index, version, status, source, submission_id, notes, self.username, now_iso()))
        self.log("payroll_run", "create", company_id=company_id,
                 new={"fy": fy_label(fy), "month": month_index, "version": version, "status": status, "source": source,
                      "approved_version_exists": bool(approved)})
        return cur.lastrowid

    def set_run_status(self, run_id: int, status: str, reason: str | None = None, **extra) -> None:
        run = self.get_run(run_id)
        if run["locked"] and status not in ("reopened", "superseded"):
            raise RepositoryError("Payroll is approved and locked. Reopen it with a reason before changing it.")
        sets = {"status": status, **extra}
        self.db.execute(f"UPDATE payroll_runs SET {', '.join(f'{k}=?' for k in sets)} WHERE id=?",
                        (*sets.values(), run_id))
        self.log("payroll_run", f"status:{status}", company_id=run["company_id"],
                 old={"status": run["status"]}, new=sets, reason=reason)

    def approve_run(self, run_id: int, calc_version: str | None) -> None:
        run = self.get_run(run_id)
        if run["locked"]:
            raise RepositoryError("Payroll is already approved")
        with self.db.transaction():
            # earlier approved versions of the same month are superseded (kept, not overwritten)
            self.db.execute("UPDATE payroll_runs SET status='superseded' WHERE company_id=? AND fy=? AND "
                            "month_index=? AND id<>? AND status='approved'",
                            (run["company_id"], run["fy"], run["month_index"], run_id))
            self.db.execute("UPDATE payroll_runs SET status='approved', locked=1, approved_by=?, approved_at=?,"
                            " calc_version=? WHERE id=?", (self.username, now_iso(), calc_version, run_id))
            self.db.execute("INSERT INTO payroll_approvals(run_id, action, by_user, at) VALUES (?,?,?,?)",
                            (run_id, "approved", self.username, now_iso()))
            self.log("payroll_run", "approve", company_id=run["company_id"], new={"run_id": run_id},
                     calc_version=calc_version)

    def reopen_run(self, run_id: int, reason: str) -> int:
        """Reopening never edits the approved version: a new working version is copied from it."""
        if not reason or not reason.strip():
            raise RepositoryError("A reason is mandatory to reopen an approved payroll")
        run = self.get_run(run_id)
        if run["status"] != "approved":
            raise RepositoryError("Only an approved payroll can be reopened")
        with self.db.transaction():
            new_id = self.create_run(run["company_id"], run["fy"], run["month_index"], status="reopened",
                                     source=run["source"], submission_id=run["submission_id"],
                                     notes=f"Reopened from version {run['version']}: {reason}")
            for row in self.run_rows(run_id):
                self.upsert_monthly(new_id, row["employee_id"], {k: row[k] for k in MONTHLY_KEYS},
                                    adjustment_reason=row.get("adjustment_reason"), log=False)
            for t in self.db.query("SELECT * FROM monthly_tds WHERE run_id=?", (run_id,)):
                t = dict(t)
                t.pop("id")
                t["run_id"] = new_id
                self.db.execute(f"INSERT INTO monthly_tds({','.join(t)}) VALUES ({','.join('?' * len(t))})",
                                tuple(t.values()))
            self.db.execute("INSERT INTO payroll_approvals(run_id, action, by_user, at, reason) VALUES (?,?,?,?,?)",
                            (run_id, "reopened", self.username, now_iso(), reason))
            self.log("payroll_run", "reopen", company_id=run["company_id"],
                     old={"run_id": run_id, "version": run["version"]}, new={"run_id": new_id}, reason=reason)
        return new_id

    # ------------------------------------------------------------- monthly salary rows
    def run_rows(self, run_id: int, reveal: bool = False) -> list[dict]:
        rows = self.db.query(
            "SELECT m.*, e.emp_code, e.name, e.designation, e.department, e.employment_type, e.status AS emp_status,"
            " e.pan_masked, e.pan_enc, e.bank_account_masked, e.bank_account_enc, e.ifsc, e.bank_name, e.dob, e.doj,"
            " e.dor, e.incentive_eligible, e.regime_declared, e.residential_status"
            " FROM monthly_salary m JOIN employees e ON e.id = m.employee_id WHERE m.run_id=? ORDER BY e.emp_code",
            (run_id,))
        out = []
        for r in rows:
            for k in MONEY_KEYS:
                if k in r:
                    r[k] = D(r[k])
            for k in ("paid_days", "lwp_days", "holiday_days"):
                r[k] = D(r[k])
            if reveal and self.cipher:
                r["pan"] = self.cipher.decrypt(r.get("pan_enc"))
                r["bank_account"] = self.cipher.decrypt(r.get("bank_account_enc"))
            else:
                r["pan"] = r.get("pan_masked") or ""
                r["bank_account"] = r.get("bank_account_masked") or ""
            r["has_pan"] = bool(r.get("pan_enc"))
            out.append(r)
        return out

    def upsert_monthly(self, run_id: int, employee_id: int, values: dict, adjustment_reason: str | None = None,
                       remarks: str | None = None, log: bool = True) -> None:
        run = self.get_run(run_id)
        if run["locked"]:
            raise RepositoryError("Payroll is approved and locked")
        payload = {}
        for k in MONTHLY_KEYS:
            if k in values:
                payload[k] = int(values[k]) if k == "month_days" else _s(values[k])
        existing = self.db.one("SELECT * FROM monthly_salary WHERE run_id=? AND employee_id=?", (run_id, employee_id))
        if existing:
            changed = {k: v for k, v in payload.items() if str(existing.get(k)) != str(v)}
            if changed:
                self.db.execute(f"UPDATE monthly_salary SET {', '.join(f'{k}=?' for k in changed)},"
                                f" adjustment_reason=COALESCE(?, adjustment_reason), remarks=COALESCE(?, remarks)"
                                f" WHERE id=?", (*changed.values(), adjustment_reason, remarks, existing["id"]))
                if log:
                    self.log("monthly_salary", "update", company_id=run["company_id"], employee_id=employee_id,
                             old={k: existing.get(k) for k in changed}, new=changed, reason=adjustment_reason)
        else:
            payload.setdefault("month_days", 30)
            cols = ", ".join(payload)
            self.db.execute(f"INSERT INTO monthly_salary(run_id, employee_id, {cols}, adjustment_reason, remarks)"
                            f" VALUES (?,?,{','.join('?' * len(payload))},?,?)",
                            (run_id, employee_id, *payload.values(), adjustment_reason, remarks))

    def delete_monthly(self, run_id: int, employee_id: int) -> None:
        run = self.get_run(run_id)
        if run["locked"]:
            raise RepositoryError("Payroll is approved and locked")
        with self.db.transaction():
            for t in ("monthly_salary", "monthly_tds", "annual_tax_computations", "payroll_anomalies"):
                self.db.execute(f"DELETE FROM {t} WHERE run_id=? AND employee_id=?", (run_id, employee_id))
            self.log("monthly_salary", "delete_row", company_id=run["company_id"], employee_id=employee_id,
                     new={"run_id": run_id}, reason="Row removed from the month")

    # ------------------------------------------------------------- simple mode helpers
    def unlock_run(self, run_id: int, reason: str = "Edited in simple mode") -> bool:
        """Simple mode: make a finalised / sent / received month editable again in place (no new version).
        It returns to draft (client) or under review (CA) and must be finalised again. Returns True if changed."""
        run = self.get_run(run_id)
        if not run["locked"] and run["status"] not in ("submitted", "approved", "approved_received"):
            return False
        status = "under_review" if self.get_setting("app_role") == "ca" else "draft"
        with self.db.transaction():
            self.db.execute("UPDATE payroll_runs SET locked=0, status=?, approved_by=NULL, approved_at=NULL "
                            "WHERE id=?", (status, run_id))
            self.db.execute("INSERT INTO payroll_approvals(run_id, action, by_user, at, reason) VALUES (?,?,?,?,?)",
                            (run_id, "unlocked", self.username, now_iso(), reason))
            self.log("payroll_run", "unlock", company_id=run["company_id"],
                     old={"status": run["status"], "locked": run["locked"]}, new={"status": status}, reason=reason)
        return True

    def delete_run(self, run_id: int, reason: str = "Deleted in simple mode") -> None:
        """Delete one payroll month (one version) and everything computed for it."""
        run = self.get_run(run_id)
        with self.db.transaction():
            for t in ("payroll_anomalies", "monthly_tds", "annual_tax_computations", "monthly_salary",
                      "payroll_approvals"):
                self.db.execute(f"DELETE FROM {t} WHERE run_id=?", (run_id,))
            self.db.execute("UPDATE payroll_submissions SET run_id=NULL WHERE run_id=?", (run_id,))
            self.db.execute("DELETE FROM payroll_runs WHERE id=?", (run_id,))
            self.log("payroll_run", "delete", company_id=run["company_id"],
                     old={"fy": fy_label(run["fy"]), "month": run["month_index"], "version": run["version"],
                          "status": run["status"]}, reason=reason)

    def _purge_employees(self, emp_ids: list[int]) -> None:
        if not emp_ids:
            return
        q = ",".join("?" * len(emp_ids))
        self.db.execute(f"DELETE FROM salary_structure_revisions WHERE structure_id IN (SELECT id FROM "
                        f"salary_structures WHERE employee_id IN ({q}))", emp_ids)
        for t in ("payroll_anomalies", "monthly_tds", "annual_tax_computations", "monthly_salary",
                  "tax_declarations", "tax_regime_selections", "previous_employer_details", "salary_structures"):
            self.db.execute(f"DELETE FROM {t} WHERE employee_id IN ({q})", emp_ids)
        self.db.execute(f"DELETE FROM employees WHERE id IN ({q})", emp_ids)

    def delete_employee(self, employee_id: int, reason: str = "Deleted in simple mode") -> None:
        """Delete an employee with all their salary months, TDS, structures and declarations. The audit trail
        keeps its earlier entries (it is tamper-evident); the deletion itself is logged."""
        emp = self.get_employee(employee_id)
        with self.db.transaction():
            self._purge_employees([employee_id])
            self.log("employee", "delete", company_id=emp["company_id"], employee_id=employee_id,
                     old={"emp_code": emp["emp_code"]}, reason=reason)

    def effective_month_row(self, employee_id: int, fy: int, month_index: int) -> dict | None:
        """The approved (or historical) record of an employee for one month - latest version wins."""
        row = self.db.one(
            "SELECT m.*, r.status AS run_status, r.version FROM monthly_salary m JOIN payroll_runs r ON r.id=m.run_id"
            f" WHERE m.employee_id=? AND r.fy=? AND r.month_index=? AND r.status IN ({','.join('?' * len(APPROVED_STATUSES))})"
            " ORDER BY CASE r.status WHEN 'approved' THEN 0 ELSE 1 END, r.version DESC LIMIT 1",
            (employee_id, fy, month_index, *APPROVED_STATUSES))
        if row:
            for k in MONEY_KEYS:
                if k in row:
                    row[k] = D(row[k])
        return row

    def employee_year_history(self, employee_id: int, fy: int) -> dict[int, dict]:
        out = {}
        for i in range(1, 13):
            row = self.effective_month_row(employee_id, fy, i)
            if row:
                out[i] = row
        return out

    # ------------------------------------------------------------- declarations
    def get_declaration(self, employee_id: int, fy: int) -> tuple[Declaration, dict]:
        row = self.db.one("SELECT * FROM tax_declarations WHERE employee_id=? AND fy=?", (employee_id, fy))
        emp = self.get_employee(employee_id)
        decl = Declaration(regime=emp.get("regime_declared") or None)
        meta = {"status": "none", "approval_status": "none", "approved_by": None, "notes": ""}
        if row:
            data = json.loads(row["data_json"])
            names = {f.name for f in dc_fields(Declaration)}
            for k, v in data.items():
                if k in names:
                    if isinstance(getattr(decl, k), Decimal):
                        v = D(v)
                    setattr(decl, k, v)
            meta = {k: row[k] for k in ("status", "approval_status", "approved_by", "approved_at", "notes",
                                        "updated_by", "updated_at")}
        prev = self.db.one("SELECT * FROM previous_employer_details WHERE employee_id=? AND fy=?", (employee_id, fy))
        if prev:
            decl.prev_employer_salary = D(prev["salary"])
            decl.prev_employer_tds = D(prev["tds"])
            decl.prev_employer_pf = D(prev["pf"])
            decl.prev_employer_pt = D(prev["professional_tax"])
            meta["prev_employer_name"] = prev["employer_name"]
            meta["prev_employer_tan"] = prev["employer_tan"]
        return decl, meta

    def save_declaration(self, employee_id: int, fy: int, decl: Declaration, status: str = "provisional",
                         notes: str | None = None, prev_employer: dict | None = None) -> None:
        emp = self.get_employee(employee_id)
        data = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(decl).items()
                if not k.startswith("prev_employer")}
        old_decl, old_meta = self.get_declaration(employee_id, fy)
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO tax_declarations(employee_id, fy, data_json, status, approval_status, notes, updated_by,"
                " updated_at) VALUES (?,?,?,?, 'pending', ?,?,?) ON CONFLICT(employee_id, fy) DO UPDATE SET"
                " data_json=excluded.data_json, status=excluded.status, approval_status='pending',"
                " approved_by=NULL, approved_at=NULL, notes=excluded.notes, updated_by=excluded.updated_by,"
                " updated_at=excluded.updated_at",
                (employee_id, fy, json.dumps(data), status, notes, self.username, now_iso()))
            pe = prev_employer or {}
            self.db.execute(
                "INSERT INTO previous_employer_details(employee_id, fy, employer_name, employer_tan, salary, tds, pf,"
                " professional_tax) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(employee_id, fy) DO UPDATE SET"
                " employer_name=excluded.employer_name, employer_tan=excluded.employer_tan, salary=excluded.salary,"
                " tds=excluded.tds, pf=excluded.pf, professional_tax=excluded.professional_tax",
                (employee_id, fy, pe.get("name"), pe.get("tan"), _s(decl.prev_employer_salary),
                 _s(decl.prev_employer_tds), _s(decl.prev_employer_pf), _s(decl.prev_employer_pt)))
            if old_decl.regime != decl.regime:
                self.db.execute("UPDATE employees SET regime_declared=?, updated_at=? WHERE id=?",
                                (decl.regime, now_iso(), employee_id))
                self.db.execute("INSERT INTO tax_regime_selections(employee_id, fy, regime, intimation_date, remarks,"
                                " created_at) VALUES (?,?,?,?,?,?)",
                                (employee_id, fy, decl.regime or "new", now_iso()[:10],
                                 "Changed via declaration screen" if decl.regime else "No intimation - default",
                                 now_iso()))
                self.log("tax_regime", "change", company_id=emp["company_id"], employee_id=employee_id,
                         old=old_decl.regime, new=decl.regime, reason=notes)
            old_data = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(old_decl).items()}
            new_data = {k: (str(v) if isinstance(v, Decimal) else v) for k, v in asdict(decl).items()}
            changed = {k: v for k, v in new_data.items() if old_data.get(k) != v}
            self.log("tax_declaration", "save", company_id=emp["company_id"], employee_id=employee_id,
                     old={k: old_data.get(k) for k in changed}, new={**changed, "status": status}, reason=notes)

    def approve_declaration(self, employee_id: int, fy: int, approve: bool, notes: str | None = None) -> None:
        emp = self.get_employee(employee_id)
        status = "approved" if approve else "rejected"
        cur = self.db.execute("UPDATE tax_declarations SET approval_status=?, approved_by=?, approved_at=?,"
                              " notes=COALESCE(?, notes) WHERE employee_id=? AND fy=?",
                              (status, self.username, now_iso(), notes, employee_id, fy))
        if cur.rowcount == 0:
            raise RepositoryError("No declaration saved for this employee and year")
        self.db.execute("UPDATE tax_regime_selections SET approved_by=?, approved_at=? WHERE employee_id=? AND fy=?"
                        " AND approved_by IS NULL", (self.username, now_iso(), employee_id, fy))
        self.log("tax_declaration", status, company_id=emp["company_id"], employee_id=employee_id, reason=notes)

    # ------------------------------------------------------------- TDS + computations
    def save_monthly_tds(self, run_id: int, employee_id: int, system_normal, system_incentive, annual_tax,
                         regime, flags, calc_version) -> None:
        existing = self.db.one("SELECT * FROM monthly_tds WHERE run_id=? AND employee_id=?", (run_id, employee_id))
        if existing and existing["override_reason"]:
            # keep the CA's override, refresh the system figures
            self.db.execute("UPDATE monthly_tds SET system_normal=?, system_incentive=?, annual_tax=?, regime=?,"
                            " flags_json=?, calc_version=? WHERE id=?",
                            (_s(system_normal), _s(system_incentive), _s(annual_tax), regime, json.dumps(flags),
                             calc_version, existing["id"]))
            return
        self.db.execute(
            "INSERT INTO monthly_tds(run_id, employee_id, system_normal, system_incentive, final_normal,"
            " final_incentive, annual_tax, regime, flags_json, calc_version) VALUES (?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(run_id, employee_id) DO UPDATE SET system_normal=excluded.system_normal,"
            " system_incentive=excluded.system_incentive, final_normal=excluded.final_normal,"
            " final_incentive=excluded.final_incentive, annual_tax=excluded.annual_tax, regime=excluded.regime,"
            " flags_json=excluded.flags_json, calc_version=excluded.calc_version",
            (run_id, employee_id, _s(system_normal), _s(system_incentive), _s(system_normal), _s(system_incentive),
             _s(annual_tax), regime, json.dumps(flags), calc_version))

    def monthly_tds(self, run_id: int) -> dict[int, dict]:
        return {r["employee_id"]: r for r in self.db.query("SELECT * FROM monthly_tds WHERE run_id=?", (run_id,))}

    def override_tds(self, run_id: int, employee_id: int, normal, incentive, reason: str) -> None:
        if not reason or not reason.strip():
            raise RepositoryError("A reason is mandatory for a TDS override")
        run = self.get_run(run_id)
        if run["locked"]:
            raise RepositoryError("Payroll is approved and locked")
        row = self.db.one("SELECT * FROM monthly_tds WHERE run_id=? AND employee_id=?", (run_id, employee_id))
        if not row:
            raise RepositoryError("Compute TDS before overriding it")
        if D(normal) < 0 or D(incentive) < 0:
            raise RepositoryError("TDS cannot be negative")
        self.db.execute("UPDATE monthly_tds SET final_normal=?, final_incentive=?, override_reason=?, overridden_by=?,"
                        " overridden_at=? WHERE id=?",
                        (_s(normal), _s(incentive), reason, self.username, now_iso(), row["id"]))
        self.log("tds_override", "override", company_id=run["company_id"], employee_id=employee_id,
                 old={"system_normal": row["system_normal"], "system_incentive": row["system_incentive"],
                      "previous_final": [row["final_normal"], row["final_incentive"]]},
                 new={"final_normal": _s(normal), "final_incentive": _s(incentive)}, reason=reason,
                 calc_version=row["calc_version"])

    def clear_override(self, run_id: int, employee_id: int, reason: str) -> None:
        row = self.db.one("SELECT * FROM monthly_tds WHERE run_id=? AND employee_id=?", (run_id, employee_id))
        if not row:
            return
        self.db.execute("UPDATE monthly_tds SET final_normal=system_normal, final_incentive=system_incentive,"
                        " override_reason=NULL, overridden_by=NULL, overridden_at=NULL WHERE id=?", (row["id"],))
        run = self.get_run(run_id)
        self.log("tds_override", "clear", company_id=run["company_id"], employee_id=employee_id, reason=reason)

    def save_tax_computation(self, employee_id: int, run_id: int | None, fy: int, regime: str, annual_tax,
                             computation: dict, calc_version: str) -> None:
        if run_id is not None:
            self.db.execute("DELETE FROM annual_tax_computations WHERE employee_id=? AND run_id=?", (employee_id, run_id))
        self.db.execute("INSERT INTO annual_tax_computations(employee_id, run_id, fy, regime, annual_tax,"
                        " computation_json, calc_version, created_at) VALUES (?,?,?,?,?,?,?,?)",
                        (employee_id, run_id, fy, regime, _s(annual_tax), json.dumps(computation, default=str),
                         calc_version, now_iso()))

    def tax_computation_history(self, employee_id: int, fy: int) -> list[dict]:
        return self.db.query("SELECT * FROM annual_tax_computations WHERE employee_id=? AND fy=? ORDER BY id DESC",
                             (employee_id, fy))

    # ------------------------------------------------------------- configuration approval
    def config_approval(self, year_code: str, file_hash: str) -> dict | None:
        return self.db.one("SELECT * FROM tax_config_versions WHERE year_code=? AND file_hash=?", (year_code, file_hash))

    def set_config_approval(self, year_code: str, version: str, file_hash: str, status: str, remarks: str,
                            config_json: str) -> None:
        self.db.execute(
            "INSERT INTO tax_config_versions(year_code, config_version, file_hash, status, approved_by, approved_at,"
            " remarks, config_json) VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(year_code, file_hash) DO UPDATE SET"
            " status=excluded.status, approved_by=excluded.approved_by, approved_at=excluded.approved_at,"
            " remarks=excluded.remarks",
            (year_code, version, file_hash, status, self.username, now_iso(), remarks, config_json))
        self.log("tax_config", status, new={"year_code": year_code, "version": version, "hash": file_hash},
                 reason=remarks)

    # ------------------------------------------------------------- submissions / history
    def submission(self, submission_id: str) -> dict | None:
        return self.db.one("SELECT * FROM payroll_submissions WHERE submission_id=?", (submission_id,))

    def submission_by_hash(self, file_hash: str) -> dict | None:
        return self.db.one("SELECT * FROM payroll_submissions WHERE file_hash=?", (file_hash,))

    def record_submission(self, company_id, submission_id, fy, month_index, version, direction, kind, file_name,
                          file_hash, run_id, status) -> None:
        self.db.execute(
            "INSERT INTO payroll_submissions(company_id, submission_id, fy, month_index, version, direction, kind,"
            " file_name, file_hash, run_id, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (company_id, submission_id, fy, month_index, version, direction, kind, file_name, file_hash, run_id,
             status, now_iso()))
        self.log("submission", f"{direction}:{kind}", company_id=company_id,
                 new={"submission_id": submission_id, "fy": fy, "month": month_index, "version": version,
                      "file": file_name})

    def submissions(self, company_id: int | None = None) -> list[dict]:
        sql = "SELECT s.*, c.name AS company_name, c.code AS company_code FROM payroll_submissions s JOIN companies c" \
              " ON c.id=s.company_id"
        params = []
        if company_id:
            sql += " WHERE s.company_id=?"
            params.append(company_id)
        return self.db.query(sql + " ORDER BY s.id DESC", params)

    def record_import(self, company_id, file_name, file_hash, file_type, rows, result,
                      undo: dict | None = None) -> None:
        self.db.execute("INSERT INTO import_history(company_id, file_name, file_hash, file_type, rows_imported, result,"
                        " imported_by, imported_at, undo_info) VALUES (?,?,?,?,?,?,?,?,?)",
                        (company_id, file_name, file_hash, file_type, rows, result, self.username, now_iso(),
                         json.dumps(undo) if undo is not None else None))
        self.log("import", file_type, company_id=company_id, new={"file": file_name, "rows": rows, "result": result})

    def import_undo_summary(self, import_id: int) -> dict:
        """What 'Delete this import' would remove (only items that still exist)."""
        row = self.db.one("SELECT * FROM import_history WHERE id=?", (import_id,))
        if not row:
            raise RepositoryError("Import not found")
        legacy = not row.get("undo_info")
        info = self._legacy_undo(row) if legacy else json.loads(row["undo_info"])
        runs = [r for r in (self.get_run_or_none(i) for i in info.get("runs_created", [])) if r]
        run_ids = {r["id"] for r in runs}
        rows = {int(k): v for k, v in info.get("rows_written", {}).items()
                if int(k) not in run_ids and self.get_run_or_none(int(k))}
        emps, kept = [], 0
        for e in info.get("employees_created", []):
            if not self.db.scalar("SELECT 1 FROM employees WHERE id=?", (e,)):
                continue
            other = [m["run_id"] for m in self.db.query("SELECT run_id FROM monthly_salary WHERE employee_id=?", (e,))
                     if m["run_id"] not in run_ids and not (m["run_id"] in rows and e in rows[m["run_id"]])]
            if other:      # also used in a month this import did not create: keep the employee
                kept += 1
            else:
                emps.append(e)
        n_rows = sum(self.db.scalar(f"SELECT COUNT(*) FROM monthly_salary WHERE run_id=? AND employee_id IN "
                                    f"({','.join('?' * len(v))})", (k, *v)) for k, v in rows.items() if v)
        return {"row": row, "runs": runs, "rows_written": rows, "row_count": n_rows, "employees": emps,
                "employees_kept": kept, "submission_hash": info.get("submission_hash"), "legacy": legacy}

    LEGACY_WINDOW_SECONDS = 120

    def _legacy_undo(self, row: dict) -> dict:
        """An import recorded before undo information was kept: find what it created from the records themselves.
        An import runs in one database transaction, so the months it created carry its file name in their notes and
        were created, like any employees it added, in the moments just before the import was recorded."""
        from datetime import datetime, timedelta
        end = row["imported_at"]
        start = (datetime.fromisoformat(end) - timedelta(seconds=self.LEGACY_WINDOW_SECONDS)).isoformat(sep=" ")
        cid, fname, ftype = row["company_id"], row["file_name"] or "", row["file_type"]
        if ftype == "payroll_package":
            sub = self.db.one("SELECT * FROM payroll_submissions WHERE file_hash=? AND direction='incoming'",
                              (row["file_hash"],)) if row.get("file_hash") else None
            runs = [r["id"] for r in self.db.query("SELECT id FROM payroll_runs WHERE submission_id=?",
                                                     (sub["submission_id"],))] if sub else []
            return {"runs_created": runs, "submission_hash": row.get("file_hash") if sub else None}
        sources = {"excel": ("excel",), "excel_history": ("historical_import",),
                   "ca_workings_history": ("historical_import",)}.get(ftype)
        if sources is None:
            return {}
        runs = [r["id"] for r in self.db.query(
            f"SELECT id FROM payroll_runs WHERE company_id=? AND source IN ({','.join('?' * len(sources))}) "
            "AND created_at BETWEEN ? AND ? AND notes LIKE ?", (cid, *sources, start, end, f"% from {fname}"))]
        emps = [e["id"] for e in self.db.query("SELECT id FROM employees WHERE company_id=? AND created_at "
                                               "BETWEEN ? AND ?", (cid, start, end))]
        return {"runs_created": runs, "employees_created": emps}

    def delete_import(self, import_id: int, reason: str = "Import deleted") -> dict:
        """Remove the data one import created: months it created, rows it wrote into existing months, employees it
        created (with all their months). Employees that already existed are kept. The import-history line is
        removed; the audit trail keeps a record of both the import and its deletion."""
        s = self.import_undo_summary(import_id)
        locked = [r for r in s["runs"] if r["locked"]] + \
            [self.get_run(k) for k in s["rows_written"] if self.get_run(k)["locked"]]
        simple = (self.get_setting("ui_mode") or "simple") == "simple"
        if locked and not simple:
            raise RepositoryError("A month created by this import is approved and locked. Reopen it first.")
        with self.db.transaction():
            for r in s["runs"]:
                self.delete_run(r["id"], reason)
            for run_id, emp_ids in s["rows_written"].items():
                if simple:
                    self.unlock_run(run_id, reason)
                for e in emp_ids:
                    for t in ("monthly_salary", "monthly_tds", "annual_tax_computations", "payroll_anomalies"):
                        self.db.execute(f"DELETE FROM {t} WHERE run_id=? AND employee_id=?", (run_id, e))
            self._purge_employees(s["employees"])
            if s["submission_hash"]:
                self.db.execute("DELETE FROM payroll_submissions WHERE file_hash=? AND direction='incoming'",
                                (s["submission_hash"],))
            self.db.execute("DELETE FROM import_history WHERE id=?", (import_id,))
            self.log("import", "delete", company_id=s["row"]["company_id"], reason=reason,
                     old={"file": s["row"]["file_name"], "imported_at": s["row"]["imported_at"],
                          "months_deleted": len(s["runs"]), "rows_deleted": s["row_count"],
                          "employees_deleted": len(s["employees"])})
        return {"months": len(s["runs"]), "rows": s["row_count"], "employees": len(s["employees"])}

    def record_export(self, company_id, report, file_name) -> None:
        self.db.execute("INSERT INTO export_history(company_id, report, file_name, exported_by, exported_at)"
                        " VALUES (?,?,?,?,?)", (company_id, report, file_name, self.username, now_iso()))
        self.log("export", report, company_id=company_id, new={"file": file_name})

    def import_history(self, company_id: int | None = None) -> list[dict]:
        if company_id:
            return self.db.query("SELECT * FROM import_history WHERE company_id=? ORDER BY id DESC", (company_id,))
        return self.db.query("SELECT * FROM import_history ORDER BY id DESC")

    # ------------------------------------------------------------- anomalies
    def replace_anomalies(self, run_id: int, items: list[dict]) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM payroll_anomalies WHERE run_id=? AND status='open'", (run_id,))
            for a in items:
                self.db.execute("INSERT INTO payroll_anomalies(run_id, employee_id, kind, severity, method, score,"
                                " explanation, created_at) VALUES (?,?,?,?,?,?,?,?)",
                                (run_id, a.get("employee_id"), a["kind"], a["severity"], a["method"], a.get("score"),
                                 a["explanation"], now_iso()))

    def anomalies(self, run_id: int) -> list[dict]:
        return self.db.query("SELECT a.*, e.emp_code, e.name FROM payroll_anomalies a LEFT JOIN employees e"
                             " ON e.id=a.employee_id WHERE a.run_id=? ORDER BY CASE severity WHEN 'high' THEN 0"
                             " WHEN 'medium' THEN 1 ELSE 2 END, a.id", (run_id,))

    def set_anomaly_status(self, anomaly_id: int, status: str) -> None:
        self.db.execute("UPDATE payroll_anomalies SET status=?, reviewed_by=? WHERE id=?",
                        (status, self.username, anomaly_id))

    # ------------------------------------------------------------- column mappings
    def column_mappings(self, company_id: int | None) -> dict[str, str]:
        rows = self.db.query("SELECT source_header, target_field FROM column_mappings WHERE company_id IS ?",
                             (company_id,))
        return {r["source_header"]: r["target_field"] for r in rows}

    def save_column_mapping(self, company_id: int | None, mapping: dict[str, str]) -> None:
        with self.db.transaction():
            for src, tgt in mapping.items():
                self.db.execute("DELETE FROM column_mappings WHERE company_id IS ? AND source_header=?",
                                (company_id, src))
                if tgt:
                    self.db.execute("INSERT INTO column_mappings(company_id, source_header, target_field,"
                                    " confirmed_by, confirmed_at) VALUES (?,?,?,?,?)",
                                    (company_id, src, tgt, self.username, now_iso()))
        self.log("column_mapping", "save", company_id=company_id, new=mapping)

    # ------------------------------------------------------------- dashboard figures
    def run_totals(self, run_id: int) -> dict:
        keys = ("earned_gross", "total_deductions", "net_pay", "tds_normal", "tds_incentive", "incentives")
        rows = self.db.query(f"SELECT {', '.join(keys)} FROM monthly_salary WHERE run_id=?", (run_id,))
        tot = {k: ZERO for k in keys + ("tds",)}
        for r in rows:
            for k in keys:
                tot[k] += D(r[k])
            tot["tds"] += D(r["tds_normal"]) + D(r["tds_incentive"])
        tot["employees"] = len(rows)
        return tot
