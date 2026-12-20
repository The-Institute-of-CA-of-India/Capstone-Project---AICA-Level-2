"""CA: tax configuration approval, employee tax declarations and the annual tax computation."""
from __future__ import annotations

import json
from dataclasses import fields as dc_fields
from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QScrollArea, QSplitter, QTextBrowser, QVBoxLayout, QWidget)

from core.fy import MONTH_NAMES, fy_label
from core.money import D, inr
from core.tds_engine import Declaration
from database.models import RUN_STATUS_LABELS
from reports import tax_computation
from services import payroll_service as ps
from ui_common.pages_admin import save_path
from ui_common.widgets import (Column, CompanyPicker, DictTableModel, Page, PeriodPicker, ask, banner, button, error,
                               get_reason, guarded, hbox, info, make_table, search_box, warn)


def _pct(v) -> str:
    return f"{D(v).normalize():f}%"


# ====================================================================== tax configuration
class TaxConfigPage(Page):
    title = "Tax Configuration"
    hint = ("Statutory parameters are held in year-wise configuration files - never hard-coded. A configuration "
            "must be reviewed and approved by the CA before TDS can be computed with it. Any edit to a file changes "
            "its fingerprint and requires fresh approval.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.model = DictTableModel([Column("year_code", "Year", width=100), Column("law", "Law", width=230),
                                     Column("salary_tds_section", "Salary TDS section", width=140),
                                     Column("config_version", "Version", width=70),
                                     Column("file", "File", width=150), Column("hash", "Fingerprint", width=110),
                                     Column("approval", "CA approval", width=220)])
        self.table = make_table(self.model)
        self.table.clicked.connect(lambda *_: self.show_detail())
        self.root.addLayout(hbox(button("Approve selected...", self.approve, "Primary"),
                                 button("Withdraw approval...", self.withdraw, "Danger"),
                                 button("Reload files", self.reload)))
        self.errors = banner("", warn_style=True)
        self.root.addWidget(self.errors)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        self.detail = QTextBrowser()
        split.addWidget(self.detail)
        split.setSizes([170, 520])
        self.root.addWidget(split, 1)

    def reload(self):
        self.ctx.registry.reload()
        self.refresh()

    def refresh(self):
        reg = self.ctx.registry
        rows = []
        for y in reg.available_years():
            cfg = reg.get(y)
            rec = reg.approval(cfg)
            appr = "NOT APPROVED - computation blocked"
            if rec:
                appr = f"{rec['status']} by {rec['approved_by']} on {rec['approved_at']}"
            rows.append({"year_code": cfg.year_code, "law": cfg.law, "salary_tds_section": cfg.salary_tds_section,
                         "config_version": cfg.config_version, "file": cfg.source_file, "hash": cfg.file_hash[:10],
                         "approval": appr, "_cfg": cfg})
        self.model.set_rows(rows)
        for i, r in enumerate(rows):
            self.model.row_colors[i] = "#e3f4f2" if r["approval"].startswith("approved") else "#fdf2e3"
        self.errors.setVisible(bool(reg.errors))
        self.errors.setText("Invalid configuration files (ignored):<br>" +
                            "<br>".join(f"{k}: {v}" for k, v in reg.errors.items()))
        if rows and not self.model.selected_row(self.table):
            self.table.selectRow(0)
        self.show_detail()

    def _selected(self):
        r = self.model.selected_row(self.table) or (self.model.rows[0] if self.model.rows else None)
        return r["_cfg"] if r else None

    def show_detail(self):
        cfg = self._selected()
        if not cfg:
            self.detail.setHtml("")
            return
        h = [f"<h3>{cfg.year_code} - {cfg.law}</h3>",
             f"<p>Effective {cfg.effective_date}; salary TDS section <b>{cfg.salary_tds_section}</b>; default regime "
             f"<b>{cfg.default_regime}</b>; health &amp; education cess {_pct(cfg.cess_rate)}; senior citizen age "
             f"{cfg.senior_age}, super senior {cfg.super_senior_age}; rounding of total income and tax to nearest "
             f"Rs {cfg.rounding.total_income_nearest}.</p>",
             f"<p>Without PAN: minimum rate {_pct(cfg.pan_missing.minimum_rate)} (applied: {cfg.pan_missing.apply}).</p>",
             f"<p><i>Config verification note:</i> {cfg.verification.verified_on} - {cfg.verification.verified_by}. "
             f"{cfg.verification.notes}</p>"]
        for name, rg in cfg.regimes.items():
            h.append(f"<h4>{'New regime' if name == 'new' else 'Old regime'}</h4><table border=1 cellspacing=0 "
                     f"cellpadding=3>")
            for table_name, slabs in rg.slabs.items():
                lo = Decimal(0)
                parts = []
                for s in slabs:
                    parts.append(f"{inr(lo)} - {inr(s.upto) if s.upto is not None else 'above'}: {_pct(s.rate)}")
                    lo = s.upto if s.upto is not None else lo
                h.append(f"<tr><td>Slabs ({table_name})</td><td>{'<br>'.join(parts)}</td></tr>")
            h.append(f"<tr><td>Standard deduction</td><td>{inr(rg.standard_deduction)}</td></tr>")
            h.append(f"<tr><td>Rebate</td><td>income up to {inr(rg.rebate.income_limit)}, max "
                     f"{inr(rg.rebate.max_rebate)}, marginal relief {rg.rebate.marginal_relief}</td></tr>")
            h.append("<tr><td>Surcharge</td><td>" + "<br>".join(f"above {inr(b.above)}: {_pct(b.rate)}"
                                                                for b in rg.surcharge) + "</td></tr>")
            h.append(f"<tr><td>HRA exemption / PT / HP loss</td><td>{rg.allow_hra_exemption} / "
                     f"{rg.allow_professional_tax} / {rg.allow_house_property_loss}</td></tr>")
            h.append(f"<tr><td>Chapter VI-A allowed</td><td>{', '.join(rg.allow_chapter_via) or '-'}</td></tr>")
            h.append(f"<tr><td>Employer NPS limit</td><td>{_pct(rg.employer_nps_limit_pct)} of salary</td></tr>")
            h.append("<tr><td>Deduction limits</td><td>" + "<br>".join(f"{k}: {inr(v)}"
                                                                       for k, v in rg.deduction_limits.items())
                     + "</td></tr></table>")
        h.append("<h4>Statutory references</h4><ul>" + "".join(f"<li><b>{k}</b>: {v}</li>"
                                                              for k, v in cfg.statutory_references.items()) + "</ul>")
        h.append("<h4>Official sources to verify against</h4><ul>" + "".join(f"<li>{s}</li>"
                                                                           for s in cfg.official_sources) + "</ul>")
        h.append(f"<p>File fingerprint (SHA-256): <code>{cfg.file_hash}</code></p>")
        self.detail.setHtml("".join(h))

    @guarded
    def approve(self):
        cfg = self._selected()
        if not cfg:
            return
        self.ctx.session.require("config")
        r = get_reason(self, f"Approve {cfg.year_code}",
                       "By approving, you confirm that every rate, slab, limit and section reference in this "
                       "configuration has been verified against the official law / Finance Act / notifications. "
                       "TDS will be computed using it.")
        if not r:
            return
        cfg_json = Path(self.ctx.registry.directory / cfg.source_file).read_text(encoding="utf-8")
        self.repo.set_config_approval(cfg.year_code, cfg.config_version, cfg.file_hash, "approved", r["reason"],
                                      cfg_json)
        self.refresh()

    @guarded
    def withdraw(self):
        cfg = self._selected()
        if not cfg:
            return
        self.ctx.session.require("config")
        r = get_reason(self, f"Withdraw approval of {cfg.year_code}", "TDS computation for this year will be blocked.")
        if r:
            cfg_json = Path(self.ctx.registry.directory / cfg.source_file).read_text(encoding="utf-8")
            self.repo.set_config_approval(cfg.year_code, cfg.config_version, cfg.file_hash, "withdrawn", r["reason"],
                                          cfg_json)
            self.refresh()


