"""Admin screens: users, audit log, settings, rename tool, labels, backups, folder check, recycle bin."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGroupBox, QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..core import naming
from ..services import backup
from ..services.clients import ClientService
from ..services.context import AppContext
from ..services.export import ExportService
from ..services.users import AccountError, UserService
from .auth import SmtpForm, StorageDialog
from .common import (DateEdit, confirm, danger, error, hbox, info, make_table, open_path, primary, set_rows,
                     warn)


# =================================================================== users
class UsersPage(QWidget):
    def __init__(self, ctx: AppContext, users: UserService, parent=None):
        super().__init__(parent)
        self.ctx, self.users = ctx, users
        lay = QVBoxLayout(self)
        t = QLabel("Users")
        t.setObjectName("h1")
        lay.addWidget(t)
        note = QLabel("Add a user's email here first. They then open the app, choose Sign up, "
                      "create a password and verify their email.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        add = primary("Add user")
        add.clicked.connect(self.add)
        btns = [add]
        for text, fn in (("Enable / disable", self.toggle), ("Make Admin / Staff", self.role),
                         ("Unlock", self.unlock), ("Send password reset", self.reset),
                         ("Resend verification", self.resend)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.append(b)
        lay.addLayout(hbox(*btns))
        self.table = make_table(["Email ID", "Name", "Role", "Signed up", "Verified", "Active", "Locked until",
                                 "Last login"])
        lay.addWidget(self.table, 1)

    def refresh(self):
        rows = self.users.list()
        set_rows(self.table, [[r["email"], r["full_name"] or "", r["role"], "Yes" if r["signed_up"] else "No",
                               "Yes" if r["verified"] else "No", "Yes" if r["active"] else "No",
                               (r["locked_until"] or "").replace("T", " ")[:16],
                               (r["last_login"] or "").replace("T", " ")[:16]] for r in rows],
                 [r["email"] for r in rows])

    def _email(self) -> str | None:
        r = self.table.currentRow()
        if r < 0:
            warn(self, "Select a user first.")
            return None
        return self.table.item(r, 0).data(Qt.UserRole)

    def _do(self, fn, *args, ok: str = ""):
        try:
            fn(*args)
            if ok:
                info(self, ok)
        except (AccountError, PermissionError) as exc:
            warn(self, str(exc))
        except Exception as exc:
            error(self, exc)
        self.refresh()

    def add(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("Add user")
        f = QFormLayout(dlg)
        email = QLineEdit()
        name = QLineEdit()
        role = QComboBox()
        role.addItems(["Staff", "Admin"])
        f.addRow("Email ID", email)
        f.addRow("Name", name)
        f.addRow("Role", role)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if dlg.exec():
            self._do(self.users.invite, email.text(), role.currentText(), name.text(),
                     ok=f"{email.text().strip()} added. Ask them to open the app and choose Sign up.")

    def toggle(self):
        e = self._email()
        if e:
            row = [r for r in self.users.list() if r["email"] == e][0]
            self._do(self.users.set_active, e, not row["active"])

    def role(self):
        e = self._email()
        if e:
            row = [r for r in self.users.list() if r["email"] == e][0]
            self._do(self.users.set_role, e, "Staff" if row["role"] == "Admin" else "Admin")

    def unlock(self):
        e = self._email()
        if e:
            self._do(self.users.unlock, e)

    def reset(self):
        e = self._email()
        if e:
            self._do(self.users.request_reset, e, ok="Password reset email sent.")

    def resend(self):
        e = self._email()
        if e:
            self._do(self.users.send_token, e, "verify", ok="Verification email sent.")


# =================================================================== audit
class AuditPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.ex = ExportService(ctx)
        lay = QVBoxLayout(self)
        t = QLabel("Staff activity log")
        t.setObjectName("h1")
        lay.addWidget(t)
        self.user = QLineEdit()
        self.user.setPlaceholderText("User email")
        self.action = QComboBox()
        self.action.setEditable(True)
        self.action.addItems(["", "login", "failed login", "client created", "document uploaded",
                              "document opened", "client edited", "data exported", "document deleted",
                              "aadhaar viewed", "files renamed"])
        self.client = QLineEdit()
        self.client.setPlaceholderText("Client code")
        self.client.setMaximumWidth(110)
        self.dfrom = DateEdit()
        self.dto = DateEdit()
        go = primary("Filter")
        go.clicked.connect(self.refresh)
        exp = QPushButton("Export to Excel")
        exp.clicked.connect(self.export)
        lay.addLayout(hbox(self.user, self.action, self.client, QLabel("From"), self.dfrom, QLabel("To"),
                           self.dto, go, exp))
        self.table = make_table(["Date-time", "User", "Action", "Client code", "Details"])
        lay.addWidget(self.table, 1)

    def _filters(self):
        return dict(user=self.user.text().strip(), action=self.action.currentText().strip(),
                    client_code=self.client.text().strip(), date_from=self.dfrom.iso(), date_to=self.dto.iso())

    def refresh(self):
        rows = self.ex.audit_log(limit=2000, **self._filters())
        set_rows(self.table, [[r["ts"].replace("T", " "), r["user_email"], r["action"], r["client_code"] or "",
                               r["details"] or ""] for r in rows])

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export audit log", "Audit_log.xlsx", "Excel (*.xlsx)")
        if path:
            try:
                open_path(self.ex.export_audit(path, **self._filters()))
            except Exception as exc:
                error(self, exc)


# =================================================================== rename tool
class RenameDialog(QDialog):
    def __init__(self, ctx: AppContext, include_code: bool, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.svc = ClientService(ctx)
        self.plan = self.svc.rename_preview(include_code)
        self.setWindowTitle("Rename existing files to match")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"{len(self.plan)} file(s) will be renamed. Nothing changes until you click Rename."))
        t = make_table(["Client folder", "Old name", "New name"])
        set_rows(t, [[p["folder"], p["old"], p["new"]] for p in self.plan])
        lay.addWidget(t, 1)
        bb = QDialogButtonBox()
        go = primary("Rename")
        go.setEnabled(bool(self.plan))
        bb.addButton(go, QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        go.clicked.connect(self.apply)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(900, 520)

    def apply(self):
        try:
            batch, skipped = self.svc.rename_apply(self.plan)
        except Exception as exc:
            error(self, exc)
            return
        msg = f"Renamed {len(self.plan) - len(skipped)} file(s). Use 'Undo last rename' in Settings to reverse it."
        if skipped:
            msg += "\n\nSkipped (open or locked):\n" + "\n".join(skipped[:30])
        info(self, msg)
        self.accept()


# =================================================================== settings
class SettingsPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.svc = ClientService(ctx)
        admin = bool(ctx.user and ctx.user.is_admin)
        lay = QVBoxLayout(self)
        t = QLabel("Settings")
        t.setObjectName("h1")
        lay.addWidget(t)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        # -- this computer
        w = QWidget()
        v = QVBoxLayout(w)
        self.local = QLabel()
        self.local.setWordWrap(True)
        v.addWidget(self.local)
        b = QPushButton("Change storage folder / Tesseract path…")
        b.clicked.connect(self.change_local)
        v.addLayout(hbox(b))
        v.addStretch(1)
        tabs.addTab(w, "This computer")
        if not admin:
            note = QLabel("Other settings can be changed by an Admin.")
            note.setObjectName("muted")
            lay.addWidget(note)
            self.refresh()
            return

        # -- general
        w = QWidget()
        f = QFormLayout(w)
        db = ctx.db
        self.include_code = QCheckBox("Add client code to file names (e.g. PAN_Rahul_000001.pdf)")
        self.include_code.setChecked(db.get_setting("include_code_in_file_names", "1") == "1")
        self.alert1 = QSpinBox()
        self.alert1.setRange(1, 365)
        self.alert1.setValue(int(db.get_setting("expiry_alert_days_1", "30")))
        self.alert2 = QSpinBox()
        self.alert2.setRange(1, 730)
        self.alert2.setValue(int(db.get_setting("expiry_alert_days_2", "90")))
        self.idle = QSpinBox()
        self.idle.setRange(1, 240)
        self.idle.setValue(int(db.get_setting("inactivity_lock_minutes", "15")))
        self.attempts = QSpinBox()
        self.attempts.setRange(3, 20)
        self.attempts.setValue(int(db.get_setting("lockout_attempts", "5")))
        self.lock_min = QSpinBox()
        self.lock_min.setRange(1, 240)
        self.lock_min.setValue(int(db.get_setting("lockout_minutes", "15")))
        save = primary("Save")
        save.clicked.connect(self.save_general)
        rename = QPushButton("Rename existing files to match…")
        rename.clicked.connect(self.rename)
        undo = QPushButton("Undo last rename")
        undo.clicked.connect(self.undo_rename)
        f.addRow(self.include_code)
        note = QLabel("Changing this applies only to files saved from now on. Existing files keep their names "
                      "until you run 'Rename existing files to match'.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        f.addRow(note)
        f.addRow(hbox(rename, undo))
        f.addRow("First expiry alert (days)", self.alert1)
        f.addRow("Second expiry alert (days)", self.alert2)
        f.addRow("Lock app after inactivity (minutes)", self.idle)
        f.addRow("Wrong passwords before lockout", self.attempts)
        f.addRow("Lockout time (minutes)", self.lock_min)
        f.addRow(save)
        tabs.addTab(w, "General")

        # -- email
        w = QWidget()
        v = QVBoxLayout(w)
        self.smtp = SmtpForm(ctx)
        v.addWidget(self.smtp)
        s = primary("Save email settings")
        s.clicked.connect(lambda: self.smtp.save() and info(self, "Saved."))
        v.addLayout(hbox(s))
        v.addStretch(1)
        tabs.addTab(w, "Email")

        # -- labels
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("Short names used at the start of file names. Use letters and underscores only."))
        self.labels = QTableWidget(0, 2)
        self.labels.setHorizontalHeaderLabels(["Document", "Label in file name"])
        self.labels.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.labels, 1)
        s = primary("Save labels")
        s.clicked.connect(self.save_labels)
        v.addLayout(hbox(s))
        tabs.addTab(w, "Document labels")

        # -- backups and tools
        w = QWidget()
        v = QVBoxLayout(w)
        g = QGroupBox("Backups (daily, automatic)")
        gv = QVBoxLayout(g)
        self.backups = make_table(["Backup", "Folder"])
        gv.addWidget(self.backups)
        b1 = QPushButton("Back up now")
        b1.clicked.connect(self.backup_now)
        b2 = danger("Restore selected backup…")
        b2.clicked.connect(self.restore)
        gv.addLayout(hbox(b1, b2))
        v.addWidget(g)
        g2 = QGroupBox("Folder check")
        gv2 = QVBoxLayout(g2)
        gv2.addWidget(QLabel("Compares the database with the shared drive and lists files added, renamed or "
                             "missing outside the app."))
        b3 = QPushButton("Run folder check")
        b3.clicked.connect(self.folder_check)
        gv2.addLayout(hbox(b3))
        self.check_out = QPlainTextEdit()
        self.check_out.setReadOnly(True)
        gv2.addWidget(self.check_out)
        v.addWidget(g2)
        tabs.addTab(w, "Backups and tools")

        # -- program updates
        w = QWidget()
        v = QVBoxLayout(w)
        self.update_info = QLabel()
        self.update_info.setWordWrap(True)
        v.addWidget(self.update_info)
        b_inst = primary("Install update file…")
        b_inst.clicked.connect(self.install_update)
        b_undo = QPushButton("Undo last update")
        b_undo.clicked.connect(self.undo_update)
        v.addLayout(hbox(b_inst, b_undo))
        note = QLabel("An update file (.kycupdate) is installed once, on any PC, by an Admin. Every staff PC "
                      "uses the new version the next time the app is opened; nothing needs to be unzipped or "
                      "rebuilt. If anything goes wrong, Undo last update brings back the previous version.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        v.addWidget(note)
        v.addStretch(1)
        tabs.addTab(w, "Program updates")

        # -- recycle bin
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("Deleted items stay here for 30 days, then are removed permanently."))
        self.bin = make_table(["Type", "Client code", "Original location", "Deleted by", "Deleted on",
                               "Removed after"])
        v.addWidget(self.bin, 1)
        r = primary("Restore selected")
        r.clicked.connect(self.restore_bin)
        v.addLayout(hbox(r))
        tabs.addTab(w, "Recycle Bin")
        self.refresh()

    def refresh(self):
        cfg = self.ctx.config
        self.local.setText(f"<b>Storage folder:</b> {self.ctx.storage_root}<br><b>Tesseract:</b> "
                           f"{cfg.tesseract_path or 'not set'}<br><br>These are saved on this computer only.")
        if not hasattr(self, "labels"):
            return
        labels = self.ctx.db.labels()
        self.labels.setRowCount(0)
        for i, (k, name) in enumerate(naming.DOC_DISPLAY_NAMES.items()):
            self.labels.insertRow(i)
            it = QTableWidgetItem(name)
            it.setFlags(Qt.ItemIsEnabled)
            it.setData(Qt.UserRole, k)
            self.labels.setItem(i, 0, it)
            self.labels.setItem(i, 1, QTableWidgetItem(labels.get(k, naming.DEFAULT_DOC_LABELS[k])))
        from .. import APP_VERSION
        from ..services import updater

        inst = updater.installed_version(self.ctx)
        self.update_info.setText(
            f"<b>Running version:</b> {APP_VERSION} ({updater.running_from()})<br>"
            f"<b>Installed update on the shared drive:</b> {inst or 'none'}")
        bks = backup.list_backups(self.ctx)
        set_rows(self.backups, [[p.name, str(p)] for p in bks], [str(p) for p in bks])
        rows = self.svc.recycle_bin()
        set_rows(self.bin, [[r["kind"], r["client_code"], r["original_path"], r["deleted_by"],
                             r["deleted_on"].replace("T", " ")[:16], r["purge_after"][:10]] for r in rows],
                 [r["id"] for r in rows])

    def change_local(self):
        if StorageDialog(self.ctx.config, self, first_run=False).exec():
            info(self, "Saved. Restart the app if you changed the storage folder.")
            self.refresh()

    def save_general(self):
        db = self.ctx.db
        old = db.get_setting("include_code_in_file_names", "1")
        new = "1" if self.include_code.isChecked() else "0"
        for k, v in (("include_code_in_file_names", new), ("expiry_alert_days_1", self.alert1.value()),
                     ("expiry_alert_days_2", self.alert2.value()), ("inactivity_lock_minutes", self.idle.value()),
                     ("lockout_attempts", self.attempts.value()), ("lockout_minutes", self.lock_min.value())):
            db.set_setting(k, str(v))
        self.ctx.audit("settings changed")
        if old != new and confirm(self, "Saved. New files will follow this setting.\n\n"
                                        "Rename the existing files to match now?"):
            self.rename()
        else:
            info(self, "Saved.")

    def rename(self):
        RenameDialog(self.ctx, self.include_code.isChecked(), self).exec()

    def undo_rename(self):
        batch = self.svc.last_rename_batch()
        if not batch:
            info(self, "There is no rename to undo.")
            return
        if confirm(self, "Undo the last rename and restore the old file names?"):
            info(self, f"{self.svc.rename_undo(batch)} file(s) restored to their old names.")

    def save_labels(self):
        import re

        with self.ctx.db.write() as c:
            for i in range(self.labels.rowCount()):
                key = self.labels.item(i, 0).data(Qt.UserRole)
                val = re.sub(r"[^A-Za-z0-9_]", "_", self.labels.item(i, 1).text().strip()).strip("_")
                if val:
                    c.execute("UPDATE doc_labels SET label=? WHERE doc_type=?", (val, key))
        info(self, "Labels saved. They apply to files saved from now on.")
        self.refresh()

    def backup_now(self):
        try:
            p = backup.run_backup(self.ctx, force=True)
            info(self, f"Backup saved in {p}")
        except Exception as exc:
            error(self, exc)
        self.refresh()

    def restore(self):
        r = self.backups.currentRow()
        if r < 0:
            warn(self, "Select a backup first.")
            return
        path = Path(self.backups.item(r, 0).data(Qt.UserRole))
        if not confirm(self, f"Restore the database from {path.name}?\n\nAll staff must close the app first. "
                             "The current database is kept as a safety copy."):
            return
        try:
            backup.restore(self.ctx, path)
            info(self, "Restored. Please close and reopen the app now.")
        except Exception as exc:
            error(self, exc)

    def folder_check(self):
        rep = self.svc.folder_check()
        lines = []
        for key, title in (("missing_files", "Files in the database but missing on the drive"),
                           ("unknown_files", "Files on the drive not added through the app"),
                           ("missing_folders", "Client folders missing on the drive"),
                           ("unknown_folders", "Folders on the drive not linked to any client")):
            lines.append(f"{title}: {len(rep[key])}")
            lines += [f"   {x}" for x in rep[key][:200]]
            lines.append("")
        self.check_out.setPlainText("\n".join(lines))

    def install_update(self):
        from ..services import updater

        path, _ = QFileDialog.getOpenFileName(self, "Choose the update file", "",
                                              "KYC update (*.kycupdate);;All files (*)")
        if not path:
            return
        try:
            meta = updater.read_update(path)
        except updater.UpdateError as exc:
            warn(self, str(exc))
            return
        msg = f"Install version {meta['version']}?"
        if meta["older"]:
            msg += "\n\nThis is OLDER than the version you are running."
        if meta["notes"]:
            msg += "\n\nWhat's new:\n" + meta["notes"][:1500]
        if not confirm(self, msg, "Install update"):
            return
        try:
            updater.install(self.ctx, path)
        except Exception as exc:
            error(self, exc)
            return
        info(self, f"Version {meta['version']} is installed.\n\nClose and reopen the app to start using it. "
                   "Other staff PCs will use it the next time they open the app.")
        self.refresh()

    def undo_update(self):
        from ..services import updater

        if not confirm(self, "Go back to the version before the last update?"):
            return
        try:
            result = updater.undo(self.ctx)
        except Exception as exc:
            error(self, exc)
            return
        info(self, f"Restored {result}. Close and reopen the app.")
        self.refresh()

    def restore_bin(self):
        r = self.bin.currentRow()
        if r < 0:
            return
        try:
            self.svc.restore(self.bin.item(r, 0).data(Qt.UserRole))
            info(self, "Restored.")
        except Exception as exc:
            error(self, exc)
        self.refresh()
