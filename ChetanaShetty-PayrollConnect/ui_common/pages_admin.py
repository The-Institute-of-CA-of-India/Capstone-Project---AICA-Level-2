"""Reports, backup / restore, audit trail, settings and help pages (shared by both apps)."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QListWidget, QSpinBox,
                               QTabWidget, QTextBrowser, QVBoxLayout, QWidget, QGridLayout)

from core.fy import MONTH_NAMES, fy_label
from database import audit
from database.models import RUN_STATUS_LABELS
from import_export import payroll_exchange as px
from reports import other_reports, payslip, salary_sheet, tds_summary
from services import backup_service, payroll_service as ps
from services.auth import AuthError
from ui_common import theme
from ui_common.widgets import (Column, CompanyPicker, DictTableModel, Page, ask, banner, button, error, form,
                               get_reason, guarded, hbox, info, make_table, search_box, warn)


def open_folder(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def save_path(parent, title: str, default_name: str, filt: str, folder: Path) -> Path | None:
    fn, _ = QFileDialog.getSaveFileName(parent, title, str(folder / default_name), filt)
    return Path(fn) if fn else None


# ====================================================================== reports
class ReportsPage(Page):
    title = "Reports"
    hint = ("Excel and PDF reports are written to the folder you choose. Reports containing full PAN / bank numbers "
            "are confidential - store and share them securely.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.root.addLayout(hbox(QLabel("Company"), self.picker))
        self.model = DictTableModel([Column("period", "Month", width=150), Column("version", "Ver.", "number", width=60),
                                     Column("status_label", "Status", width=180), Column("calc_version", "Calc. version",
                                                                                          width=260),
                                     Column("approved_by", "Approved by"), Column("approved_at", "Approved at", width=150)])
        self.table = make_table(self.model)
        self.root.addWidget(QLabel("Select a payroll version:"))
        self.root.addWidget(self.table, 1)
        box = QGroupBox("Reports for the selected version")
        g = QGridLayout(box)
        items = [("Salary sheet (client format, Excel)", self.salary_sheet),
                 ("Payslips (PDF)", self.payslips),
                 ("TDS summary (Excel)", self.tds),
                 ("Bank payout statement", self.bank),
                 ("Submitted vs approved reconciliation (Excel)", self.recon),
                 ("Annual salary register for the FY (Excel)", self.register)]
        for i, (label, slot) in enumerate(items):
            g.addWidget(button(label, slot), i // 3, i % 3)
        self.reveal = QComboBox()
        self.reveal.addItem("Masked PAN / bank numbers", False)
        self.reveal.addItem("Full PAN / bank numbers (confidential)", True)
        self.bank_fmt = QComboBox()
        for k in other_reports.BANK_FORMATS:
            self.bank_fmt.addItem(k)
        g.addWidget(QLabel("Sensitive fields"), 2, 0)
        g.addWidget(self.reveal, 2, 1)
        g.addWidget(self.bank_fmt, 2, 2)
        self.root.addWidget(box)
        self.root.addLayout(hbox(button("Open exports folder", lambda: open_folder(self.ctx.exports_dir))))
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        cid = self.ctx.company_id
        rows = []
        if cid is not None:
            for r in self.repo.list_runs(cid):
                rows.append({**r, "period": f"{MONTH_NAMES[r['month_index'] - 1]} {fy_label(r['fy'])}",
                             "status_label": RUN_STATUS_LABELS.get(r["status"], r["status"])})
        self.model.set_rows(rows)

    def _run(self):
        r = self.model.selected_row(self.table)
        if not r:
            warn(self, "Select a payroll version first.")
        return r

    def _reveal(self) -> bool:
        if self.reveal.currentData():
            if not self.ctx.session.can("view_sensitive"):
                raise AuthError("Your role cannot export full PAN / bank numbers.")
            return True
        return False

    def _name(self, run, what, ext):
        comp = self.repo.get_company(run["company_id"])
        return f"{comp['code']}_{fy_label(run['fy'])}_{MONTH_NAMES[run['month_index'] - 1]}_V{run['version']:02d}_{what}{ext}"

    def _done(self, run, report, path):
        self.repo.record_export(run["company_id"], report, path.name)
        if ask(self, f"Saved {path.name}.\n\nOpen the folder?", "Report created"):
            open_folder(path.parent)

    @guarded
    def salary_sheet(self):
        run = self._run()
        if not run:
            return
        reveal = self._reveal()
        p = save_path(self, "Save salary sheet", self._name(run, "SalarySheet", ".xlsx"), "Excel (*.xlsx)",
                      self.ctx.exports_dir)
        if p:
            salary_sheet.export(self.repo, run["id"], p, reveal=reveal)
            self._done(run, "salary_sheet", p)

    @guarded
    def payslips(self):
        run = self._run()
        if not run:
            return
        reveal = self._reveal()
        p = save_path(self, "Save payslips", self._name(run, "Payslips", ".pdf"), "PDF (*.pdf)", self.ctx.exports_dir)
        if p:
            payslip.export(self.repo, run["id"], p, reveal=reveal)
            self._done(run, "payslips", p)

    @guarded
    def tds(self):
        run = self._run()
        if not run:
            return
        reveal = self._reveal()
        p = save_path(self, "Save TDS summary", self._name(run, "TDS_Summary", ".xlsx"), "Excel (*.xlsx)",
                      self.ctx.exports_dir)
        if p:
            tds_summary.export(self.repo, run["id"], p, reveal_pan=reveal)
            self._done(run, "tds_summary", p)

    @guarded
    def bank(self):
        run = self._run()
        if not run:
            return
        if run["status"] not in ("approved", "approved_received"):
            warn(self, "The bank payout statement is available only for an approved payroll.")
            return
        if not self.ctx.session.can("view_sensitive") and not self.ctx.session.can("export"):
            raise AuthError("Your role cannot export the bank payout statement.")
        fmt = self.bank_fmt.currentText()
        ext = ".xlsx" if other_reports.BANK_FORMATS[fmt]["type"] == "xlsx" else ".csv"
        p = save_path(self, "Save bank payout", self._name(run, "BankPayout", ext), f"*{ext}", self.ctx.exports_dir)
        if p:
            other_reports.bank_payout(self.repo, run["id"], p, fmt)
            self._done(run, "bank_payout", p)

    @guarded
    def recon(self):
        run = self._run()
        if not run:
            return
        p = save_path(self, "Save reconciliation", self._name(run, "Reconciliation", ".xlsx"), "Excel (*.xlsx)",
                      self.ctx.exports_dir)
        if p:
            other_reports.reconciliation(self.repo, run["id"], p)
            self._done(run, "reconciliation", p)

    @guarded
    def register(self):
        run = self._run()
        if not run:
            return
        comp = self.repo.get_company(run["company_id"])
        p = save_path(self, "Save salary register", f"{comp['code']}_{fy_label(run['fy'])}_Salary_Register.xlsx",
                      "Excel (*.xlsx)", self.ctx.exports_dir)
        if p:
            other_reports.salary_register(self.repo, run["company_id"], run["fy"], p)
            self._done(run, "salary_register", p)


# ====================================================================== backup
class BackupPage(Page):
    title = "Backup & Restore"
    hint = ("Backups are encrypted with a password you choose (it is not stored). Keep the password safe - a backup "
            "cannot be restored without it. Restoring replaces all current data after a safety copy is taken.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.root.addLayout(hbox(button("Create encrypted backup...", self.backup, "Primary"),
                                 button("Restore from backup...", self.restore, "Danger"),
                                 button("Open backups folder", lambda: open_folder(self.ctx.data_dir / "backups"))))
        self.list = QListWidget()
        self.root.addWidget(QLabel("Backups in the default folder"))
        self.root.addWidget(self.list, 1)
        box = QGroupBox("Data retention")
        bl = QHBoxLayout(box)
        self.keep = QSpinBox()
        self.keep.setRange(8, 30)
        self.keep.setValue(8)
        bl.addWidget(QLabel("Delete payroll runs older than (years)"))
        bl.addWidget(self.keep)
        bl.addWidget(button("Purge old data...", self.purge, "Danger"))
        bl.addStretch(1)
        self.root.addWidget(box)
        self.root.addWidget(banner("Salary and TDS records should normally be preserved for the period required by "
                                   "law; confirm the retention period with the CA before purging (minimum allowed "
                                   "here: 8 years)."))

    def refresh(self):
        self.list.clear()
        for p in sorted((self.ctx.data_dir / "backups").glob("*.pcbak"), reverse=True):
            try:
                meta = backup_service.read_backup_meta(p)
                self.list.addItem(f"{p.name}   |   {meta.get('created_at')}   |   by {meta.get('created_by')}   |   "
                                  f"{meta.get('app')}")
            except Exception:  # noqa: BLE001
                self.list.addItem(f"{p.name}   |   (unreadable header)")

    def _password(self, title: str, confirm: bool) -> str | None:
        spec = [("pw", "Backup password", "password")]
        if confirm:
            spec.append(("pw2", "Confirm password", "password"))
        v = form(self, title, spec, note="At least 8 characters with letters and digits.")
        if not v:
            return None
        if confirm and v["pw"] != v["pw2"]:
            warn(self, "Passwords do not match.")
            return None
        return v["pw"]

    @guarded
    def backup(self):
        self.ctx.session.require("export")
        pw = self._password("Backup password", True)
        if not pw:
            return
        name = f"PayrollConnect_{self.ctx.app_name}_{datetime.now():%Y%m%d_%H%M%S}.pcbak"
        p = save_path(self, "Save backup", name, "Payroll Connect backup (*.pcbak)", self.ctx.data_dir / "backups")
        if not p:
            return
        backup_service.create_backup(self.ctx.db, p, pw, self.ctx.session.username, self.ctx.app_name)
        self.refresh()
        info(self, f"Encrypted backup created:\n{p}")

    @guarded
    def restore(self):
        self.ctx.session.require("*")
        fn, _ = QFileDialog.getOpenFileName(self, "Choose backup", str(self.ctx.data_dir / "backups"),
                                            "Payroll Connect backup (*.pcbak)")
        if not fn:
            return
        meta = backup_service.read_backup_meta(Path(fn))
        if not ask(self, f"Restore the backup created on {meta.get('created_at')} by {meta.get('created_by')}?\n\n"
                         "All current data will be replaced (a safety copy is kept). The application will close "
                         "afterwards; sign in again with the users and passwords that existed in the backup."):
            return
        pw = self._password("Backup password", False)
        if not pw:
            return
        safety = backup_service.restore_backup(self.ctx.db, Path(fn), pw, self.ctx.session.username,
                                               self.ctx.app_name)
        info(self, f"Restore complete. Safety copy of the previous data: {safety}\n\nThe application will now close.")
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    @guarded
    def purge(self):
        self.ctx.session.require("*")
        if not ask(self, f"Permanently delete payroll runs older than {self.keep.value()} years? This cannot be "
                         "undone (take a backup first)."):
            return
        n = backup_service.purge_older_than(self.ctx.db, self.keep.value(), self.ctx.session.username)
        info(self, f"{n} payroll run(s) deleted.")


# ====================================================================== audit
class AuditPage(Page):
    title = "Audit Trail"
    full_only = True          # hidden in simple mode (changes are still logged in the background)
    hint = ("Every change is logged with user, time, old and new values and reason. Entries are hash-chained: "
            "'Verify integrity' detects any later alteration of the log.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.scope = QComboBox()
        self.scope.addItem("All companies", None)
        self.scope.currentIndexChanged.connect(self.refresh)
        self.model = DictTableModel([Column("id", "#", "number", width=60), Column("ts", "When", width=150),
                                     Column("username", "User", width=90), Column("company_id", "Co.", width=50),
                                     Column("employee_id", "Emp.", width=50), Column("entity", "Entity", width=130),
                                     Column("action", "Action", width=130), Column("old_value", "Old", width=260),
                                     Column("new_value", "New", width=260), Column("reason", "Reason", width=200),
                                     Column("calc_version", "Calc. version", width=200)])
        self.table = make_table(self.model)
        self.root.addLayout(hbox(QLabel("Scope"), self.scope, button("Verify integrity", self.verify, "Primary"),
                                 button("Export CSV...", self.export), None, search_box(self.table), stretch_end=False))
        self.root.addWidget(self.table, 1)

    def refresh(self):
        cur = self.scope.currentData()
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("All companies", None)
        for c in self.repo.list_companies():
            self.scope.addItem(f"{c['code']} - {c['name']}", c["id"])
        if cur is not None:
            self.scope.setCurrentIndex(max(0, self.scope.findData(cur)))
        self.scope.blockSignals(False)
        self.model.set_rows(audit.list_entries(self.ctx.db, company_id=self.scope.currentData()))

    @guarded
    def verify(self):
        ok, broken = audit.verify_chain(self.ctx.db)
        if ok:
            info(self, "Audit trail integrity verified - no entry has been altered or removed.")
        else:
            error(self, f"Audit trail integrity FAILED at {len(broken)} entr(y/ies): ids {broken[:20]}. The log has "
                        "been altered outside the application.")

    @guarded
    def export(self):
        p = save_path(self, "Export audit trail", f"AuditTrail_{datetime.now():%Y%m%d}.csv", "CSV (*.csv)",
                      self.ctx.exports_dir)
        if p:
            n = audit.export_csv(self.ctx.db, p, company_id=self.scope.currentData())
            info(self, f"{n} entries exported to {p}")


# ====================================================================== settings
class SettingsPage(Page):
    title = "Settings"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        tabs = QTabWidget()
        self.root.addWidget(tabs, 1)
        # ---- security keys
        keys = QWidget()
        kl = QVBoxLayout(keys)
        self.key_info = QLabel()
        self.key_info.setWordWrap(True)
        self.key_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        kl.addWidget(self.key_info)
        if ctx.is_ca:
            kl.addLayout(hbox(button("Export my CA key card...", self.export_card, "Primary"),
                              button("Register a client's key card...", self.import_client_card)))
            kl.addWidget(banner("Send your key card (a public key - not secret) to each client once. A client's "
                                "signing key is registered automatically on its first package; registering the "
                                "client's key card in advance is stronger. Confirm fingerprints by phone."))
        else:
            kl.addLayout(hbox(button("Import CA key card...", self.import_ca_card, "Primary"),
                              button("Export my key card...", self.export_card)))
            kl.addWidget(banner("Import the key card received from your CA once. Payroll packages are encrypted so "
                                "that only that CA can open them, and signed so the CA can verify they came from "
                                "you. Confirm the fingerprint with the CA by phone."))
        kl.addWidget(banner("Optional. Without key cards, files sent between the client and the CA are protected "
                            "with a file password that you agree with each other (you are asked for it when you "
                            "send or open a file)."))
        kl.addStretch(1)
        tabs.addTab(keys, "Security keys")
        # ---- users
        users = QWidget()
        ul = QVBoxLayout(users)
        self.users = DictTableModel([Column("username", "Username"), Column("full_name", "Full name", width=200),
                                     Column("role", "Role"), Column("active", "Active", "bool"),
                                     Column("last_login_at", "Last login", width=160)])
        self.users_table = make_table(self.users)
        ul.addLayout(hbox(button("Add user", self.add_user, "Primary"), button("Reset password", self.reset_pw),
                          button("Activate / deactivate", self.toggle_user), button("Change my password",
                                                                                     self.change_my_pw)))
        ul.addWidget(self.users_table, 1)
        ul.addWidget(QLabel("Roles: admin (all), reviewer (compute / override / approve / reopen), preparer "
                            "(enter / import / submit), viewer (read-only)."))
        tabs.addTab(users, "Users & roles")
        # ---- general
        gen = QWidget()
        gl = QVBoxLayout(gen)
        mode_box = QGroupBox("Screen mode")
        ml = QVBoxLayout(mode_box)
        self.mode = QComboBox()
        self.mode.addItem("Simple - fewer screens, edit and delete freely, no reasons or approvals", "simple")
        self.mode.addItem("Full - versions, approvals and locking, reasons for every change, audit trail screen",
                          "full")
        ml.addLayout(hbox(self.mode, button("Apply", self.save_mode, "Primary")))
        ml.addWidget(QLabel("Both modes use the same data and the same tax calculation. Every change is recorded "
                            "in the audit trail in both modes. The new mode applies the next time you open the app."))
        gl.addWidget(mode_box)
        self.lock = QSpinBox()
        self.lock.setRange(1, 120)
        gl.addLayout(hbox(QLabel("Lock the session after (minutes of inactivity)"), self.lock,
                          button("Save", self.save_general)))
        self.company_box = QGroupBox("Computation settings for the current company")
        cl = QGridLayout(self.company_box)
        self.proj = QComboBox()
        for k, label in [("actual_only", "Actual history + current month projected for remaining months"),
                         ("ytd_average", "Year-to-date average for remaining months"),
                         ("declared", "Current structure + declared expected incentives")]:
            self.proj.addItem(label, k)
        self.alloc = QComboBox()
        for k, label in [("spread", "Spread the incremental tax on incentives over remaining months"),
                         ("incremental", "Deduct the full incremental tax on incentives in the month paid")]:
            self.alloc.addItem(label, k)
        self.rounding = QComboBox()
        for k in ("nearest", "up", "down"):
            self.rounding.addItem(f"Round monthly TDS {k}", k)
        self.prorate = QComboBox()
        for k, label in [("per_component", "Prorate each component (paid days / month days)"),
                         ("prorate_gross", "Prorate gross, then split")]:
            self.prorate.addItem(label, k)
        self.missing = QComboBox()
        for k, label in [("assume_monthly_share",
                          "Assume first salary received; TDS for those months taken as deducted (annual tax / 12)"),
                         ("assume_catch_up",
                          "Assume first salary received; recover the whole year's tax over remaining months"),
                         ("nil", "Treat as nil salary and nil TDS (use only actual history)")]:
            self.missing.addItem(label, k)
        cl.addWidget(QLabel("Earlier months not received"), 5, 0)
        cl.addWidget(self.missing, 5, 1)
        cl.addWidget(QLabel("Annual salary projection"), 0, 0)
        cl.addWidget(self.proj, 0, 1)
        cl.addWidget(QLabel("TDS on incentives"), 1, 0)
        cl.addWidget(self.alloc, 1, 1)
        cl.addWidget(QLabel("TDS rounding"), 2, 0)
        cl.addWidget(self.rounding, 2, 1)
        cl.addWidget(QLabel("Proration"), 3, 0)
        cl.addWidget(self.prorate, 3, 1)
        cl.addWidget(button("Save company settings", self.save_company_settings), 6, 1)
        gl.addWidget(self.company_box)
        demo = QGroupBox("Demonstration data")
        dl = QVBoxLayout(demo)
        dl.addWidget(QLabel("Loads a fictitious company (Business Solutions Pvt Ltd) with 16 synthetic employees and April-October "
                            "history. Use only for training and the capstone demonstration."))
        dl.addLayout(hbox(button("Load synthetic demo data", self.load_demo)))
        gl.addWidget(demo)
        gl.addWidget(QLabel(f"Data folder: {ctx.data_dir}"))
        gl.addStretch(1)
        tabs.insertTab(0, gen, "General")
        tabs.setCurrentIndex(0)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        repo = self.repo
        fp = self.ctx.kp.fingerprint
        text = f"<b>My key fingerprint:</b> <code>{fp}</code>"
        if self.ctx.is_ca:
            regs = [c for c in repo.list_companies() if c.get("client_sign_pub")]
            text += f"<br>Clients with a registered key: {len(regs)}"
        else:
            ca_fp = repo.get_setting("ca_fingerprint")
            text += ("<br><b>CA key:</b> " + (f"{repo.get_setting('ca_name')} - fingerprint <code>{ca_fp}</code>"
                                             if ca_fp else "<span style='color:#c0392b'>not imported</span>"))
        self.key_info.setText(text)
        self.users.set_rows(self.ctx.auth.list_users())
        self.mode.setCurrentIndex(0 if self.ctx.simple else 1)
        self.lock.setValue(int(repo.get_setting("lock_minutes", 10) or 10))
        cid = self.ctx.company_id
        self.company_box.setEnabled(cid is not None)
        if cid is not None:
            s = ps.company_settings(repo, cid)
            self.company_box.setTitle(f"Computation settings for {repo.get_company(cid)['code']}")
            self.proj.setCurrentIndex(max(0, self.proj.findData(s["projection_method"])))
            self.alloc.setCurrentIndex(max(0, self.alloc.findData(s["tds_allocation"])))
            self.rounding.setCurrentIndex(max(0, self.rounding.findData(s["tds_rounding"])))
            self.prorate.setCurrentIndex(max(0, self.prorate.findData(s["proration_policy"].get("method"))))
            self.missing.setCurrentIndex(max(0, self.missing.findData(s["missing_history"])))

    @guarded
    def export_card(self):
        name = theme.FIRM if self.ctx.is_ca else (self.repo.get_company(self.ctx.company_id)["name"]
                                                  if self.ctx.company_id else "Client")
        data = px.export_key_card(self.ctx.kp, name, self.ctx.app_name)
        p = save_path(self, "Save key card", f"{'CA' if self.ctx.is_ca else 'Client'}_KeyCard.pckey",
                      "Key card (*.pckey)", self.ctx.exports_dir)
        if p:
            px.write_bytes(p, data)
            info(self, f"Key card saved. Fingerprint {self.ctx.kp.fingerprint}.\nThe key card holds only public keys.")

    @guarded
    def import_ca_card(self):
        self.ctx.session.require("*")
        fn, _ = QFileDialog.getOpenFileName(self, "Choose the CA key card", str(Path.home()), "Key card (*.pckey)")
        if not fn:
            return
        card = px.read_key_card(Path(fn).read_bytes())
        if card.get("role") != "ca":
            warn(self, "This key card was not issued by a CA application.")
            return
        old = self.repo.get_setting("ca_fingerprint")
        if not ask(self, f"Trust this CA key?\n\nName: {card['name']}\nFingerprint: {card['fingerprint']}\n\n"
                         "Confirm the fingerprint with your CA by phone." +
                         (f"\n\nWARNING: this replaces the CA key {old}." if old and old != card["fingerprint"] else "")):
            return
        repo = self.repo
        repo.set_setting("ca_sign_pub", card["sign_pub"])
        repo.set_setting("ca_enc_pub", card["enc_pub"])
        repo.set_setting("ca_fingerprint", card["fingerprint"])
        repo.set_setting("ca_name", card["name"])
        audit.log(self.ctx.db, self.ctx.session.username, "keys", "import_ca_card",
                  old={"fingerprint": old}, new={"fingerprint": card["fingerprint"]})
        self.refresh()

    @guarded
    def import_client_card(self):
        self.ctx.session.require("*")
        if self.ctx.company_id is None:
            warn(self, "Select the client first (Dashboard).")
            return
        fn, _ = QFileDialog.getOpenFileName(self, "Choose the client key card", str(Path.home()), "Key card (*.pckey)")
        if not fn:
            return
        card = px.read_key_card(Path(fn).read_bytes())
        comp = self.repo.get_company(self.ctx.company_id)
        if not ask(self, f"Register this key for client {comp['code']}?\n\nKey card name: {card['name']}\n"
                         f"Fingerprint: {card['fingerprint']}" +
                         ("\n\nWARNING: a different key is already registered and will be replaced."
                          if comp.get("client_sign_pub") and comp["client_sign_pub"] != card["sign_pub"] else "")):
            return
        self.repo.set_company_keys(comp["id"], card["sign_pub"], card["enc_pub"])
        self.refresh()

    @guarded
    def add_user(self):
        v = form(self, "Add user", [("username", "Username", "text"), ("full_name", "Full name", "text"),
                                    ("role", "Role", "combo", ["preparer", "reviewer", "viewer", "admin"]),
                                    ("pw", "Initial password", "password")])
        if v:
            self.ctx.auth.create_user(self.ctx.session, v["username"], v["full_name"], v["role"], v["pw"])
            self.refresh()

    @guarded
    def reset_pw(self):
        row = self.users.selected_row(self.users_table)
        if not row:
            return
        v = form(self, f"New password for {row['username']}", [("pw", "New password", "password")])
        if v:
            self.ctx.auth.set_password(self.ctx.session, row["id"], v["pw"])
            info(self, "Password changed.")

    @guarded
    def change_my_pw(self):
        v = form(self, "Change my password", [("old", "Current password", "password"),
                                              ("pw", "New password", "password"), ("pw2", "Confirm", "password")])
        if not v:
            return
        if not self.ctx.auth.verify(self.ctx.session, v["old"]):
            warn(self, "Current password is incorrect.")
            return
        if v["pw"] != v["pw2"]:
            warn(self, "Passwords do not match.")
            return
        self.ctx.auth.set_password(self.ctx.session, self.ctx.session.user["id"], v["pw"])
        info(self, "Password changed.")

    @guarded
    def toggle_user(self):
        row = self.users.selected_row(self.users_table)
        if row:
            self.ctx.auth.set_active(self.ctx.session, row["id"], not row["active"])
            self.refresh()

    @guarded
    def save_mode(self):
        self.ctx.session.require("*")
        new = self.mode.currentData()
        old = "simple" if self.ctx.simple else "full"
        if new == old:
            return
        self.repo.set_setting("ui_mode", new)
        audit.log(self.ctx.db, self.ctx.session.username, "settings", "ui_mode", old={"ui_mode": old},
                  new={"ui_mode": new})
        info(self, f"{new.title()} mode will be used the next time you open the app. Close and reopen it now.")

    @guarded
    def save_general(self):
        self.repo.set_setting("lock_minutes", self.lock.value())
        self.ctx.window.idle.set_minutes(self.lock.value())
        self.ctx.status("Saved.")

    @guarded
    def save_company_settings(self):
        cid = self.ctx.company_id
        if cid is None:
            return
        self.ctx.session.require("config" if self.ctx.is_ca else "edit")
        repo = self.repo
        s = ps.company_settings(repo, cid)
        policy = dict(s["proration_policy"])
        policy["method"] = self.prorate.currentData()
        repo.set_company_setting(cid, "proration_policy", policy)
        repo.set_company_setting(cid, "projection_method", self.proj.currentData())
        repo.set_company_setting(cid, "tds_allocation", self.alloc.currentData())
        repo.set_company_setting(cid, "tds_rounding", self.rounding.currentData())
        repo.set_company_setting(cid, "missing_history", self.missing.currentData())
        info(self, "Company computation settings saved (recorded in the audit trail).")

    @guarded
    def load_demo(self):
        from sample_data import demo_data
        if self.repo.company_by_code(demo_data.COMPANY["code"]):
            warn(self, "The demo company already exists.")
            return
        if not ask(self, "Load the synthetic demo company with April-October history?"):
            return
        history = 7 if not self.ctx.is_ca else 7
        cid = demo_data.load(self.repo, 2026, history_until=history)
        self.ctx.set_company(cid)
        info(self, "Demo data loaded (fictitious names, PANs and bank accounts).")


# ====================================================================== help
HELP_CLIENT = """
<h2>Payroll Connect - Client application</h2>
<p><b>Monthly cycle</b></p>
<ol>
<li><b>Company Master / Employee Master</b> - keep company, employee and salary structure details up to date.
 Record joining and resignation dates; revise salary structures with an effective month and reason.</li>