# ====================================================================== declarations
DECL_MONEY = [
    ("prev_employer_salary", "Previous employer - taxable salary"),
    ("prev_employer_tds", "Previous employer - TDS deducted"),
    ("prev_employer_pf", "Previous employer - employee PF"),
    ("prev_employer_pt", "Previous employer - professional tax"),
    ("other_income", "Other income declared (interest etc.)"),
    ("special_rate_income", "Income taxable at special rates"),
    ("rent_paid", "Rent paid for the year (HRA)"),
    ("other_exemptions", "Other s.10 exemptions (old regime)"),
    ("hp_interest", "Housing loan interest - self occupied (old)"),
    ("ded_80c", "80C investments (excluding employee PF)"),
    ("ded_80ccd1b", "80CCD(1B) own NPS"),
    ("ded_80d_self", "80D - self / family"),
    ("ded_80d_parents", "80D - parents"),
    ("other_via", "Other Chapter VI-A deductions"),
    ("relief", "Relief u/s 89 (arrears)"),
    ("expected_future_irregular", "Expected future incentives / bonus (projection)"),
]


class DeclarationsPage(Page):
    title = "Tax Declarations"
    hint = ("Record the employee's regime intimation and investment / income declarations for the year. Where no "
            "intimation is received, the default regime in the tax configuration applies. Declarations are "
            "provisional until proofs are verified; approval is recorded in the audit trail.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.period = PeriodPicker()
        self.period.month.hide()
        self.period.changed.connect(self.refresh_list)
        self.root.addLayout(hbox(QLabel("Client"), self.picker, self.period))
        split = QSplitter(Qt.Horizontal)
        self.model = DictTableModel([Column("emp_code", "Code", width=80), Column("name", "Name", width=170),
                                     Column("regime", "Regime", width=90), Column("decl_status", "Declaration", width=95),
                                     Column("approval", "Approval", width=90)])
        self.table = make_table(self.model)
        self.table.clicked.connect(lambda *_: self.load())
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.addWidget(search_box(self.table))
        ll.addWidget(self.table)
        split.addWidget(left)
        right = QScrollArea()
        right.setWidgetResizable(True)
        inner = QWidget()
        f = QFormLayout(inner)
        self.regime = QComboBox()
        self.regime.addItem("No intimation (default regime)", None)
        self.regime.addItem("New regime (s.115BAC / applicable section)", "new")
        self.regime.addItem("Old regime (opted out)", "old")
        f.addRow("Tax regime", self.regime)
        self.status = QComboBox()
        self.status.addItem("Provisional (as declared)", "provisional")
        self.status.addItem("Verified (proofs checked)", "verified")
        f.addRow("Declaration status", self.status)
        self.money = {}
        for key, label in DECL_MONEY:
            e = QLineEdit("0")
            e.setAlignment(Qt.AlignRight)
            f.addRow(label, e)
            self.money[key] = e
        self.metro = QCheckBox("Rented accommodation in a metro city (50% of basic for HRA)")
        self.s_self = QCheckBox("80D self / spouse is a senior citizen")
        self.s_par = QCheckBox("80D parents are senior citizens")
        self.pf80c = QCheckBox("Include employee PF / VPF in 80C automatically")
        for w in (self.metro, self.s_self, self.s_par, self.pf80c):
            f.addRow("", w)
        self.prev_name = QLineEdit()
        self.prev_tan = QLineEdit()
        f.addRow("Previous employer name", self.prev_name)
        f.addRow("Previous employer TAN", self.prev_tan)
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(60)
        f.addRow("Notes / reason", self.notes)
        self.meta = QLabel()
        f.addRow("", self.meta)
        if ctx.simple:      # no approval step: a saved declaration is used straight away
            f.addRow(hbox(button("Save declaration", self.save, "Primary")))
        else:
            f.addRow(hbox(button("Save declaration", self.save, "Primary"),
                          button("Approve", lambda: self.approve(True)),
                          button("Reject", lambda: self.approve(False), "Danger")))
        right.setWidget(inner)
        split.addWidget(right)
        split.setSizes([430, 640])
        self.root.addWidget(split, 1)
        self.emp_id = None
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        self.refresh_list()

    def refresh_list(self):
        cid = self.ctx.company_id
        rows = []
        if cid is not None:
            fy = self.period.start_year
            for e in self.repo.list_employees(cid):
                d, meta = self.repo.get_declaration(e["id"], fy)
                rows.append({**e, "regime": d.regime or "default", "decl_status": meta.get("status"),
                             "approval": meta.get("approval_status")})
        self.model.set_rows(rows)

    def load(self):
        row = self.model.selected_row(self.table)
        if not row:
            return
        self.emp_id = row["id"]
        d, meta = self.repo.get_declaration(row["id"], self.period.start_year)
        self.regime.setCurrentIndex(max(0, self.regime.findData(d.regime)))
        self.status.setCurrentIndex(max(0, self.status.findData(d.status)))
        for k, e in self.money.items():
            e.setText(str(getattr(d, k)))
        self.metro.setChecked(bool(d.metro))
        self.s_self.setChecked(bool(d.ded_80d_self_senior))
        self.s_par.setChecked(bool(d.ded_80d_parents_senior))
        self.pf80c.setChecked(bool(d.include_pf_in_80c))
        self.prev_name.setText(meta.get("prev_employer_name") or "")
        self.prev_tan.setText(meta.get("prev_employer_tan") or "")
        self.notes.setPlainText(meta.get("notes") or "")
        self.meta.setText(f"{row['emp_code']} - {row['name']} | status {meta.get('status')} | approval "
                          f"{meta.get('approval_status')} {('by ' + meta['approved_by']) if meta.get('approved_by') else ''}")

    @guarded
    def save(self):
        if not self.emp_id:
            warn(self, "Select an employee.")
            return
        self.ctx.session.require("edit")
        d = Declaration()
        d.regime = self.regime.currentData()
        d.status = self.status.currentData()
        for k, e in self.money.items():
            try:
                v = D(e.text().replace(",", "").strip() or "0")
            except Exception:  # noqa: BLE001
                warn(self, f"'{k}' must be a number.")
                return
            if v < 0:
                warn(self, f"'{k}' cannot be negative.")
                return
            setattr(d, k, v)
        d.metro = self.metro.isChecked()
        d.ded_80d_self_senior = self.s_self.isChecked()
        d.ded_80d_parents_senior = self.s_par.isChecked()
        d.include_pf_in_80c = self.pf80c.isChecked()
        self.repo.save_declaration(self.emp_id, self.period.start_year, d, d.status,
                                   self.notes.toPlainText().strip() or None,
                                   {"name": self.prev_name.text().strip(), "tan": self.prev_tan.text().strip().upper()})
        if self.ctx.simple:
            self.repo.approve_declaration(self.emp_id, self.period.start_year, True)
            self.refresh_list()
            self.ctx.status("Declaration saved. Click Compute TDS on the open month to apply it.")
            return
        self.refresh_list()
        self.ctx.status("Declaration saved (pending approval). Recompute TDS for the open month to apply it.")

    @guarded
    def approve(self, ok: bool):
        if not self.emp_id:
            return
        self.ctx.session.require("approve")
        self.repo.approve_declaration(self.emp_id, self.period.start_year, ok, self.notes.toPlainText().strip() or None)
        self.refresh_list()


# ====================================================================== annual tax computation
class TaxComputationPage(Page):
    title = "Annual Tax Computation"
    hint = ("Employee-wise annual computation for the selected payroll month: actual history, current month and "
            "projection, step-by-step tax under the applicable regime, regime comparison and monthly TDS. Exports "
            "to Excel and PDF.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.period = PeriodPicker()
        self.period.changed.connect(self.load_employees)
        self.run_label = QLabel()
        self.root.addLayout(hbox(QLabel("Client"), self.picker, self.period, self.run_label))
        split = QSplitter(Qt.Horizontal)
        self.model = DictTableModel([Column("emp_code", "Code", width=75), Column("name", "Name", width=150),
                                     Column("regime", "Regime", width=60),
                                     Column("annual_tax", "Annual tax", "money", width=110)])
        self.table = make_table(self.model)
        self.table.clicked.connect(lambda *_: self.show())
        split.addWidget(self.table)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.addLayout(hbox(button("Compare old vs new regime", self.compare), button("Export Excel...", self.xlsx),
                          button("Export PDF...", self.pdf)))
        self.view = QTextBrowser()
        rl.addWidget(self.view, 1)
        split.addWidget(right)
        split.setSizes([460, 700])
        self.root.addWidget(split, 1)
        self.run_id = None
        self.result = None
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        self.load_employees()

    def load_employees(self):
        cid = self.ctx.company_id
        self.run_id = None
        self.result = None
        self.view.setHtml("")
        if cid is None:
            self.model.set_rows([])
            return
        run = self.repo.latest_run(cid, self.period.start_year, self.period.month_index)
        if not run:
            self.run_label.setText("No payroll for this month")
            self.model.set_rows([])
            return
        self.run_id = run["id"]
        self.run_label.setText(f"Version {run['version']} - {RUN_STATUS_LABELS.get(run['status'], run['status'])}")
        tds = self.repo.monthly_tds(run["id"])
        rows = []
        for r in self.repo.run_rows(run["id"]):
            t = tds.get(r["employee_id"], {})
            rows.append({**r, "regime": t.get("regime"), "annual_tax": D(t["annual_tax"]) if t else None})
        self.model.set_rows(rows)

    def _emp(self):
        r = self.model.selected_row(self.table)
        if not r:
            warn(self, "Select an employee.")
        return r

    @guarded
    def show(self):
        r = self.model.selected_row(self.table)
        if not r or not self.run_id:
            return
        res = ps.employee_tds(self.repo, self.ctx.registry, self.run_id, r["employee_id"])
        self.result = (r, res)
        cfg = self.ctx.registry.get(self.period.start_year)
        h = [f"<h3>{r['emp_code']} - {r['name']}</h3>",
             f"<p>{cfg.year_code} | {cfg.law} | TDS u/s {cfg.salary_tds_section} | regime <b>{res.regime}</b> "
             f"({res.regime_source}) | calculation version <code>{cfg.calc_version}</code></p>",
             "<h4>Salary for the year</h4><table border=1 cellspacing=0 cellpadding=3><tr><th>Month</th><th>Basis</th>"
             "<th>Salary</th><th>of which irregular</th><th>TDS</th></tr>"]
        for row in res.rows:
            fgs = row.figures
            h.append(f"<tr><td>{row.label}</td><td>{row.kind}</td><td align=right>{inr(fgs.total_salary)}</td>"
                     f"<td align=right>{inr(fgs.irregular)}</td><td align=right>{inr(fgs.tds)}</td></tr>")
        h.append(f"</table><p>Actual {inr(res.actual_salary)} + "
                 + (f"assumed (months not received) {inr(res.assumed_salary)} + " if res.assumed_salary else "")
                 + f"current {inr(res.current_salary)} + projected {inr(res.projected_salary)}</p>")
        h.append("<h4>Computation</h4><table border=1 cellspacing=0 cellpadding=3>")
        for s in res.tax.steps:
            h.append(f"<tr><td>{s.label}</td><td align=right>{inr(s.amount)}</td><td>{s.note or ''}</td></tr>")
        h.append("</table>")
        h.append(f"<h4>Monthly TDS</h4><p>Annual tax {inr(res.annual_tax)} - TDS already deducted {inr(res.tds_prior)}"
                 f" - previous employer TDS {inr(res.prev_employer_tds)} = remaining {inr(res.remaining_liability)} "
                 f"over {res.remaining_periods} period(s).<br>Incremental tax on irregular payments this month: "
                 f"{inr(res.incremental_tax_on_irregular)}.<br><b>TDS on salary {inr(res.tds_normal)} + TDS on "
                 f"incentives {inr(res.tds_incentive)} = {inr(res.tds_total)}</b></p>")
        if res.flags:
            h.append("<h4>Flags</h4><ul>" + "".join(f"<li>{f}</li>" for f in res.flags) + "</ul>")
        self.view.setHtml("".join(h))

    @guarded
    def compare(self):
        r = self._emp()
        if not r or not self.run_id:
            return
        comp = ps.employee_regime_comparison(self.repo, self.ctx.registry, self.run_id, r["employee_id"])
        new, old = comp["new"], comp["old"]
        better = "new" if new.annual_tax <= old.annual_tax else "old"
        h = [f"<h3>Regime comparison - {r['emp_code']}</h3><table border=1 cellspacing=0 cellpadding=4>"
             "<tr><th>Item</th><th>New regime</th><th>Old regime</th></tr>"]
        sn = {s.code: s for s in new.tax.steps}
        so = {s.code: s for s in old.tax.steps}
        codes = list(sn) + [c for c in so if c not in sn]
        for code in codes:
            a, b = sn.get(code), so.get(code)
            label = (a or b).label
            h.append(f"<tr><td>{label}</td><td align=right>{inr(a.amount) if a else '-'}</td>"
                     f"<td align=right>{inr(b.amount) if b else '-'}</td></tr>")
        h.append(f"<tr><td><b>Annual tax</b></td><td align=right><b>{inr(new.annual_tax)}</b></td>"
                 f"<td align=right><b>{inr(old.annual_tax)}</b></td></tr>"
                 f"<tr><td>Monthly TDS (this month)</td><td align=right>{inr(new.tds_total)}</td>"
                 f"<td align=right>{inr(old.tds_total)}</td></tr></table>")
        h.append(f"<p>Lower tax under the <b>{better}</b> regime by {inr(abs(new.annual_tax - old.annual_tax))}, based "
                 f"on the declarations on record. This is a computation, not advice; the employee's intimation "
                 f"governs the regime used for TDS.</p>")
        self.view.setHtml("".join(h))

    def _export(self, kind: str):
        if not self.result:
            self.show()
        if not self.result:
            return
        r, res = self.result
        run = self.repo.get_run(self.run_id)
        company = self.repo.get_company(run["company_id"])
        emp = self.repo.get_employee(r["employee_id"], reveal=self.ctx.session.can("view_sensitive"))
        name = f"{company['code']}_{r['emp_code']}_TaxComputation_{MONTH_NAMES[run['month_index'] - 1]}_" \
               f"{fy_label(run['fy'])}.{kind}"
        p = save_path(self, "Save tax computation", name, f"*.{kind}", self.ctx.exports_dir)
        if not p:
            return
        if kind == "xlsx":
            tax_computation.export_excel(p, company, emp, run["fy"], run["month_index"], res)
        else:
            tax_computation.export_pdf(p, company, emp, run["fy"], run["month_index"], res)
        self.repo.record_export(company["id"], f"tax_computation_{kind}", p.name)
        info(self, f"Saved {p}")

    @guarded
    def xlsx(self):
        self._export("xlsx")

    @guarded
    def pdf(self):
        self._export("pdf")
