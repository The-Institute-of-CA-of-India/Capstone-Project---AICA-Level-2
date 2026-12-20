"""Client: submit payroll to the CA and import the CA-approved payroll."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QLabel

from core.fy import MONTH_NAMES, fy_label
from core.money import D, inr
from database.models import RUN_STATUS_LABELS
from import_export import payroll_exchange as px
from import_export.payroll_exchange import PackageError
from services import exchange_service as xs, payroll_service as ps
from ui_common.pages_admin import open_folder
from ui_common.widgets import (Column, CompanyPicker, DictTableModel, Page, ask, ask_file_password, banner, button,
                               guarded, hbox, info, make_table, warn)

SUB_COLUMNS = [Column("created_at", "When", width=150), Column("direction", "Direction", width=90),
               Column("kind", "Type", width=130), Column("period", "Month", width=140),
               Column("version", "Ver.", "number", width=55), Column("file_name", "File", width=360),
               Column("status", "Status", width=100), Column("hash", "SHA-256 (first 16)", width=150)]


def submission_rows(repo, company_id):
    return [{**s, "period": f"{MONTH_NAMES[s['month_index'] - 1]} {fy_label(s['fy'])}",
             "hash": (s.get("file_hash") or "")[:16]} for s in repo.submissions(company_id)]


PW_NOTE = ("No key cards have been exchanged, so the file is protected with a password. Agree the password with "
           "the other side by phone or in person - never send it in the same e-mail as the file.")


def password_for_sending(page, repo, company_id: int) -> str | None:
    """Remembered file password for this company, or ask for a new one (asked twice)."""
    pw = xs.remembered_password(repo, company_id)
    if pw:
        return pw
    got = ask_file_password(page, "File password", PW_NOTE, confirm=True)
    if not got:
        return None
    if got[1]:
        xs.remember_password(repo, company_id, got[0])
    return got[0]


def open_with_password(page, repo, data: bytes, opener):
    """Call opener(password) for a password-protected file: the remembered password is tried first, then the
    user is asked until the password is right or they cancel. Returns (result, password) or None."""
    company = repo.company_by_code(xs.package_company_code(data) or "")
    pw = xs.remembered_password(repo, company["id"]) if company else None
    tried_remembered = False
    while True:
        remember = False
        if pw is None or tried_remembered:
            got = ask_file_password(page, "File password", "This file is protected with a password. Enter the "
                                                           "password agreed with the sender.")
            if not got:
                return None
            pw, remember = got
        try:
            result = opener(pw)
        except PackageError as exc:
            if "password" in str(exc).lower():
                warn(page, str(exc))
                tried_remembered = True
                pw = None
                continue
            raise
        if remember:
            company = company or repo.company_by_code(xs.package_company_code(data) or "")
            if company:
                xs.remember_password(repo, company["id"], pw)
        return result, pw


class SubmitPage(Page):
    title = "Submit Payroll to CA"
    hint = ("Creates an encrypted .payroll file for your CA (protected with the CA's key, or with a file password "
            "agreed with your CA). Errors found by the check must be cleared first. A correction can be sent again "
            "at any time.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.picker = CompanyPicker(ctx)
        self.picker.currentIndexChanged.connect(lambda: ctx.set_company(self.picker.company_id))
        self.root.addLayout(hbox(QLabel("Company"), self.picker))
        self.key_note = banner("")
        self.root.addWidget(self.key_note)
        self.model = DictTableModel([Column("period", "Month", width=150), Column("version", "Ver.", "number", width=60),
                                     Column("status_label", "Status", width=170), Column("employees", "Employees",
                                                                                          "number"),
                                     Column("gross", "Gross", "money"), Column("net", "Net pay", "money"),
                                     Column("created_at", "Created", width=150)])
        self.table = make_table(self.model)
        self.root.addWidget(QLabel("Payroll versions ready to submit (validated or draft):"))
        self.root.addWidget(self.table, 1)
        self.root.addLayout(hbox(button("Submit selected to CA...", self.submit, "Primary"),
                                 button("Open exports folder", lambda: open_folder(self.ctx.exports_dir))))
        self.root.addWidget(QLabel("Submission history"))
        self.subs = DictTableModel(SUB_COLUMNS)
        self.subs_table = make_table(self.subs)
        self.root.addWidget(self.subs_table, 1)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.picker.reload()
        repo, cid = self.repo, self.ctx.company_id
        ok = bool(repo.get_setting("ca_sign_pub"))
        self.key_note.setText(f"CA key: <b>{repo.get_setting('ca_name')}</b> (fingerprint "
                              f"<code>{repo.get_setting('ca_fingerprint')}</code>) - the file is encrypted for your "
                              "CA and digitally signed." if ok else
                              "Files are protected with a <b>file password</b> agreed with your CA (you are asked "
                              "for it once). Optional, stronger: import the CA key card in <b>Settings &gt; "
                              "Security keys</b>.")
        rows = []
        if cid is not None:
            for r in repo.list_runs(cid):
                if r["status"] not in ("draft", "validated"):
                    continue
                t = repo.run_totals(r["id"])
                rows.append({**r, "period": f"{MONTH_NAMES[r['month_index'] - 1]} {fy_label(r['fy'])}",
                             "status_label": RUN_STATUS_LABELS.get(r["status"], r["status"]),
                             "employees": t["employees"], "gross": t["earned_gross"], "net": t["net_pay"]})
        self.model.set_rows(rows)
        self.subs.set_rows(submission_rows(repo, cid) if cid else [])

    @guarded
    def submit(self):
        row = self.model.selected_row(self.table)
        if not row:
            warn(self, "Select a payroll version.")
            return
        self.ctx.session.require("submit")
        issues = ps.validate_run(self.repo, row["id"])
        errors = [i for i in issues if i.level == "error"]
        if errors:
            warn(self, f"{len(errors)} validation error(s) - open Monthly Salary and click Validate to see them.")
            return
        warnings = sum(1 for i in issues if i.level == "warning")
        if not ask(self, f"Submit {row['period']} version {row['version']} to the CA?\n\nEmployees {row['employees']}, "
                         f"gross {inr(D(row['gross']))}, net {inr(D(row['net']))}.\n"
                         f"{warnings} warning(s) will be visible to the CA.\n\nAfter submission this version is "
                         f"frozen; corrections create a new version."):
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder for the .payroll file", str(self.ctx.exports_dir))
        if not folder:
            return
        password = None
        if not xs.uses_keys_client(self.repo):
            password = password_for_sending(self, self.repo, row["company_id"])
            if not password:
                return
        path = xs.client_submit(self.repo, self.ctx.kp, row["id"], Path(folder), password=password)
        self.refresh()
        info(self, f"Encrypted payroll file created:\n{path}\n\nSend this file to your CA. " +
             ("It can be opened only with the CA's private key." if not password else
              "It can be opened only with the file password - tell your CA the password separately, not in the "
              "same e-mail."))


class ImportApprovedPage(Page):
    title = "Import Approved Payroll"
    hint = ("Open the .approvedpayroll file received from the CA (you are asked for the file password if it has "
            "one). A tampered file is refused. The approved payroll, with TDS, is the basis for payslips and the bank "
            "payout statement in Reports.")

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.root.addLayout(hbox(button("Open .approvedpayroll file...", self.do_import, "Primary")))
        self.root.addWidget(QLabel("Received approvals and submissions"))
        self.subs = DictTableModel(SUB_COLUMNS)
        self.table = make_table(self.subs)
        self.root.addWidget(self.table, 1)
        ctx.listeners.append(self.refresh)

    def refresh(self):
        self.subs.set_rows(submission_rows(self.repo, self.ctx.company_id) if self.ctx.company_id else [])

    @guarded
    def do_import(self):
        self.ctx.session.require("edit")
        fn, _ = QFileDialog.getOpenFileName(self, "Open approved payroll", str(Path.home()),
                                            "Approved payroll (*.approvedpayroll)")
        if not fn:
            return
        p = Path(fn)
        data = p.read_bytes()
        if px.is_password_protected(data):
            got = open_with_password(self, self.repo, data,
                                     lambda pw: xs.client_import_approved(self.repo, self.ctx.kp, data, p.name, pw))
            if not got:
                return
            run_id = got[0]
        else:
            run_id = xs.client_import_approved(self.repo, self.ctx.kp, data, p.name)
        run = self.repo.get_run(run_id)
        t = self.repo.run_totals(run_id)
        self.ctx.set_company(run["company_id"])
        info(self, f"Approved payroll imported for {MONTH_NAMES[run['month_index'] - 1]} {fy_label(run['fy'])}.\n\n"
                   f"Employees {t['employees']}, gross {inr(t['earned_gross'])}, TDS {inr(t['tds'])}, "
                   f"net pay {inr(t['net_pay'])}.\n\nGenerate payslips and the bank statement from Reports.")