<li><b>Monthly Salary</b> - choose the month and click <i>Prepare / open month</i>. Fixed salary is taken from the
 master; enter paid days, incentives, bonus, LWF, advances and other items in the yellow cells.</li>
<li>Alternatively use <b>Import from Excel</b> to bring in your existing monthly sheet; confirm the suggested column
 mapping.</li>
<li>Click <i>Validate</i>. Errors (red) must be corrected; warnings (amber) should be reviewed.</li>
<li><b>Submit to CA</b> - creates an encrypted, signed <code>.payroll</code> file. Send it to your CA by your usual
 secure channel. The file cannot be opened without the CA's private key.</li>
<li>When the CA returns the <code>.approvedpayroll</code> file, use <b>Import Approved Payroll</b>. The approved
 salary sheet, payslips and bank payout statement can then be generated from <b>Reports</b>.</li>
</ol>
<p><b>TDS</b> is computed only by the CA. The client application shows TDS only after approval.</p>
<p><b>Security</b>: PAN and bank account numbers are encrypted; the session locks after inactivity; every change is
 recorded in the audit trail. Never e-mail unencrypted salary data. Use the synthetic demo data for training.</p>
<p><b>Not included in this version</b>: automatic PF / ESI / PT / LWF computation, statutory returns, Form 16.</p>
"""

HELP_CA = """
<h2>Payroll Connect - CA application</h2>
<ol>
<li><b>Tax Configuration</b> - review the year-wise statutory configuration (slabs, rebate, surcharge, cess,
 standard deduction, deduction limits, section references) and record your approval. TDS cannot be computed with an
 unapproved configuration. FY 2025-26 uses the Income-tax Act, 1961 (s.192); tax year 2026-27 onwards uses the
 Income-tax Act, 2025 (s.392) - verify every parameter against the official text.</li>
