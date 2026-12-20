"""Dashboard, company / client master and employee master pages (shared by both apps)."""
from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget, QGroupBox
from PySide6.QtCore import Qt

from core.fy import fy_label, fy_of, fy_month_index, MONTH_NAMES
from core.money import D, inr
from core.security import valid_ifsc, valid_pan, valid_tan
from database.models import RUN_STATUS_LABELS, STRUCTURE_KEYS
from ui_common import theme
from ui_common.widgets import (Column, CompanyPicker, DictTableModel, Page, ask, banner, button, card, error,
                               form, get_reason, guarded, hbox, info, make_table, search_box, warn)


# ============================================================ dashboard
class DashboardPage(Page):
    title = "Dashboard"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.hint_label = QLabel()
        self.hint_label.setObjectName("PageHint")
        self.root.addWidget(self.hint_label)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.root.addLayout(hbox(QLabel("Client / company"), self.picker))
        grid = QGridLayout()
        self.cards = {}
        for i, (key, label) in enumerate([("employees", "Active employees"), ("month", "Current payroll month"),
                                          ("status", "Status of current month"), ("gross", "Gross salary (month)"),
                                          ("tds", "TDS (month)"), ("net", "Net pay (month)"),
                                          ("pending", "Runs awaiting action"), ("anomalies", "Open anomalies")]):
            c = card("-", label)
            self.cards[key] = c
            grid.addWidget(c, i // 4, i % 4)
        self.root.addLayout(grid)
        self.notice = banner("")
        self.root.addWidget(self.notice)
        self.root.addWidget(QLabel("Recent payroll versions"))
        self.model = DictTableModel([
            Column("period", "Month", width=150), Column("version", "Ver.", "number", width=60),
            Column("status_label", "Status", width=170), Column("source", "Source", width=140),
            Column("employees", "Employees", "number", width=90), Column("gross", "Gross", "money"),
            Column("tds", "TDS", "money"), Column("net", "Net pay", "money"),
            Column("created_at", "Created", width=150), Column("approved_by", "Approved by")])
        self.table = make_table(self.model)
        self.root.addWidget(self.table, 1)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        repo, cid = self.repo, self.ctx.company_id
        today = date.today()
        fy = fy_of(today)
        m = fy_month_index(today.month)
        self.hint_label.setText(f"{theme.TAGLINE}  |  {theme.DEVELOPER}, {theme.FIRM}  |  Today: "
                                f"{today:%d %b %Y} (FY {fy_label(fy)})")
        if cid is None:
            for c in self.cards.values():
                c.value_label.setText("-")
            self.notice.setText("No company has been set up yet. Open <b>Company Master</b> (Client app) or "
                                "<b>Clients</b> (CA app) to add one, or load the synthetic demo data from "
                                "<b>Settings</b>.")
            self.model.set_rows([])
            return
        emps = repo.list_employees(cid, include_inactive=False)
        self.cards["employees"].value_label.setText(str(len(emps)))
        self.cards["month"].value_label.setText(f"{MONTH_NAMES[m - 1]} {fy_label(fy)}")
        run = repo.latest_run(cid, fy, m)
        self.cards["status"].value_label.setText(RUN_STATUS_LABELS.get(run["status"], run["status"]) if run else
                                                 "Not started")
        rows = []
        pending = 0
        for r in repo.list_runs(cid)[:40]:
            t = repo.run_totals(r["id"])
            if r["status"] in (("imported", "under_review", "reopened") if self.ctx.is_ca else
                               ("draft", "validated", "reopened")):
                pending += 1
            rows.append({**r, "period": f"{MONTH_NAMES[r['month_index'] - 1]} {fy_label(r['fy'])}",
                         "status_label": RUN_STATUS_LABELS.get(r["status"], r["status"]),
                         "employees": t.get("employees"), "gross": t.get("earned_gross"),
                         "tds": D(t.get("tds_normal")) + D(t.get("tds_incentive")), "net": t.get("net_pay")})
        self.model.set_rows(rows)
        if run:
            t = repo.run_totals(run["id"])
            self.cards["gross"].value_label.setText(inr(D(t.get("earned_gross"))))
            self.cards["tds"].value_label.setText(inr(D(t.get("tds_normal")) + D(t.get("tds_incentive"))))
            self.cards["net"].value_label.setText(inr(D(t.get("net_pay"))))
            self.cards["anomalies"].value_label.setText(
                str(sum(1 for a in repo.anomalies(run["id"]) if a.get("status") == "open")))
        else:
            for k in ("gross", "tds", "net", "anomalies"):
                self.cards[k].value_label.setText("-")
        self.cards["pending"].value_label.setText(str(pending))
        notes = []
        if self.ctx.is_ca:
            for y in sorted({fy, fy - 1}):
                try:
                    cfg = self.ctx.registry.get(y)
                    if not self.ctx.registry.is_approved(cfg):
                        notes.append(f"Tax configuration <b>{cfg.year_code}</b> is awaiting CA approval - TDS "
                                     f"computation for that year is blocked (see <b>Tax Configuration</b>).")
                except Exception as exc:  # noqa: BLE001
                    notes.append(str(exc))
        else:
            if not repo.get_setting("ca_sign_pub") and not self.ctx.simple:
                notes.append("The CA's key card has not been imported yet - <b>Settings &gt; Security keys</b>. "
                             "Without it, files to the CA are protected with a password you agree with your CA.")
        if self.ctx.simple:
            notes.append("<b>Simple mode.</b> " + (
                "Monthly steps: Receive the client file (Import Client Payroll) &rarr; Payroll Review &amp; TDS: "
                "Compute TDS, check, Finalise &rarr; Export approved package back to the client."
                if self.ctx.is_ca else
                "Monthly steps: Monthly Salary (Prepare the month, or fill the Excel template) &rarr; edit "
                "&rarr; Submit Payroll to CA &rarr; Import Approved Payroll &rarr; Reports (payslips, bank file)."))
        self.notice.setText("<br>".join(notes) or "All set. Synthetic demo data must never be mixed with real "
                                                  "client data.")


# ============================================================ companies
COMPANY_SPEC = [
    ("code", "Company code *", "text", "Short unique code, e.g. BSPL"),
    ("name", "Company name *", "text"),
    ("address", "Address", "multiline"),
    ("pan", "Company PAN", "text"),
    ("tan", "TAN", "text"),
    ("contact_person", "Contact person", "text"),
    ("email", "Email", "text"),
    ("mobile", "Mobile", "text"),
    ("payroll_frequency", "Payroll frequency", "combo", ["Monthly"]),
    ("logo_path", "Logo file (optional)", "text", "Path to a PNG/JPG logo for reports"),
]


class CompaniesPage(Page):
    title = "Company Master"
    hint = "Company details used on salary sheets, payslips and reports."

    def __init__(self, ctx, parent=None):
        if ctx.is_ca:
            self.title = "Clients"
            self.hint = ("Multi-client register. Each client's data is kept separate; a client's signing key is "
                         "registered on the first payroll package received from it (trust on first use).")
        super().__init__(ctx, parent)
        self.model = DictTableModel([
            Column("code", "Code", width=110), Column("name", "Name", width=280), Column("tan", "TAN"),
            Column("pan", "PAN"), Column("contact_person", "Contact"), Column("email", "Email", width=180),
            Column("employees", "Employees", "number", width=90), Column("key", "Client key", width=120),
            Column("active", "Active", "bool", width=70)])
        self.table = make_table(self.model)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        s = search_box(self.table)
        self.root.addLayout(hbox(button("Add", self.add, "Primary"), button("Edit", self.edit),
                                 button("Set as current", self.make_current),
                                 button("Activate / deactivate", self.toggle),
                                 button("Delete permanently...", self.delete_permanently, "Danger"),
                                 None, s, stretch_end=False))
        self.root.addWidget(self.table, 1)

    def refresh(self):
        rows = []
        for c in self.repo.list_companies():
            rows.append({**c, "employees": len(self.repo.list_employees(c["id"], include_inactive=False)),
                         "key": "registered" if c.get("client_sign_pub") else "-"})
        self.model.set_rows(rows)

    def _validate(self, v: dict) -> str | None:
        if not v.get("code") or not v.get("name"):
            return "Code and name are required."
        if v.get("tan") and not valid_tan(v["tan"].upper()):
            return "TAN format is invalid (expected AAAA99999A)."
        if v.get("pan") and not valid_pan(v["pan"].upper()):
            return "Company PAN format is invalid."
        return None

    @guarded
    def add(self):
        self.ctx.session.require("edit")
        v = form(self, "Add company", COMPANY_SPEC, {"payroll_frequency": "Monthly"})
        if not v:
            return
        msg = self._validate(v)
        if msg:
            warn(self, msg)
            return
        v["code"] = v["code"].upper()
        cid = self.repo.save_company(v)
        if self.ctx.company_id is None:
            self.ctx.set_company(cid)
        self.refresh()

    @guarded
    def edit(self):
        row = self.model.selected_row(self.table)
        if not row:
            return
        self.ctx.session.require("edit")
        v = form(self, f"Edit {row['code']}", COMPANY_SPEC, row)
        if not v:
            return
        msg = self._validate(v)
        if msg:
            warn(self, msg)
            return
        v["id"] = row["id"]
        self.repo.save_company(v, reason="Edited in company master")
        self.refresh()

    @guarded
    def make_current(self):
        row = self.model.selected_row(self.table)
        if row:
            self.ctx.set_company(row["id"])
            self.ctx.status(f"Current company: {row['code']}")

    @guarded
    def toggle(self):
        row = self.model.selected_row(self.table)
        if not row:
            return
        self.ctx.session.require("edit")
        r = get_reason(self, "Change status", f"{'Deactivate' if row['active'] else 'Activate'} {row['code']}?")
        if r:
            self.repo.save_company({**row, "active": 0 if row["active"] else 1}, reason=r["reason"])
            self.refresh()

    @guarded
    def delete_permanently(self):
        row = self.model.selected_row(self.table)
        if not row:
            warn(self, "Select the company to delete.")
            return
        self.ctx.session.require("*")
        if not ask(self, f"Permanently delete {row['code']} and ALL its data?\n\n"
                         "This removes the company, its employees, salary structures, every payroll month and "
                         "version, TDS, declarations, package history and its audit-trail entries.\n\n"
                         "It CANNOT be undone. Salary and TDS records may have to be retained by law - take a "
                         "backup first (Backup & Restore) and keep it safely.\n\n"
                         "Backup files and reports already exported are not deleted - remove those yourself "
                         "if required.\n\nContinue?", "Delete company permanently"):
            return
        r = get_reason(self, "Delete company permanently",
                       f"Type the company code {row['code']} to confirm, and give a reason.",
                       [("code", "Company code", "")])
        if not r:
            return
        counts = self.repo.delete_company(row["id"], r.get("code", ""), r["reason"])
        if self.ctx.company_id == row["id"] or self.repo.get_setting("last_company_id") == str(row["id"]):
            rest = self.repo.list_companies(active_only=True)
            nxt = rest[0]["id"] if rest else None
            if nxt is None:
                self.repo.set_setting("last_company_id", None)
            self.ctx.set_company(nxt)
        self.refresh()
        info(self, f"{row['code']} deleted: {counts['employees']} employee(s), {counts['payroll_versions']} "
                   f"payroll version(s) and {counts['audit_entries']} audit entries removed. The deletion "
                   "itself is recorded in the audit trail (without personal data).")


# ============================================================ employees
EMP_SPEC = [
    ("emp_code", "Employee code *", "text"),
    ("name", "Name *", "text"),
    ("designation", "Designation", "text"),
    ("department", "Department", "text"),
    ("employment_type", "Employment type", "combo", ["Payroll", "Contract", "Trainee", "Consultant"]),
    ("status", "Status", "combo", ["Active", "Resigned", "Inactive"]),
    ("pan", "PAN", "text", "Stored encrypted; masked on screens"),
    ("dob", "Date of birth (YYYY-MM-DD)", "text"),
    ("doj", "Date of joining (YYYY-MM-DD)", "text"),
    ("dor", "Date of resignation (YYYY-MM-DD)", "text"),
    ("residential_status", "Residential status", "combo", ["Resident", "Non-resident"]),
    ("bank_name", "Bank name", "text"),
    ("bank_account", "Bank account no.", "text", "Stored encrypted; masked on screens"),
    ("ifsc", "IFSC", "text"),
    ("incentive_eligible", "Eligible for incentive / commission", "check"),
    ("regime_declared", "Tax regime intimated", "combo",
     [("", "No intimation (default regime applies)"), ("new", "New regime (s.115BAC)"), ("old", "Old regime")]),
]

STRUCT_SPEC = [
    ("effective_from", "Effective from (YYYY-MM) *", "text"),
    ("basic", "Basic", "text"), ("hra", "HRA", "text"), ("supplementary", "Supplementary allowance", "text"),
    ("conveyance", "Conveyance", "text"), ("medical", "Medical allowance", "text"),
    ("other_allowance", "Other allowance", "text"), ("pf_monthly", "Employee PF per month", "text"),
    ("pt_monthly", "Professional tax per month", "text"), ("employer_nps", "Employer NPS per month", "text"),
]


def _check_date(v: str) -> bool:
    if not v:
        return True
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


class EmployeesPage(Page):
    title = "Employee Master"
    hint = ("PAN and bank account numbers are encrypted in the database and masked here. Salary structure "
            "revisions are kept as history with an effective month and reason.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.model = DictTableModel([
            Column("emp_code", "Code", width=90), Column("name", "Name", width=200),
            Column("designation", "Designation"), Column("department", "Department"),
            Column("status", "Status", width=80), Column("pan", "PAN (masked)"), Column("doj", "DOJ", width=95),
            Column("dor", "DOR", width=95), Column("bank_account", "Bank A/c (masked)"),
            Column("ifsc", "IFSC", width=110), Column("regime_declared", "Regime", width=70),
            Column("fixed_gross", "Fixed gross", "money")])
        self.table = make_table(self.model)
        self.table.doubleClicked.connect(lambda *_: self.edit())
        self.table.clicked.connect(lambda *_: self.load_structures())
        s = search_box(self.table, "Search code, name, department...")
        extra = [button("Delete employee", self.delete, "Danger")] if ctx.simple else []
        self.root.addLayout(hbox(QLabel("Company"), self.picker, None,
                                 button("Add employee", self.add, "Primary"), button("Edit", self.edit),
                                 button("Resign / deactivate", self.deactivate),
                                 button("Revise salary structure", self.revise), *extra, s, stretch_end=False))
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        box = QGroupBox("Salary structure history of the selected employee")
        bl = QVBoxLayout(box)
        self.smodel = DictTableModel([Column("effective_from", "Effective from", width=110)] +
                                     [Column(k, k.replace("_", " ").title(), "money") for k in STRUCTURE_KEYS] +
                                     [Column("reason", "Reason", width=220), Column("created_by", "By")])
        self.stable = make_table(self.smodel, sortable=False)
        bl.addWidget(self.stable)
        split.addWidget(box)
        split.setSizes([480, 200])
        self.root.addWidget(split, 1)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        cid = self.ctx.company_id
        if cid is None:
            self.model.set_rows([])
            return
        today = date.today()
        ym = f"{today.year:04d}-{today.month:02d}"
        rows = []
        for e in self.repo.list_employees(cid):
            st = self.repo.structure_as_of(e["id"], ym)
            rows.append({**e, "fixed_gross": D(st["fixed_gross"]) if st else None})
        self.model.set_rows(rows)
        self.smodel.set_rows([])

    def load_structures(self):
        row = self.model.selected_row(self.table)
        self.smodel.set_rows([{**s, **{k: D(s[k]) for k in STRUCTURE_KEYS}}
                              for s in self.repo.list_structures(row["id"])] if row else [])

    def _clean(self, v: dict) -> str | None:
        for k in ("dob", "doj", "dor"):
            if not _check_date(v.get(k, "")):
                return f"{k.upper()} must be in YYYY-MM-DD format."
            v[k] = v.get(k) or None
        if v.get("pan"):
            v["pan"] = v["pan"].upper()
            if not valid_pan(v["pan"]):
                if not ask(self, "The PAN format looks invalid. Save anyway? (TDS will be computed at the higher "
                                 "rate applicable when PAN is not available.)"):
                    return "cancelled"
        if v.get("ifsc") and not valid_ifsc(v["ifsc"].upper()):
            return "IFSC format is invalid (expected AAAA0XXXXXX)."
        if v.get("doj") and v.get("dor") and v["dor"] < v["doj"]:
            return "Date of resignation cannot be before the date of joining."
        return None

    @guarded
    def add(self):
        if self.ctx.company_id is None:
            warn(self, "Select or create a company first.")
            return
        self.ctx.session.require("edit")
        v = form(self, "Add employee", EMP_SPEC, {"status": "Active", "employment_type": "Payroll",
                                                  "residential_status": "Resident"})
        if not v:
            return
        msg = self._clean(v)
        if msg:
            if msg != "cancelled":
                warn(self, msg)
            return
        dup = self.repo.employees_with_pan(v.get("pan", ""))
        if dup and not ask(self, f"This PAN is already recorded for {len(dup)} other employee record(s). "
                                 "Continue?"):
            return
        self.repo.save_employee(self.ctx.company_id, v, reason="Added in employee master")
        self.refresh()

    @guarded
    def edit(self):
        row = self.model.selected_row(self.table)
        if not row:
            return
        self.ctx.session.require("edit")
        full = self.repo.get_employee(row["id"], reveal=self.ctx.session.can("view_sensitive"))
        if not self.ctx.session.can("view_sensitive"):
            full.pop("pan", None)
            full.pop("bank_account", None)
        v = form(self, f"Edit {row['emp_code']}", EMP_SPEC, full,
                 note="Changes are recorded in the audit trail with the old and new values.")
        if not v:
            return
        msg = self._clean(v)
        if msg:
            if msg != "cancelled":
                warn(self, msg)
            return
        if not self.ctx.session.can("view_sensitive"):
            if not v.get("pan"):
                v.pop("pan", None)
            if not v.get("bank_account"):
                v.pop("bank_account", None)
        r = get_reason(self, "Reason for change", "Why is this employee record being changed?")
        if not r:
            return
        v["id"] = row["id"]
        self.repo.save_employee(self.ctx.company_id, v, reason=r["reason"])
        self.refresh()

    @guarded
    def deactivate(self):
        row = self.model.selected_row(self.table)
        if not row:
            return
        self.ctx.session.require("edit")
        r = get_reason(self, "Change employee status", f"Change the status of {row['emp_code']}.",
                       [("status", "New status (Resigned / Inactive / Active)", "Resigned"),
                        ("dor", "Date of resignation (YYYY-MM-DD)", row.get("dor") or "")])
        if not r:
            return
        if r["status"] not in ("Resigned", "Inactive", "Active") or not _check_date(r["dor"]):
            warn(self, "Status must be Resigned, Inactive or Active, and the date YYYY-MM-DD.")
            return
        self.repo.deactivate_employee(row["id"], r["status"], r["dor"] or None, r["reason"])
        self.refresh()

    @guarded
    def delete(self):
        row = self.model.selected_row(self.table)
        if not row:
            warn(self, "Select the employee to delete.")
            return
        self.ctx.session.require("edit")
        months = self.repo.db.scalar("SELECT COUNT(*) FROM monthly_salary WHERE employee_id=?", (row["id"],))
        if not ask(self, f"Delete {row['emp_code']} - {row['name']} permanently?\n\nThis also deletes the "
                         f"employee's {months} salary month(s), TDS, salary structures and declarations. "
                         "It cannot be undone.\n\nTo keep the history of someone who has left, use "
                         "'Resign / deactivate' instead.", "Delete employee"):
            return
        self.repo.delete_employee(row["id"])
        self.refresh()
        self.ctx.status(f"{row['emp_code']} deleted.")

    @guarded
    def revise(self):
        row = self.model.selected_row(self.table)
        if not row:
            warn(self, "Select an employee first.")
            return
        self.ctx.session.require("edit")
        today = date.today()
        cur = self.repo.structure_as_of(row["id"], f"{today.year:04d}-{today.month:02d}") or {}
        vals = {k: cur.get(k, "0") for k in STRUCTURE_KEYS}
        vals["effective_from"] = f"{today.year:04d}-{today.month:02d}"
        v = form(self, f"Salary structure - {row['emp_code']}", STRUCT_SPEC, vals,
                 note="A revision creates a new structure from the effective month; earlier months are not changed."
                      " Fixed gross is the sum of the components.")
        if not v:
            return
        try:
            y, mth = v["effective_from"].split("-")
            assert len(y) == 4 and 1 <= int(mth) <= 12
        except Exception:  # noqa: BLE001
            warn(self, "Effective month must be YYYY-MM.")
            return
        try:
            amounts = {k: D(v.get(k) or 0) for k in STRUCTURE_KEYS if k != "fixed_gross"}
        except Exception:  # noqa: BLE001
            warn(self, "Amounts must be numbers.")
            return
        if any(a < 0 for a in amounts.values()):
            warn(self, "Amounts cannot be negative.")
            return
        amounts["fixed_gross"] = sum(amounts[k] for k in ("basic", "hra", "supplementary", "conveyance", "medical",
                                                         "other_allowance"))
        r = get_reason(self, "Reason for revision", "Reason for the salary structure revision (e.g. annual increment).")
        if not r:
            return
        self.repo.save_structure(row["id"], v["effective_from"], amounts, reason=r["reason"])
        self.refresh()
        info(self, f"Structure saved from {v['effective_from']}. Fixed gross {inr(amounts['fixed_gross'])}. "
                   "Draft payroll months already prepared are not changed automatically - use 'Refill from master'"
                   " on the Monthly Salary page if required.")
