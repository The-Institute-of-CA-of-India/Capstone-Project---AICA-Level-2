"""Users & Security (accounts, roles, login history, photo check-ins) and Projects & Timesheets."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox)

from ...analytics import fmt_duration
from ...auth import AuthError
from .. import theme
from ..charts import HBarChart
from ..widgets import Card, StatCard, fill_table, grid, hbox, label, make_table
from .base import BasePage, PeriodBar
from .manage import open_path

EVENT_LABELS = {"login": "✅ signed in", "logout": "👋 signed out", "login_failed": "❌ failed sign-in",
                "account_locked": "🔒 account locked", "photo_checkin": "📸 photo check-in",
                "photo_skipped": "⚠️ photo skipped", "password_changed": "🔑 password changed",
                "user_created": "➕ user created", "user_updated": "✏️ user updated", "user_deleted": "🗑 user deleted",
                "switch_user": "🔁 switched user"}


def ts(t):
    return datetime.fromtimestamp(t).strftime("%d %b %Y %H:%M") if t else "—"


class UsersPage(BasePage):
    title = "Users & Security"
    subtitle = "Accounts, roles, sign-in history and photo check-ins"
    emoji = "🔐"

    def build(self):
        me = self.ctx.user
        acct = Card("My account")
        acct.add(label(f"Signed in as <b>{me['display_name']}</b> (@{me['username']}) · role: {me['role']}"))
        cp = QPushButton("🔑 Change my password")
        cp.clicked.connect(self._my_password)
        sw = QPushButton("🔁 Switch user / sign out")
        sw.clicked.connect(self.window.switch_user)
        acct.add(hbox(cp, sw, None))
        self.lay.addWidget(acct)

        self.admin_card = Card("Users", "Each user has separate data. Admins can manage accounts and view all logs.")
        self.users = make_table(["Username", "Name", "Role", "Status", "Photo at sign-in", "Last sign-in", "Created"], 1)
        self.users.setMinimumHeight(220)
        self.admin_card.add(self.users)
        b_add = QPushButton("➕ Add user")
        b_add.setObjectName("primary")
        b_add.clicked.connect(self._add)
        b_pw = QPushButton("🔑 Reset password")
        b_pw.clicked.connect(self._reset)
        b_role = QPushButton("👑 Toggle admin")
        b_role.clicked.connect(lambda: self._toggle("role"))
        b_act = QPushButton("⏯ Enable / disable")
        b_act.clicked.connect(lambda: self._toggle("active"))
        b_ph = QPushButton("📸 Toggle photo check-in")
        b_ph.clicked.connect(lambda: self._toggle("require_photo"))
        b_del = QPushButton("🗑 Delete user")
        b_del.setObjectName("danger")
        b_del.clicked.connect(self._delete)
        self.admin_card.add(hbox(b_add, b_pw, b_role, b_act, b_ph, b_del, None))
        self.lay.addWidget(self.admin_card)

        self.sec_card = Card("Photo check-in policy", "Photos are taken only with a visible camera window and a "
                                                      "countdown, and stay on this PC.")
        a = self.ctx.auth
        self.p_login = QCheckBox("Ask every user for a photo check-in at sign-in")
        self.p_unlock = QCheckBox("Ask for a photo check-in each time Windows is unlocked")
        self.p_keep = QSpinBox()
        self.p_keep.setRange(0, 3650)
        self.p_keep.setSuffix(" days (0 = keep forever)")
        if a is not None:
            self.p_login.setChecked(bool(a.get_meta("photo_on_login", False)))
            self.p_unlock.setChecked(bool(a.get_meta("photo_on_unlock", False)))
            self.p_keep.setValue(int(a.get_meta("photo_keep_days", 30)))
        self.p_login.toggled.connect(lambda v: self._meta("photo_on_login", v))
        self.p_unlock.toggled.connect(lambda v: self._meta("photo_on_unlock", v))
        self.p_keep.valueChanged.connect(lambda v: self._meta("photo_keep_days", v))
        self.sec_card.add(self.p_login)
        self.sec_card.add(self.p_unlock)
        self.sec_card.add(hbox(QLabel("Keep photos for"), self.p_keep, None))
        self.lay.addWidget(self.sec_card)

        hc = Card("Sign-in history", "Select a photo check-in row to preview the photo")
        self.events = make_table(["Time", "User", "Event", "Detail", "Photo"], 3)
        self.events.setMinimumHeight(320)
        self.events.itemSelectionChanged.connect(self._preview)
        hc.add(self.events)
        self.preview = QLabel()
        self.preview.setFixedHeight(0)
        hc.add(self.preview)
        row = []
        op = QPushButton("🖼 Open photo")
        op.clicked.connect(self._open_photo)
        row.append(op)
        self.all_xl = QPushButton("📊 Export all users' Excel log (this month)")
        self.all_xl.clicked.connect(self._export_all)
        row.append(self.all_xl)
        hc.add(hbox(*row, None))
        self.lay.addWidget(hc)
        admin = self.ctx.is_admin
        for w in (self.admin_card, self.sec_card, self.all_xl):
            w.setVisible(admin)

    def _meta(self, key, value):
        if self.ctx.auth is not None and self.ctx.is_admin:
            self.ctx.auth.set_meta(key, value)
            self.ctx.auth.log_event(self.ctx.user["username"], "user_updated", f"policy {key}={value}")

    def compute(self):
        a = self.ctx.auth
        if a is None:
            return {"users": [], "events": []}
        if self.ctx.is_admin:
            return {"users": a.list_users(), "events": a.events(None, 300)}
        return {"users": [], "events": a.events(self.ctx.user["username"], 200)}

    def apply(self, d):
        self._users = d["users"]
        fill_table(self.users, [[u["username"], u["display_name"], "👑 admin" if u["role"] == "admin" else "user",
                                 "active" if u["active"] else "⛔ disabled", "yes" if u["require_photo"] else "—",
                                 ts(u["last_login_ts"]), ts(u["created_ts"])] for u in self._users],
                   data=[u["username"] for u in self._users])
        self._events = d["events"]
        fill_table(self.events, [[ts(e["ts"]), e["username"], EVENT_LABELS.get(e["event"], e["event"]),
                                  e["detail"] or "", "📷 yes" if e["photo_path"] else ""] for e in self._events])

    def _selected_user(self) -> str | None:
        items = self.users.selectedItems()
        if not items:
            self.window.toast("Select a user first", "")
            return None
        return self.users.item(items[0].row(), 0).data(Qt.UserRole)

    def _add(self):
        from ..auth_dialogs import UserDialog
        if UserDialog(self.ctx.auth, self.ctx.user["username"], self).exec():
            self.window.toast("User created ✅", "They can sign in now.")
            self.refresh()

    def _reset(self):
        from ..auth_dialogs import PasswordDialog
        u = self._selected_user()
        if u and PasswordDialog(self.ctx.auth, u, self.ctx.user["username"], False, self).exec():
            self.window.toast("Password reset 🔑", u)
            self.refresh()

    def _my_password(self):
        from ..auth_dialogs import PasswordDialog
        if self.ctx.auth and PasswordDialog(self.ctx.auth, self.ctx.user["username"], self.ctx.user["username"], True,
                                            self).exec():
            self.window.toast("Password changed 🔑", "")

    def _toggle(self, field):
        u = self._selected_user()
        if not u:
            return
        row = next(x for x in self._users if x["username"] == u)
        val = {"role": "user" if row["role"] == "admin" else "admin", "active": 0 if row["active"] else 1,
               "require_photo": 0 if row["require_photo"] else 1}[field]
        try:
            self.ctx.auth.update_user(u, by=self.ctx.user["username"], **{field: val})
            self.refresh()
        except AuthError as exc:
            self.window.toast("Not allowed", str(exc), error=True)

    def _delete(self):
        u = self._selected_user()
        if not u:
            return
        if u == self.ctx.user["username"]:
            return self.window.toast("Not allowed", "You can't delete the account you're signed in with.", error=True)
        if QMessageBox.question(self, "Delete user", f"Delete '{u}'? Their activity database is kept in "
                                "database\\users and can be removed manually.") == QMessageBox.Yes:
            try:
                self.ctx.auth.delete_user(u, by=self.ctx.user["username"])
                self.refresh()
            except AuthError as exc:
                self.window.toast("Not allowed", str(exc), error=True)

    def _photo_of_selection(self) -> str | None:
        items = self.events.selectedItems()
        if not items:
            return None
        e = self._events[items[0].row()]
        return e["photo_path"] if e["photo_path"] and Path(e["photo_path"]).exists() else None

    def _preview(self):
        p = self._photo_of_selection()
        if p:
            self.preview.setPixmap(QPixmap(p).scaledToHeight(160, Qt.SmoothTransformation))
            self.preview.setFixedHeight(170)
        else:
            self.preview.clear()
            self.preview.setFixedHeight(0)

    def _open_photo(self):
        p = self._photo_of_selection()
        if p:
            open_path(p)
        else:
            self.window.toast("No photo", "Select a 📸 photo check-in row.")

    def _export_all(self):
        from ...excel_log import export_all_users
        dest, _ = QFileDialog.getSaveFileName(self, "Save all-users log", str(
            self.ctx.paths.excel_log_dir / f"WorkPulse_AllUsers_{date.today():%Y-%m}.xlsx"), "Excel (*.xlsx)")
        if dest:
            self.background(lambda: export_all_users(self.ctx.paths, self.ctx.auth, date.today(), Path(dest)),
                            lambda p: (self.window.toast("Exported 📊", str(p)), open_path(p)))


class ProjectsPage(BasePage):
    title = "Projects & Timesheets"
    subtitle = "Turn tracked time into hours per project and client"
    emoji = "🗂️"

    def build(self):
        self.pbar = PeriodBar("7")
        self.pbar.changed.connect(lambda _p: self.refresh())
        self.lay.addWidget(self.pbar)
        t = theme.current()
        self.c_assigned = StatCard("🗂️", "Time assigned to projects", t["accent"])
        self.c_unassigned = StatCard("❔", "Unassigned time", t["idle"])
        self.c_projects = StatCard("📁", "Active projects", t["accent2"])
        self.c_clients = StatCard("🤝", "Clients", t["accent3"])
        self.lay.addLayout(grid([self.c_assigned, self.c_unassigned, self.c_projects, self.c_clients], 4))
        row = Card("Hours by project")
        self.bars = HBarChart(max_items=10)
        row.add(self.bars)
        self.lay.addWidget(row)
        tc = Card("Projects")
        self.table = make_table(["Project", "Client", "Time", "Share", "Days", "Main apps"], 5)
        tc.add(self.table)
        ex = QPushButton("📊 Export timesheet (Excel)")
        ex.setObjectName("primary")
        ex.clicked.connect(self._export)
        self.inc_meet = QCheckBox("include Outlook meetings")
        self.inc_meet.setChecked(True)
        tc.add(hbox(ex, self.inc_meet, None))
        self.lay.addWidget(tc)
        rc = Card("Matching rules", "Time goes to the first rule whose text appears in the window title, app or "
                                    "website. Rules also apply to past data.")
        self.rules = make_table(["Project", "Client", "Match in", "Contains text", "Active"], 3)
        self.rules.setMinimumHeight(160)
        rc.add(self.rules)
        self.r_proj = QLineEdit()
        self.r_proj.setPlaceholderText("Project (e.g. Acme audit)")
        self.r_client = QLineEdit()
        self.r_client.setPlaceholderText("Client (optional)")
        self.r_field = QComboBox()
        self.r_field.addItems(["any", "title", "app", "site"])
        self.r_pat = QLineEdit()
        self.r_pat.setPlaceholderText("text to match, e.g. Acme")
        self._color = t["accent"]
        col = QPushButton("🎨")
        col.setFixedWidth(46)
        col.clicked.connect(self._pick)
        add = QPushButton("➕ Add rule")
        add.setObjectName("primary")
        add.clicked.connect(self._add)
        rm = QPushButton("🗑 Delete")
        rm.clicked.connect(self._delete)
        tg = QPushButton("⏯ On/off")
        tg.clicked.connect(self._toggle)
        rc.add(hbox(self.r_proj, self.r_client, self.r_field, self.r_pat, col, add))
        rc.add(hbox(rm, tg, None))
        self.lay.addWidget(rc)
        mc = Card("Outlook meetings", "Read-only: pulls meeting times from your Outlook calendar for this period")
        self.meet = make_table(["Date", "Start", "End", "Hours", "Subject"], 4)
        self.meet.setMinimumHeight(140)
        mc.add(self.meet)
        mb = QPushButton("📅 Load meetings from Outlook")
        mb.clicked.connect(self._meetings)
        mc.add(hbox(mb, None))
        self.lay.addWidget(mc)
        self._meetings_data: list = []

    def compute(self):
        p = self.pbar.period()
        return {"p": p, "usage": self.ctx.projects.project_usage(p), "rules": self.ctx.projects.rules()}

    def apply(self, d):
        self._period = d["p"]
        usage = d["usage"]
        un = sum(r["seconds"] for r in usage if r["project"] == "Unassigned")
        assigned = sum(r["seconds"] for r in usage) - un
        self.c_assigned.set(fmt_duration(assigned, True))
        self.c_unassigned.set(fmt_duration(un, True), "add rules ↓" if un else "")
        self.c_projects.set(str(len([r for r in usage if r["project"] != "Unassigned"])))
        self.c_clients.set(str(len({r["client"] for r in usage if r["client"]})))
        self.bars.set_data([(r["project"], r["seconds"], r["color"], r["client"]) for r in usage])
        fill_table(self.table, [[r["project"], r["client"] or "—", fmt_duration(r["seconds"]), f"{r['share']:.1f}%",
                                 r["days"], r["top_apps"]] for r in usage], 2)
        self._rules = d["rules"]
        fill_table(self.rules, [[r["project"], r["client"] or "—", r["field"], r["pattern"],
                                 "✅" if r["active"] else "⏸"] for r in self._rules], data=[r["id"] for r in self._rules])
        for i, r in enumerate(self._rules):
            self.rules.item(i, 0).setForeground(QColor(r["color"]))

    def _pick(self):
        c = QColorDialog.getColor(QColor(self._color), self)
        if c.isValid():
            self._color = c.name()

    def _add(self):
        try:
            self.ctx.projects.add_rule(self.r_proj.text(), self.r_pat.text(), self.r_client.text(),
                                       self.r_field.currentText(), self._color)
            self.r_pat.clear()
            self.refresh()
        except ValueError as exc:
            self.window.toast("Can't add rule", str(exc), error=True)

    def _rule_id(self):
        items = self.rules.selectedItems()
        return self.rules.item(items[0].row(), 0).data(Qt.UserRole) if items else None

    def _delete(self):
        rid = self._rule_id()
        if rid:
            self.ctx.projects.delete_rule(rid)
            self.refresh()

    def _toggle(self):
        rid = self._rule_id()
        if rid:
            r = next(x for x in self._rules if x["id"] == rid)
            self.ctx.projects.toggle_rule(rid, not r["active"])
            self.refresh()

    def _meetings(self):
        from ...projects import outlook_meetings
        p = self.pbar.period()

        def done(rows):
            self._meetings_data = rows
            fill_table(self.meet, [[m["start"].strftime("%a %d %b"), m["start"].strftime("%H:%M"),
                                    m["end"].strftime("%H:%M"), f"{m['hours']:.2f}", m["subject"]] for m in rows]
                       or [["No meetings in this period", "", "", "", ""]])
            self.window.toast("Outlook meetings loaded", f"{len(rows)} meeting(s), "
                              f"{sum(m['hours'] for m in rows):.1f} h")
        self.background(lambda: outlook_meetings(p.start, p.end), done)

    def _export(self):
        p = self.pbar.period()
        dest, _ = QFileDialog.getSaveFileName(self, "Save timesheet", str(
            self.ctx.paths.reports_dir / f"WorkPulse_Timesheet_{p.start:%Y%m%d}_{p.end:%Y%m%d}.xlsx"), "Excel (*.xlsx)")
        if not dest:
            return
        user = f"{self.ctx.user['display_name']} (@{self.ctx.user['username']})"

        def work():
            meetings = self._meetings_data
            if self.inc_meet.isChecked() and not meetings:
                try:
                    from ...projects import outlook_meetings
                    meetings = outlook_meetings(p.start, p.end)
                except Exception:
                    meetings = []
            return self.ctx.projects.export_timesheet(p, Path(dest), user, meetings if self.inc_meet.isChecked() else None)
        self.background(work, lambda path: (self.window.toast("Timesheet saved 📊", str(path)), open_path(path)))
