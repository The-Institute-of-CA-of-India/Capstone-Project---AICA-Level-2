"""Monthly salary grid (client entry / CA review) and the Excel import wizard with column mapping."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QLabel, QSplitter, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView, QRadioButton,
                               QButtonGroup, QHBoxLayout, QGroupBox, QPlainTextEdit, QSpinBox)

from core import column_mapping as cm
from core.fy import MONTH_NAMES, fy_label
from core.money import D, inr
from core.payroll_engine import ProrationPolicy
from database.models import (ADDITIONAL_FIELDS, ATTENDANCE_FIELDS, DEDUCTION_FIELDS, EARNED_FIELDS, FIXED_FIELDS,
                             MONTHLY_KEYS, RUN_STATUS_LABELS, TDS_FIELDS, TOTAL_FIELDS)
from import_export import excel_import as xi
from services import import_service, payroll_service as ps, review_service
from ui_common.widgets import (Column, CompanyPicker, DictTableModel, Page, PeriodPicker, TextDialog, ask, banner,
                               button, error, form, get_reason, guarded, hbox, info, make_table, search_box, warn)

EDITABLE_STATUSES_CLIENT = ("draft", "validated", "reopened")
EDITABLE_STATUSES_CA = ("imported", "under_review", "reopened", "draft")


def grid_columns(editable: bool, ca: bool, simple: bool = False) -> list[Column]:
    cols = _grid_columns(editable, ca)
    if simple:      # reasons are not asked in simple mode
        cols = [c for c in cols if c.key not in ("override_reason", "adjustment_reason")]
    return cols


def _grid_columns(editable: bool, ca: bool) -> list[Column]:
    cols = [Column("emp_code", "Emp. Code", width=80), Column("name", "Name", width=170)]
    for group in (ATTENDANCE_FIELDS, FIXED_FIELDS, EARNED_FIELDS, ADDITIONAL_FIELDS, DEDUCTION_FIELDS, TDS_FIELDS,
                  TOTAL_FIELDS):
        for f in group:
            cols.append(Column(f.key, f.label, "money" if f.money else "number",
                               editable=editable and f.editable, width=max(95, len(f.label) * 8 + 22),
                               tooltip=f.tooltip))
    if ca:
        cols += [Column("regime", "Regime", width=65), Column("annual_tax", "Annual tax", "money"),
                 Column("system_tds", "System TDS", "money", tooltip="TDS computed by the engine (normal + incentive)"),
                 Column("override_reason", "Override reason", width=180), Column("flags", "TDS flags", width=320)]
    cols.append(Column("adjustment_reason", "Adjustment reason", width=180))
    return cols


class PayrollPage(Page):
    title = "Monthly Salary"
    hint = ("Prepare the month from the employee master, enter attendance, incentives and deductions, validate, "
            "then submit to the CA. Yellow cells are editable. TDS is computed only by the CA application.")

    def __init__(self, ctx, parent=None):
        if ctx.is_ca:
            self.title = "Payroll Review & TDS"
            self.hint = ("Review the client's payroll, compute TDS with the approved tax configuration, check "
                         "anomalies, override TDS with a reason where required, then approve and lock. Approved "
                         "versions are never overwritten - reopening creates a new version.")
        super().__init__(ctx, parent)
        self.run_id: int | None = None
        self.run: dict | None = None
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.period = PeriodPicker()
        self.period.changed.connect(self.load_versions)
        self.versions = QComboBox()
        self.versions.setMinimumWidth(240)
        self.versions.currentIndexChanged.connect(self.load_run)
        self.version_label = QLabel("Version")
        self.root.addLayout(hbox(QLabel("Company"), self.picker, self.period, self.version_label, self.versions))
        self.status = banner("")
        self.root.addWidget(self.status)
        self.simple = ctx.simple
        template_row = None
        if self.simple:
            # simple mode: the latest version is always shown; no reasons, no locking
            self.versions.setVisible(False)
            self.version_label.setVisible(False)
            template_row = hbox(QLabel("Excel:"),
                                button("Download Excel template...", self.download_template,
                                       tip="An Excel file for this month with your employees already filled in"),
                                button("Import filled template...", self.import_template, "Primary",
                                       tip="Reads the filled template - no column mapping needed"))
        if self.simple and ctx.is_ca:
            self.hint = ("Choose the month. Click Compute TDS, check the figures (edit any cell - TDS is "
                         "recalculated automatically), then click Finalise. A finalised month can still be edited; "
                         "it then needs Finalise again.")
            actions = [button("Start month", self.prepare,
                              tip="Create this month from the employee master (if the client file has not come)"),
                       button("Compute TDS", self.compute_tds, "Primary"), button("Edit TDS", self.override),
                       button("Finalise", self.finalise, "Primary"),
                       button("Add employees from master", self.refill),
                       button("Delete row", self.remove_employee), button("Delete month", self.delete_month, "Danger")]
        elif self.simple:
            self.hint = ("Choose the month and click Prepare / open month, or fill the Excel template. Edit any cell "
                         "directly; rows and months can be deleted. When ready, send it from 'Submit Payroll to CA'.")
            actions = [button("Prepare / open month", self.prepare, "Primary"),
                       button("Add employees from master", self.refill,
                              tip="Add employees from the master who are not yet in this month"),
                       button("Delete row", self.remove_employee), button("Delete month", self.delete_month, "Danger"),
                       button("Check for errors", self.validate)]
        elif ctx.is_ca:
            actions = [button("Compute TDS", self.compute_tds, "Primary"), button("Anomaly check", self.anomalies),
                       button("Review summary", self.review), button("Override TDS", self.override),
                       button("Clear override", self.clear_override), button("Validate", self.validate),
                       button("Approve && lock", self.approve, "Primary"), button("Reopen", self.reopen, "Danger"),
                       button("New working version", self.prepare,
                              tip="Create a CA working version for this month from the employee master")]
        else:
            actions = [button("Prepare / open month", self.prepare, "Primary"),
                       button("Refill from master", self.refill,
                              tip="Add employees from the master who are not yet in this month"),
                       button("Remove employee", self.remove_employee), button("Recompute", self.recompute),
                       button("Validate", self.validate, "Primary")]
        self.table_model = DictTableModel(grid_columns(False, ctx.is_ca, ctx.simple))
        self.table_model.edited.connect(self.cell_edited)
        self.table = make_table(self.table_model)
        self.root.addLayout(hbox(*actions, None, search_box(self.table, "Filter employees..."), stretch_end=False))
        if template_row is not None:
            self.root.addLayout(template_row)
        if self.simple:
            self.hint_label_text(self.hint)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        self.tabs = QTabWidget()
        self.issue_model = DictTableModel([Column("level", "Level", width=80), Column("emp_code", "Employee", width=90),
                                           Column("field", "Field", width=140), Column("message", "Message", width=700)])
        self.issue_table = make_table(self.issue_model)
        self.tabs.addTab(self.issue_table, "Validation")
        if ctx.is_ca:
            self.anom_model = DictTableModel([Column("severity", "Severity", width=80),
                                              Column("method", "Method", width=90), Column("kind", "Type", width=140),
                                              Column("score", "Score", "number", width=70),
                                              Column("explanation", "Explanation", width=760),
                                              Column("status", "Status", width=80)])
            self.anom_table = make_table(self.anom_model)
            self.tabs.addTab(self.anom_table, "Anomalies")
        self.totals = QLabel()
        self.totals.setWordWrap(True)
        tw = QWidget()
        tl = QVBoxLayout(tw)
        tl.addWidget(self.totals)
        tl.addStretch(1)
        self.tabs.addTab(tw, "Totals")
        split.addWidget(self.tabs)
        split.setSizes([520, 180])
        self.root.addWidget(split, 1)
        ctx.listeners.append(self.refresh)

    # ----------------------------------------------------------- loading
    def refresh(self):
        self.picker.reload()
        self.load_versions()

    def open_run(self, run_id: int) -> None:
        """Navigate to a particular run (used by other pages)."""
        run = self.repo.get_run(run_id)
        if run["company_id"] != self.ctx.company_id:
            self.ctx.set_company(run["company_id"])
        self.period.set(run["fy"], run["month_index"])
        i = self.versions.findData(run_id)
        if i >= 0:
            self.versions.setCurrentIndex(i)

    def load_versions(self):
        cid = self.ctx.company_id
        self.versions.blockSignals(True)
        self.versions.clear()
        if cid is not None:
            runs = [r for r in self.repo.list_runs(cid, self.period.start_year)
                    if r["month_index"] == self.period.month_index]
            for r in runs:
                self.versions.addItem(f"V{r['version']:02d} - {RUN_STATUS_LABELS.get(r['status'], r['status'])}",
                                      r["id"])
        self.versions.blockSignals(False)
        self.load_run()

    def load_run(self):
        self.run_id = self.versions.currentData()
        self.run = self.repo.get_run(self.run_id) if self.run_id else None
        ca = self.ctx.is_ca
        if self.simple:
            editable = bool(self.run and self.ctx.session.can("edit"))
        else:
            editable = bool(self.run and not self.run["locked"] and self.ctx.session.can("edit") and
                            self.run["status"] in (EDITABLE_STATUSES_CA if ca else EDITABLE_STATUSES_CLIENT))
        self.table_model.columns = grid_columns(editable, ca, self.simple)
        if not self.run:
            self.table_model.set_rows([])
            self.issue_model.set_rows([])
            if ca:
                self.anom_model.set_rows([])
            self.status.setText("No payroll for this month yet. " + (
                "Import the client's .payroll package from <b>Import Client Payroll</b>, or create a working "
                "version." if ca else "Click <b>Prepare / open month</b> to create it from the employee master."))
            self.totals.setText("")
            return
        rows = self.repo.run_rows(self.run_id)
        if ca:
            tds = self.repo.monthly_tds(self.run_id)
            for r in rows:
                t = tds.get(r["employee_id"])
                if t:
                    r["regime"] = t["regime"]
                    r["annual_tax"] = D(t["annual_tax"])
                    r["system_tds"] = D(t["system_normal"]) + D(t["system_incentive"])
                    r["override_reason"] = t["override_reason"]
                    r["flags"] = "; ".join(json.loads(t["flags_json"] or "[]"))
            self.anom_model.set_rows(self.repo.anomalies(self.run_id))
        self.table_model.set_rows(rows)
        for i, r in enumerate(rows):
            if r.get("override_reason"):
                self.table_model.row_colors[i] = "#fdebd0"
            elif r.get("emp_status") in ("Resigned", "Inactive"):
                self.table_model.row_colors[i] = "#f2f3f4"
        for i, c in enumerate(self.table_model.columns):
            self.table.setColumnWidth(i, c.width or 110)
        run = self.run
        lock = " &#128274; locked" if run["locked"] else ""
        extra = ""
        if run.get("calc_version"):
            extra = f" | calculation version <code>{run['calc_version']}</code>"
        if run.get("approved_by"):
            extra += f" | approved by {run['approved_by']} on {run['approved_at']}"
        self.status.setText(f"<b>{MONTH_NAMES[run['month_index'] - 1]} {fy_label(run['fy'])}</b> - version "
                            f"{run['version']} - <b>{RUN_STATUS_LABELS.get(run['status'], run['status'])}</b>{lock}"
                            f"{extra}" + (f"<br>{run['notes']}" if run.get("notes") else ""))
        self.show_totals()
        self.issue_model.set_rows([])

    def show_totals(self):
        t = self.repo.run_totals(self.run_id)
        tds = D(t.get("tds_normal")) + D(t.get("tds_incentive"))
        self.totals.setText(
            f"Employees: <b>{t.get('employees', 0)}</b> &nbsp; Earned gross: <b>{inr(D(t.get('earned_gross')))}</b>"
            f" &nbsp; Incentives: <b>{inr(D(t.get('incentives')))}</b> &nbsp; TDS: <b>{inr(tds)}</b>"
            f" (normal {inr(D(t.get('tds_normal')))}, incentive {inr(D(t.get('tds_incentive')))}) &nbsp; "
            f"Total deductions: <b>{inr(D(t.get('total_deductions')))}</b> &nbsp; Net pay: "
            f"<b>{inr(D(t.get('net_pay')))}</b>")

    # ----------------------------------------------------------- editing
    def _ensure_editable(self) -> bool:
        """Simple mode: a finalised / sent / received month is made editable again in place.
        Returns True if the month was unlocked (so the screen should be reloaded)."""
        if not (self.simple and self.run_id):
            return False
        if self.repo.unlock_run(self.run_id):
            self.run = self.repo.get_run(self.run_id)
            self.ctx.status("This month was finalised / sent - it is a draft again. Finalise or send it again "
                            "when ready.")
            return True
        return False

    def _auto_tds(self) -> None:
        """Simple mode (CA): recompute TDS after a change so the figures shown are always current."""
        if not (self.simple and self.ctx.is_ca and self.run_id):
            return
        try:
            ps.compute_run_tds(self.repo, self.ctx.registry, self.run_id)
        except Exception as exc:  # noqa: BLE001 - shown in the status bar; Compute TDS shows the details
            self.ctx.status(f"TDS not recalculated: {exc}")

    def cell_edited(self, row_index: int, key: str, value):
        row = self.table_model.rows[row_index]
        try:
            unlocked = self._ensure_editable()
            reason = None
            if self.ctx.is_ca or (self.run and self.run["status"] == "reopened"):
                r = get_reason(self, "Adjustment reason",
                               f"Reason for changing {key.replace('_', ' ')} of {row['emp_code']} to {value}:")
                if not r:
                    self.load_run()
                    return
                reason = r["reason"]
            if key == "paid_days" and (D(value) < 0 or D(value) > int(row["month_days"])):
                warn(self, f"Paid days must be between 0 and {row['month_days']}.")
                self.load_run()
                return
            if key not in ("paid_days", "lwp_days", "holiday_days") and D(value) < 0:
                warn(self, "Amounts cannot be negative.")
                self.load_run()
                return
            self.repo.upsert_monthly(self.run_id, row["employee_id"], {key: value}, adjustment_reason=reason)
            policy = ProrationPolicy.from_dict(ps.company_settings(self.repo, self.run["company_id"])
                                               ["proration_policy"])
            fresh = next(r for r in self.repo.run_rows(self.run_id) if r["employee_id"] == row["employee_id"])
            new = ps.recompute_row({k: fresh[k] for k in MONTHLY_KEYS}, policy)
            self.repo.upsert_monthly(self.run_id, row["employee_id"], {k: new[k] for k in MONTHLY_KEYS}, log=False)
            for k in MONTHLY_KEYS:
                row[k] = new[k]
            if reason:
                row["adjustment_reason"] = reason
            self.table_model.dataChanged.emit(self.table_model.index(row_index, 0),
                                              self.table_model.index(row_index, len(self.table_model.columns) - 1))
            if self.run["status"] == "validated":
                self.repo.set_run_status(self.run_id, "draft", reason="Edited after validation")
                self.run = self.repo.get_run(self.run_id)
            self.show_totals()
            if new.get("_warnings"):
                self.ctx.status("; ".join(new["_warnings"]))
            if self.simple and self.ctx.is_ca:
                self._auto_tds()
                unlocked = True
            if unlocked:
                self._reload_keep_row(row_index)
        except Exception as exc:  # noqa: BLE001
            error(self, str(exc))
            self.load_run()

    def _reload_keep_row(self, row_index: int) -> None:
        self.load_versions()
        if 0 <= row_index < self.table_model.rowCount():
            self.table.selectRow(row_index)

    # ----------------------------------------------------------- client actions
    @guarded
    def prepare(self):
        if self.ctx.company_id is None:
            warn(self, "Select a company first.")
            return
        self.ctx.session.require("edit")
        sy, mi = self.period.start_year, self.period.month_index
        if self.simple:
            existing = self.repo.latest_run(self.ctx.company_id, sy, mi)
            if existing:                     # simple mode: one month = one sheet; just open it
                self.load_versions()
                self.open_run(existing["id"])
                return
            if self.ctx.is_ca and not ask(self, "Start this month from the employee master? (Normally it comes "
                                                "from the client's file or the Excel template.)"):
                return
        elif self.ctx.is_ca and not ask(self, "Create a CA working version for this month from the employee master? "
                                              "(Normally the month is imported from the client's package.)"):
            return
        run_id = ps.prepare_run(self.repo, self.ctx.company_id, sy, mi)
        self.load_versions()
        self.open_run(run_id)

    @guarded
    def refill(self):
        if not self.run_id:
            warn(self, "Open the month first.")
            return
        self._ensure_editable()
        added = ps.populate_from_master(self.repo, self.run_id)
        self._auto_tds()
        self.load_versions()
        info(self, f"{added} employee(s) added from the master.")

    @guarded
    def remove_employee(self):
        row = self.table_model.selected_row(self.table)
        if not row or not self.run_id:
            warn(self, "Select the employee row to delete.")
            return
        if ask(self, f"Remove {row['emp_code']} from this month's payroll?"):
            self._ensure_editable()
            self.repo.delete_monthly(self.run_id, row["employee_id"])
            self._auto_tds()
            self.load_versions()

    @guarded
    def delete_month(self):
        cid = self.ctx.company_id
        if cid is None or not self.run_id:
            warn(self, "There is nothing to delete for this month.")
            return
        sy, mi = self.period.start_year, self.period.month_index
        runs = [r for r in self.repo.list_runs(cid, sy) if r["month_index"] == mi]
        t = self.repo.run_totals(self.run_id)
        if not ask(self, f"Delete {MONTH_NAMES[mi - 1]} {fy_label(sy)} completely?\n\n{t.get('employees', 0)} "
                         f"employee row(s), net pay {inr(D(t.get('net_pay')))}"
                         + (f", and {len(runs) - 1} earlier version(s)" if len(runs) > 1 else "") +
                         ".\n\nEmployees stay in the employee master. This cannot be undone.", "Delete month"):
            return
        for r in runs:
            self.repo.delete_run(r["id"])
        self.load_versions()
        self.ctx.status(f"{MONTH_NAMES[mi - 1]} {fy_label(sy)} deleted.")

    @guarded
    def finalise(self):
        """Simple mode (CA): compute TDS and approve in one step."""
        if not self.run_id:
            warn(self, "Open the month first.")
            return
        self.ctx.session.require("approve")
        if self.run["status"] == "approved":
            info(self, "This month is already finalised. Send it to the client from 'Import Client Payroll' "
                       "(Export approved package).")
            return
        self._ensure_editable()
        out = ps.compute_run_tds(self.repo, self.ctx.registry, self.run_id)
        if out.errors:
            warn(self, "TDS could not be computed for:\n" +
                 "\n".join(f"- {k}: {v}" for k, v in list(out.errors.items())[:15]))
            self.load_versions()
            return
        ps.approve_run(self.repo, self.ctx.registry, self.run_id)
        self.load_versions()
        t = self.repo.run_totals(self.run_id)
        info(self, f"Finalised. TDS {inr(D(t.get('tds_normal')) + D(t.get('tds_incentive')))}, net pay "
                   f"{inr(D(t.get('net_pay')))}.\n\nSend it to the client from 'Import Client Payroll' "
                   "(Export approved package), or make reports and the bank file from 'Reports'.")

    @guarded
    def download_template(self):
        cid = self.ctx.company_id
        if cid is None:
            warn(self, "Select a company first.")
            return
        from import_export import salary_template as st
        sy, mi = self.period.start_year, self.period.month_index
        comp = self.repo.get_company(cid)
        default = self.ctx.exports_dir / f"{comp['code']}_{st.sheet_name(sy, mi).replace(' ', '_')}_SalaryTemplate.xlsx"
        default.parent.mkdir(parents=True, exist_ok=True)
        fn, _ = QFileDialog.getSaveFileName(self, "Save Excel template", str(default), "Excel (*.xlsx)")
        if not fn:
            return
        path = st.write_template(self.repo, cid, sy, mi, Path(fn))
        from ui_common.pages_admin import open_folder
        if ask(self, f"Template saved:\n{path}\n\nFill it in Excel, save it, then click 'Import filled template'."
                     "\n\nOpen the folder now?", "Excel template"):
            open_folder(path.parent)

    @guarded
    def import_template(self):
        cid = self.ctx.company_id
        if cid is None:
            warn(self, "Select a company first.")
            return
        self.ctx.session.require("edit")
        fn, _ = QFileDialog.getOpenFileName(self, "Choose the filled template", str(self.ctx.exports_dir),
                                            "Excel (*.xlsx)")
        if not fn:
            return
        res = import_service.import_template(self.repo, cid, Path(fn), unlock=self.simple)
        self.period.set(res.start_year, res.month_index)
        self.load_versions()
        self.open_run(res.run_id)
        self._auto_tds()
        self.load_versions()
        msg = (f"Imported {res.rows} employee row(s) for {MONTH_NAMES[res.month_index - 1]} "
               f"{fy_label(res.start_year)}: {res.employees_created} new employee(s), {res.employees_updated} "
               f"updated.")
        if res.warnings:
            msg += "\n\nPlease check:\n" + "\n".join(f"- {w}" for w in res.warnings[:30])
        TextDialog(self, "Template imported", msg).exec()

    @guarded
    def recompute(self):
        if self.run_id:
            ps.recompute_run(self.repo, self.run_id)
            self.load_run()

    @guarded
    def validate(self):
        if not self.run_id:
            return
        issues = ps.validate_run(self.repo, self.run_id)
        self.issue_model.set_rows([i.__dict__ for i in issues])
        for i, iss in enumerate(issues):
            if iss.level == "error":
                self.issue_model.row_colors[i] = "#fadbd8"
            elif iss.level == "warning":
                self.issue_model.row_colors[i] = "#fdf2e3"
        self.tabs.setCurrentIndex(0)
        errors = sum(1 for i in issues if i.level == "error")
        warnings = sum(1 for i in issues if i.level == "warning")
        if not self.ctx.is_ca and self.run["status"] in ("draft", "validated") and errors == 0:
            self.repo.set_run_status(self.run_id, "validated")
            self.run = self.repo.get_run(self.run_id)
        self.ctx.status(f"Validation: {errors} error(s), {warnings} warning(s), "
                        f"{len(issues) - errors - warnings} information item(s).")
        if errors:
            warn(self, f"{errors} error(s) must be corrected before the payroll can be submitted / approved.")

    # ----------------------------------------------------------- CA actions
    @guarded
    def compute_tds(self):
        if not self.run_id:
            return
        self.ctx.session.require("compute")
        self._ensure_editable()
        out = ps.compute_run_tds(self.repo, self.ctx.registry, self.run_id)
        self.load_versions()
        self.open_run(self.run_id)
        msg = f"TDS computed for {len(out.results)} employee(s) using {out.calc_version}."
        if out.errors:
            msg += "\n\nNot computed:\n" + "\n".join(f"- {k}: {v}" for k, v in list(out.errors.items())[:15])
        info(self, msg)

    @guarded
    def anomalies(self):
        if not self.run_id:
            return
        res = review_service.run_anomalies(self.repo, self.run_id)
        self.anom_model.set_rows(self.repo.anomalies(self.run_id))
        self.tabs.setCurrentIndex(1)
        note = ("Isolation Forest model trained on " f"{res['training_rows']} historical employee-months."
                if res["model_used"] else
                f"Only {res['training_rows']} historical employee-months available - statistical model not used; "
                "rule-based checks only.")
        self.ctx.status(f"{len(res['items'])} item(s) flagged. {note}")

    @guarded
    def review(self):
        if not self.run_id:
            return
        r = review_service.build_review(self.repo, self.ctx.registry, self.run_id)
        alerts = "\n".join(f"{code}: " + "; ".join(f"[{sev}] {text}" for sev, text in a)
                           for code, a in r["alerts"].items()) or "None"
        text = (r["summary"] + "\n\nTAX PLANNING ALERTS (rule-based)\n" + alerts +
                "\n\nThis summary is generated from fixed templates over computed facts. No payroll data is sent to "
                "any external AI service.")
        TextDialog(self, "Payroll review summary", text).exec()

    @guarded
    def override(self):
        row = self.table_model.selected_row(self.table)
        if not row or not self.run_id:
            warn(self, "Select an employee row first.")
            return
        self.ctx.session.require("override")
        t = self.repo.monthly_tds(self.run_id).get(row["employee_id"])
        if not t:
            warn(self, "Compute TDS before overriding it.")
            return
        r = get_reason(self, f"Override TDS - {row['emp_code']}",
                       f"System TDS: normal {inr(D(t['system_normal']))}, on incentives "
                       f"{inr(D(t['system_incentive']))}. The system figures are preserved for audit.",
                       [("normal", "Final TDS (normal salary)", str(D(t["final_normal"]))),
                        ("incentive", "Final TDS on incentives", str(D(t["final_incentive"])))])
        if not r:
            return
        self._ensure_editable()
        self.repo.override_tds(self.run_id, row["employee_id"], D(r["normal"]), D(r["incentive"]), r["reason"])
        ps.compute_run_tds(self.repo, self.ctx.registry, self.run_id)
        self.load_versions()

    @guarded
    def clear_override(self):
        row = self.table_model.selected_row(self.table)
        if not row or not self.run_id:
            return
        r = get_reason(self, "Clear override", f"Restore the system TDS for {row['emp_code']}?")
        if r:
            self.repo.clear_override(self.run_id, row["employee_id"], r["reason"])
            ps.compute_run_tds(self.repo, self.ctx.registry, self.run_id)
            self.load_run()

    @guarded
    def approve(self):
        if not self.run_id:
            return
        self.ctx.session.require("approve")
        t = self.repo.run_totals(self.run_id)
        if not ask(self, f"Approve and lock version {self.run['version']}?\n\nEmployees {t.get('employees')}, "
                         f"gross {inr(D(t.get('earned_gross')))}, TDS "
                         f"{inr(D(t.get('tds_normal')) + D(t.get('tds_incentive')))}, net "
                         f"{inr(D(t.get('net_pay')))}.\n\nAn approved version cannot be edited; it can only be "
                         f"reopened as a new version with a reason."):
            return
        ps.approve_run(self.repo, self.ctx.registry, self.run_id)
        self.load_versions()
        info(self, "Payroll approved and locked. Export the approved package from 'Import Client Payroll'.")

    @guarded
    def reopen(self):
        if not self.run_id:
            return
        self.ctx.session.require("reopen")
        r = get_reason(self, "Reopen approved payroll",
                       "A new working version will be created; the approved version stays unchanged.")
        if not r:
            return
        new_id = self.repo.reopen_run(self.run_id, r["reason"])
        self.load_versions()
        self.open_run(new_id)


# ====================================================================== Excel import
class MappingDialog(QDialog):
    """Shows the suggested mapping of every source column with confidence and reason; the user confirms."""

    def __init__(self, parent, table: xi.Table, remembered: dict):
        super().__init__(parent)
        self.setWindowTitle(f"Column mapping - sheet '{table.sheet}' (header row {table.header_row})")
        self.resize(1050, 680)
        self.table = table
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Suggestions come from a local synonym dictionary and text similarity (no external AI). "
                             "Low-confidence columns are highlighted - please check every mapping before importing."))
        self.grid = QTableWidget(len(table.headers), 5)
        self.grid.setHorizontalHeaderLabels(["Source column", "Group", "Map to", "Confidence", "Reason / sample"])
        self.grid.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.grid.setColumnWidth(0, 200)
        self.grid.setColumnWidth(1, 120)
        self.grid.setColumnWidth(2, 240)
        targets = [("", "(not mapped)")] + sorted(((k, v) for k, v in cm.TARGET_LABELS.items()),
                                                  key=lambda kv: kv[1])
        suggestions = cm.suggest_all(table.headers, remembered, table.groups)
        sample = table.rows[0] if table.rows else {}
        self.combos = []
        for i, (h, s) in enumerate(zip(table.headers, suggestions)):
            self.grid.setItem(i, 0, QTableWidgetItem(h))
            self.grid.setItem(i, 1, QTableWidgetItem(table.groups[i] if i < len(table.groups) else ""))
            c = QComboBox()
            for key, label in targets:
                c.addItem(label, key)
            c.setCurrentIndex(max(0, c.findData(s.target or "")))
            self.grid.setCellWidget(i, 2, c)
            self.combos.append(c)
            conf = QTableWidgetItem(f"{s.confidence:.0%}")
            self.grid.setItem(i, 3, conf)
            v = sample.get(i)
            self.grid.setItem(i, 4, QTableWidgetItem(f"{s.reason}" + (f"  | sample: {v}" if v not in (None, "") and
                                                                      cm.suggest(h).target not in ("pan", "bank_account")
                                                                      else "")))
            if s.confidence < 0.85 or not s.target:
                for col in (0, 3, 4):
                    self.grid.item(i, col).setBackground(Qt.yellow)
        lay.addWidget(self.grid, 1)
        if table.warnings:
            lay.addWidget(banner("<br>".join(table.warnings), warn_style=True))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Confirm mapping")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        m = self.mapping()
        if "emp_code" not in m.values():
            warn(self, "The Employee Code column must be mapped.")
            return
        used = {}
        for col, t in m.items():
            if t in used and t not in cm.SUMMABLE | cm.DERIVED_OR_IGNORED:
                warn(self, f"'{cm.TARGET_LABELS.get(t, t)}' is mapped to more than one column "
                           f"('{self.table.headers[used[t]]}' and '{self.table.headers[col]}').")
                return
            used[t] = col
        self.accept()

    def mapping(self) -> dict[int, str]:
        return {i: c.currentData() for i, c in enumerate(self.combos) if c.currentData()}

    def by_header(self) -> dict[str, str]:
        groups = self.table.groups
        return {cm.memory_key(self.table.headers[i], groups[i] if i < len(groups) else ""): t
                for i, t in self.mapping().items() if self.table.headers[i]}


class ExcelImportPage(Page):
    title = "Import from Excel"
    hint = ("Import an employee master or a monthly salary sheet from .xlsx, .xls or .csv. Columns are matched "
            "automatically and must be confirmed. Imported data is validated before use; the source file is not "
            "modified.")

    MODES = [("monthly", "Monthly salary sheet (current month)"),
             ("historical", "Historical month (already paid - used as TDS history)"),
             ("employees", "Employee master only"),
             ("workings", "CA 'Workings' sheet - month-wise salary / TDS history (April onwards)")]

    def __init__(self, ctx, parent=None):
        if ctx.is_ca:
            self.title = "Historical Register"
            self.hint = ("Import the client's earlier months (salary sheets or the CA working sheet) so the annual "
                         "projection uses actual history. Columns are matched automatically and must be confirmed.")
        super().__init__(ctx, parent)
        self.path: Path | None = None
        self.sheets: list = []
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.file_label = QLabel("No file selected")
        self.root.addLayout(hbox(QLabel("Company"), self.picker, button("Choose file...", self.choose, "Primary"),
                                 self.file_label))
        self.sheet = QComboBox()
        self.sheet.setMinimumWidth(220)
        self.sheet.currentIndexChanged.connect(self.sheet_changed)
        self.mode = QComboBox()
        for k, label in self.MODES:
            if k == "workings" and not ctx.is_ca:
                continue
            self.mode.addItem(label, k)
        if ctx.is_ca:
            self.mode.setCurrentIndex(1)
        self.period = PeriodPicker()
        self.upto = QSpinBox()
        self.upto.setRange(1, 12)
        self.upto.setValue(7)
        self.upto.setToolTip("For the Workings sheet: import months 1 (April) up to this month")
        self.root.addLayout(hbox(QLabel("Sheet"), self.sheet, QLabel("Import as"), self.mode))
        self.root.addLayout(hbox(self.period, QLabel("Workings: import up to FY month no."), self.upto,
                                 button("Map columns && import", self.do_import, "Primary")))
        self.preview_info = banner("Choose a file to begin.")
        self.root.addWidget(self.preview_info)
        self.preview = QTableWidget()
        self.root.addWidget(self.preview, 1)
        self.root.addLayout(hbox(QLabel("Import history"),
                                 button("Delete this import...", self.delete_import, "Danger",
                                        tip="Remove everything the selected import created")))
        self.hist_model = DictTableModel([Column("imported_at", "When", width=150), Column("file_name", "File", width=300),
                                          Column("file_type", "Type", width=140), Column("rows", "Rows", "number"),
                                          Column("result", "Result", width=200), Column("imported_by", "By")])
        self.hist = make_table(self.hist_model)
        self.hist.setMaximumHeight(170)
        self.root.addWidget(self.hist)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        self.hist_model.set_rows(self.repo.import_history(self.ctx.company_id) if self.ctx.company_id else [])

    @guarded
    def choose(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Choose payroll workbook", str(Path.home()),
                                            "Spreadsheets (*.xlsx *.xlsm *.xls *.csv)")
        if not fn:
            return
        self.path = Path(fn)
        self.sheets = xi.load_sheets(self.path)
        self.file_label.setText(self.path.name)
        self.sheet.blockSignals(True)
        self.sheet.clear()
        for s in self.sheets:
            self.sheet.addItem(s.name)
        self.sheet.blockSignals(False)
        self.sheet_changed()

    def _current_sheet(self):
        i = self.sheet.currentIndex()
        return self.sheets[i] if 0 <= i < len(self.sheets) else None

    def sheet_changed(self):
        sh = self._current_sheet()
        if not sh:
            return
        title = " ".join(str(v) for v in (sh.cells[0] if sh.cells else []) if v)
        det = xi.detect_month(sh.name, title)
        if det:
            self.period.set(*det)
        if "work" in sh.name.lower() and self.ctx.is_ca:
            self.mode.setCurrentIndex(self.mode.findData("workings"))
        table = xi.find_table(sh)
        rows = sh.cells[:40]
        width = max((len(r) for r in rows), default=0)
        self.preview.clear()
        self.preview.setRowCount(len(rows))
        self.preview.setColumnCount(width)
        sensitive_cols = set()
        if table:
            for i, h in enumerate(table.headers):
                if cm.suggest(h).target in ("pan", "bank_account"):
                    sensitive_cols.add(i)
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                if v is None:
                    continue
                text = str(v)
                if c in sensitive_cols and table and r >= table.header_row:
                    text = text[:2] + "*" * max(0, len(text) - 5) + text[-3:] if len(text) > 5 else "***"
                self.preview.setItem(r, c, QTableWidgetItem(text))
        self.preview_info.setText(
            (f"Header row detected at row {table.header_row}; {len(table.rows)} employee row(s). "
             + (" ".join(table.warnings)) if table else "No header row could be detected in this sheet.")
            + (f"<br>Month detected from the sheet: <b>{MONTH_NAMES[det[1] - 1]} {fy_label(det[0])}</b>"
               if det else "") + "<br>PAN and bank numbers are masked in this preview.")

    @guarded
    def do_import(self):
        sh = self._current_sheet()
        cid = self.ctx.company_id
        if not sh or cid is None:
            warn(self, "Choose a company and a file first.")
            return
        self.ctx.session.require("edit")
        mode = self.mode.currentData()
        if mode == "workings":
            if not ask(self, f"Import months 1 to {self.upto.value()} of the Workings sheet as historical (approved) "
                             f"months for {self.picker.currentText()}?"):
                return
            res = import_service.import_workings_history(self.repo, cid, sh, self.upto.value(), self.path)
            self._done(res)
            return
        table = xi.find_table(sh)
        if not table:
            warn(self, "No header row could be detected in this sheet.")
            return
        dlg = MappingDialog(self, table, self.repo.column_mappings(cid))
        if dlg.exec() != QDialog.Accepted:
            return
        self.repo.save_column_mapping(cid, dlg.by_header())
        mapping = dlg.mapping()
        sy, mi = self.period.start_year, self.period.month_index
        if mode == "employees":
            records, problems = xi.apply_mapping(table, mapping)
            res = import_service.import_employees(self.repo, cid, records, ps.ym(sy, mi),
                                                  reason=f"Employee import {self.path.name}",
                                                  source_file=self.path)
            res.warnings = problems + res.warnings
            self._done(res)
            return
        label = f"{MONTH_NAMES[mi - 1]} {fy_label(sy)}"
        existing = self.repo.latest_run(cid, sy, mi)
        warn_text = ""
        if existing and existing["status"] in ("approved", "historical") and mode == "historical":
            warn_text = "\n\nA historical / approved version already exists for this month; a new version is added."
        if not ask(self, f"Import {len(table.rows)} row(s) as {self.mode.currentText().lower()} for {label}?"
                         f"{warn_text}"):
            return
        keep_tds = mode == "historical"
        res = import_service.import_monthly(self.repo, cid, table, mapping, sy, mi, self.path,
                                            historical=(mode == "historical"), keep_tds=keep_tds)
        self._done(res)

    @guarded
    def delete_import(self):
        sel = self.hist_model.selected_row(self.hist)
        if not sel:
            warn(self, "Select an import in the Import history list first.")
            return
        self.ctx.session.require("edit")
        s = self.repo.import_undo_summary(sel["id"])
        parts = []
        for r in s["runs"]:
            parts.append(f"- {MONTH_NAMES[r['month_index'] - 1]} {fy_label(r['fy'])} (version {r['version']}, "
                         f"{r['status']}): the whole month")
        if s["row_count"]:
            parts.append(f"- {s['row_count']} salary row(s) it wrote into a month that already existed")
        if s["employees"]:
            parts.append(f"- {len(s['employees'])} employee(s) it created, with their salary structures")
        if not parts:
            parts.append("- nothing left: the data was already deleted. Only the history line is removed")
        note = ""
        if s["legacy"]:
            note += ("\n\nThis import was made before the app kept a list of what each import created. The list "
                     "above was worked out from the time of the import: please check it.")
        if s["employees_kept"]:
            note += (f"\n\n{s['employees_kept']} employee(s) created by this import are kept because they also "
                     "appear in other months.")
        if s["row"]["file_type"] in ("excel", "employee_master"):
            note += "\nEmployees that already existed before the import are not changed back."
        if not ask(self, f"Delete the import of {sel['file_name']} ({sel['imported_at'][:16].replace('T', ' ')})?"
                         "\n\nThis removes:\n" + "\n".join(parts) + note +
                         "\n\nThe deletion is recorded in the audit trail. It cannot be undone, but you can "
                         "import the file again."):
            return
        r = get_reason(self, "Delete import", "Why is this import being deleted?")
        if not r:
            return
        n = self.repo.delete_import(sel["id"], r["reason"])
        self.ctx.set_company(self.ctx.company_id)       # refreshes every page
        info(self, f"Import deleted: {n['months']} month(s), {n['rows']} row(s) and {n['employees']} "
                   "employee(s) removed. You can now import the corrected file.")

    def _done(self, res):
        self.refresh()
        msg = (f"Import complete: {res.rows} salary row(s); {res.employees_created} employee(s) created, "
               f"{res.employees_updated} updated.")
        if res.warnings:
            msg += "\n\nWarnings:\n" + "\n".join(f"- {w}" for w in res.warnings[:40])
            if len(res.warnings) > 40:
                msg += f"\n... and {len(res.warnings) - 40} more"
        TextDialog(self, "Import result", msg).exec()