<li><b>Import Client Payroll</b> - open the client's <code>.payroll</code> package. The signature, sender key and
 file hash are verified, duplicates are refused and differences (new / missing / resigned employees, salary
 revisions) are shown before import.</li>
<li><b>Historical Register</b> - load earlier months (or the CA working sheet) so projections use actual history.</li>
<li><b>Tax Declarations</b> - record regime intimation, previous-employer income, HRA rent, 80C / 80D / 80CCD(1B),
 other income; mark them verified and approved.</li>
<li><b>Payroll Review &amp; TDS</b> - compute TDS, run the anomaly check and review summary, override TDS where
 justified (a reason is mandatory; the system figure is retained), then <i>Approve &amp; lock</i>.</li>
<li><b>Annual Tax Computation</b> - employee-wise computation, old vs new regime comparison and Excel/PDF export.</li>
<li>Export the <code>.approvedpayroll</code> package back to the client from <b>Import Client Payroll</b>.</li>
</ol>
<p><b>Computation method</b>: annual taxable salary = actual approved months + current month + projection of the
 remaining months of employment (not monthly salary x 12). Monthly TDS = (annual tax - TDS already deducted,
 including previous employer) / remaining pay periods, never negative. Tax on irregular payments (incentives,
 bonus, arrears) is measured incrementally and shown separately; in the final month the deduction reconciles to the
 annual liability exactly.</p>
<p><b>AI features</b> run locally: anomaly detection (rules + Isolation Forest, with explanations), column-mapping
 suggestions, a template-based review summary and rule-based tax planning alerts. No payroll data is sent to any
 external AI service. AI never calculates tax.</p>
"""


class HelpPage(Page):
    title = "Help"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        t = QTextBrowser()
        t.setHtml((HELP_CA if ctx.is_ca else HELP_CLIENT) +
                  f"<hr><p>{theme.PRODUCT} {theme.VERSION} - {theme.TAGLINE}<br>{theme.DEVELOPER}<br>{theme.FIRM}<br>"
                  "ICAI AICA Level 2 Capstone Project. This software assists payroll processing; final statutory "
                  "compliance remains the responsibility of the employer and its tax advisor.</p>")
        self.root.addWidget(t, 1)
