"""CA: import client .payroll packages and export .approvedpayroll packages."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QLabel

from core.fy import MONTH_NAMES, fy_label
from core.money import D, inr
from database.models import RUN_STATUS_LABELS
from import_export import payroll_exchange as px
from services import exchange_service as xs, payroll_service as ps
from ui_common import theme
from ui_common.pages_admin import open_folder
from ui_common.widgets import (Column, DictTableModel, Page, TextDialog, ask, banner, button, guarded, hbox, info,
                               make_table, warn)
from client_app.screens.exchange import SUB_COLUMNS, open_with_password, password_for_sending, submission_rows


class ClientPackagesPage(Page):
    title = "Import Client Payroll"
    hint = ("Open a client's .payroll package. The digital signature, the sender's registered key and the file hash "
            "are verified; duplicates and tampered files are refused. Excel / CSV workbooks are imported from "
            "'Historical Register'. Approved payrolls are exported back to the client from here.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.root.addLayout(hbox(button("Open .payroll package...", self.open_package, "Primary"),
                                 button("Export approved package...", self.export_approved, "Primary"),
                                 button("Open exports folder", lambda: open_folder(self.ctx.exports_dir))))
        self.root.addWidget(QLabel("Approved payrolls (all clients) - select one to export:"))
        self.model = DictTableModel([Column("company", "Client", width=240), Column("period", "Month", width=140),
                                     Column("version", "Ver.", "number", width=55),
                                     Column("status_label", "Status", width=160),
                                     Column("approved_by", "Approved by"), Column("approved_at", "Approved at", width=150),
                                     Column("sent", "Sent to client", width=150)])
        self.table = make_table(self.model)
        self.root.addWidget(self.table, 1)
        self.root.addWidget(QLabel("Package register (incoming and outgoing)"))
        self.subs = DictTableModel([Column("company_code", "Client", width=90)] + SUB_COLUMNS)
        self.subs_table = make_table(self.subs)
        self.root.addWidget(self.subs_table, 1)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        repo = self.repo
        rows = []
        subs = repo.submissions()
        sent = {(s["run_id"]) for s in subs if s["direction"] == "outgoing" and s["kind"] == "approvedpayroll"}
        for c in repo.list_companies():
            for r in repo.list_runs(c["id"]):
                if r["status"] != "approved":
                    continue
                rows.append({**r, "company": f"{c['code']} - {c['name']}",
                             "period": f"{MONTH_NAMES[r['month_index'] - 1]} {fy_label(r['fy'])}",
                             "status_label": RUN_STATUS_LABELS[r["status"]],
                             "sent": "yes" if r["id"] in sent else "not yet"})
        self.model.set_rows(rows)
        self.subs.set_rows([{**s, "period": f"{MONTH_NAMES[s['month_index'] - 1]} {fy_label(s['fy'])}",
                             "hash": (s.get("file_hash") or "")[:16]} for s in subs])

    @guarded
    def open_package(self):
        self.ctx.session.require("edit")
        fn, _ = QFileDialog.getOpenFileName(self, "Open client payroll package", str(Path.home()),
                                            "Payroll package (*.payroll)")
        if not fn:
            return
        path = Path(fn)
        data = path.read_bytes()
        password = None
        if px.is_password_protected(data):
            got = open_with_password(self, self.repo, data, lambda pw: xs.ca_preview(self.repo, self.ctx.kp, data, pw))
            if not got:
                return
            pv, password = got
        else:
            pv = xs.ca_preview(self.repo, self.ctx.kp, data)
        p = pv.package.payload
        t = p.get("totals", {})
        lines = [
            f"Client: {p['company']['code']} - {p['company']['name']}" + ("" if pv.company_exists else "  (NEW CLIENT)"),
            f"Month: {MONTH_NAMES[p['month_index'] - 1]} {fy_label(p['fy'])}   Client version: {p['version']}",
            (f"Sender key fingerprint: {pv.package.sender.get('fingerprint')}   ({pv.key_status})"
             if pv.key_status != "password" else "Protection: file password (no digital signature)"),
            f"Package created: {pv.package.header.get('created_at')}   SHA-256: {pv.package.file_hash[:32]}...",
            ("Signature: verified   Integrity: verified" if pv.key_status != "password" else
             "Password: correct   Integrity: verified"),
            "",
            f"Employees in package: {len(p['rows'])}",
            f"Gross: {inr(D(t.get('earned_gross')))}   Deductions: {inr(D(t.get('total_deductions')))}   "
            f"Net: {inr(D(t.get('net_pay')))}",
            "",
            f"New employees ({len(pv.new_employees)}): {', '.join(pv.new_employees[:30]) or '-'}",
            f"Missing active employees ({len(pv.missing_employees)}): {', '.join(pv.missing_employees[:30]) or '-'}",
            f"Resignations ({len(pv.resigned)}): {', '.join(pv.resigned[:30]) or '-'}",
            f"Salary revisions ({len(pv.salary_revisions)}): " + ("; ".join(pv.salary_revisions[:20]) or "-"),
        ]
        if pv.warnings:
            lines += ["", "WARNINGS:"] + [f"- {w}" for w in pv.warnings]
        dlg = TextDialog(self, "Package verification and import preview", "\n".join(lines))
        dlg.exec()
        if pv.duplicate:
            warn(self, "Duplicate submission - not imported.")
            return
        if not ask(self, "Import this payroll for review?"):
            return
        run_id = xs.ca_import(self.repo, pv, path.name)
        run = self.repo.get_run(run_id)
        if password and not xs.remembered_password(self.repo, run["company_id"]) and \
                ask(self, f"Remember this file password for {p['company']['code']}? It is then used for the reply "
                          "file too, without asking.", "File password"):
            xs.remember_password(self.repo, run["company_id"], password)
        if self.ctx.simple:
            try:                                  # simple mode: TDS is ready when the month opens
                ps.compute_run_tds(self.repo, self.ctx.registry, run_id)
            except Exception as exc:  # noqa: BLE001 - shown; the CA can click Compute TDS for details
                self.ctx.status(f"TDS not computed yet: {exc}")
        self.ctx.set_company(run["company_id"])
        self.refresh()
        info(self, f"Imported as version {run['version']}. " +
             ("TDS has been computed - check it in 'Payroll Review & TDS', then click Finalise."
              if self.ctx.simple else "Open 'Payroll Review & TDS' to compute TDS and approve."))
        win = self.ctx.window
        if win:
            win.goto("Payroll Review & TDS")
            page = next((pg for pg in win.pages if pg.title == "Payroll Review & TDS"), None)
            if page:
                page.open_run(run_id)

    @guarded
    def export_approved(self):
        row = self.model.selected_row(self.table)
        if not row:
            warn(self, "Select an approved payroll.")
            return
        self.ctx.session.require("export")
        folder = QFileDialog.getExistingDirectory(self, "Folder for the .approvedpayroll file",
                                                  str(self.ctx.exports_dir))
        if not folder:
            return
        company = self.repo.get_company(row["company_id"])
        password = None
        if not company.get("client_enc_pub"):
            password = password_for_sending(self, self.repo, company["id"])
            if not password:
                return
        path = xs.ca_export_approved(self.repo, self.ctx.kp, row["id"], Path(folder), theme.FIRM, password=password)
        self.refresh()
        info(self, f"Approved payroll file created:\n{path}\n\n" +
             ("It is encrypted for the client's registered key and signed with your key." if not password else
              "It is protected with the file password agreed with the client."))
